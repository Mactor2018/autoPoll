"""
自动投票模块。

获取 poll 选项并提交投票。
支持两种模式：
1. 自动模式 (vote) — 直接随机选择提交
2. 交互模式 (interactive_vote) — 显示选项等待用户选择，超时自动提交
"""

import random
import time
import threading
import sys
import requests
from typing import Optional

from .endpoints import ENDPOINTS
from .auth import Auth, CookieExpiredError
from .logger import setup_logger, VoteHistoryLogger
from .notifier import notify_new_poll
from .i18n import _

logger = setup_logger("autopoll.voter")


class VoteError(Exception):
    """投票错误。"""


class Voter:
    """
    自动投票器。

    获取 poll 的选项列表，支持交互式和自动投票。
    """

    def __init__(self, auth: Auth, history_logger: VoteHistoryLogger):
        """
        初始化投票器。

        :param auth: 已认证的 Auth 实例
        :param history_logger: 投票历史记录器
        """
        self.auth = auth
        self.history = history_logger

    def get_poll_options(self, poll_uid: str) -> dict:
        """
        获取 poll 的选项详情。

        :param poll_uid: Poll 唯一标识
        :return: Poll 数据字典（包含 options 列表）
        :raises VoteError: 获取失败时
        :raises CookieExpiredError: Cookie 过期时
        """
        url = ENDPOINTS['poll_data'].format(uid=poll_uid)
        try:
            r = self.auth.session.get(url, timeout=10)
            self.auth.check_response_status(r)
            r.raise_for_status()
            return r.json()
        except CookieExpiredError:
            raise
        except requests.RequestException as e:
            raise VoteError(f"获取 poll 选项失败: {e}")

    def _submit_vote(self, poll_uid: str, option_id: int,
                     option_value: str, poll_title: str) -> Optional[dict]:
        """
        向 PollEv 服务器提交投票。

        :param poll_uid: Poll 唯一标识
        :param option_id: 选项 ID
        :param option_value: 选项显示文本
        :param poll_title: Poll 标题
        :return: 响应数据
        """
        # 获取 CSRF Token
        csrf_token = self.auth.get_csrf_token()

        # 提交投票
        url = ENDPOINTS['respond_to_poll'].format(uid=poll_uid)
        r = self.auth.session.post(
            url,
            headers={'x-csrf-token': csrf_token},
            data={
                'option_id': option_id,
                'isPending': True,
                'source': 'pollev_page',
            },
            timeout=10,
        )

        self.auth.check_response_status(r)

        # 检查是否被锁定 (HTTP 422)
        if r.status_code == 422:
            try:
                error_data = r.json()
                error_detail = str(error_data).lower()
                if 'locked' in error_detail:
                    logger.warning(f"🔒 Poll 被锁定，主持人尚未开放投票，记录为失败。")
                    self.history.record_vote(
                        poll_id=poll_uid, poll_title=poll_title,
                        selected_option=str(option_value),
                        selected_option_id=option_id,
                        status="locked", response_code=422,
                    )
                    return {"status": "locked", "code": 422}
            except (ValueError, KeyError):
                pass

        # 记录投票结果
        status = "success" if r.status_code in (200, 201) else "failed"

        if status == "success":
            logger.info(_("vote.success", choice=option_value))
        else:
            logger.warning(_("vote.fail", code=r.status_code, text=r.text[:200]))

        self.history.record_vote(
            poll_id=poll_uid,
            poll_title=poll_title,
            selected_option=str(option_value),
            selected_option_id=option_id,
            status=status,
            response_code=r.status_code,
        )

        try:
            return r.json()
        except ValueError:
            return {"status": status, "code": r.status_code}

    def vote(self, poll_uid: str) -> Optional[dict]:
        """
        对指定 poll 随机投票（自动模式，不等待用户）。

        :param poll_uid: Poll 唯一标识
        :return: 投票响应数据，或 None（失败时）
        """
        try:
            poll_data = self.get_poll_options(poll_uid)
            options = poll_data.get('options', [])
            poll_title = poll_data.get('title', '未知标题')

            if not options:
                logger.warning(f"Poll [{poll_uid}] 没有可选选项，跳过。")
                self.history.record_vote(
                    poll_id=poll_uid, poll_title=poll_title,
                    selected_option="N/A", selected_option_id=0,
                    status="skipped", response_code=0,
                )
                return None

            selected = random.choice(options)
            option_id = selected.get('id')
            option_value = selected.get('value', selected.get('keyword', '未知选项'))

            logger.info(_("vote.poll_title", title=poll_title))
            logger.info(_("vote.options", options=[o.get('value', o.get('keyword', '?')) for o in options]))
            logger.info(_("vote.random_choice", choice=option_value))

            return self._submit_vote(poll_uid, option_id, option_value, poll_title)

        except CookieExpiredError:
            raise
        except VoteError as e:
            logger.error(_("vote.error", error=e))
            self.history.record_vote(
                poll_id=poll_uid, poll_title="fetch_failed",
                selected_option="N/A", selected_option_id=0,
                status="error", response_code=0,
            )
            return None
        except Exception as e:
            logger.error(_("vote.unknown_error", error=e))
            return None

    def interactive_vote(self, poll_uid: str, timeout: float = 30) -> Optional[dict]:
        """
        交互式投票：显示选项，等待用户输入，超时自动随机提交。

        :param poll_uid: Poll 唯一标识
        :param timeout: 等待用户输入的超时秒数
        :return: 投票响应数据，或 None
        """
        try:
            poll_data = self.get_poll_options(poll_uid)
            options = poll_data.get('options', [])
            poll_title = poll_data.get('title', '未知标题')

            if not options:
                logger.warning(f"Poll [{poll_uid}] 没有可选选项，跳过。")
                self.history.record_vote(
                    poll_id=poll_uid, poll_title=poll_title,
                    selected_option="N/A", selected_option_id=0,
                    status="skipped", response_code=0,
                )
                return None

            option_values = [
                o.get('value', o.get('keyword', '未知选项')) for o in options
            ]

            # 发送系统通知
            notify_new_poll(poll_title, option_values)

            # 在终端显示选项
            print(f"\n\033[96m{'='*50}")
            print(f"  🆕 新 Poll: {poll_title}")
            print(f"{'='*50}\033[0m")
            for i, val in enumerate(option_values, 1):
                print(f"  \033[93m[{i}]\033[0m {val}")
            print(f"\n  ⏳ 请在 {int(timeout)} 秒内输入选项编号（超时将自动随机选择）")
            print(f"  \033[90m{'─'*50}\033[0m")

            # 等待用户输入（带超时）
            user_choice = self._input_with_timeout(timeout, len(options))

            if user_choice is not None:
                selected = options[user_choice]
                logger.info(f"👤 用户手动选择了: {option_values[user_choice]}")
            else:
                selected = random.choice(options)
                logger.info(f"⏰ 超时！随机选择: {selected.get('value', selected.get('keyword', '?'))}")

            option_id = selected.get('id')
            option_value = selected.get('value', selected.get('keyword', '未知选项'))

            return self._submit_vote(poll_uid, option_id, option_value, poll_title)

        except CookieExpiredError:
            raise
        except VoteError as e:
            logger.error(f"❌ 投票失败: {e}")
            self.history.record_vote(
                poll_id=poll_uid, poll_title="获取失败",
                selected_option="N/A", selected_option_id=0,
                status="error", response_code=0,
            )
            return None
        except Exception as e:
            logger.error(f"❌ 未知错误: {e}")
            return None

    def _input_with_timeout(self, timeout: float, max_option: int) -> Optional[int]:
        """
        带超时和倒计时的用户输入。

        :param timeout: 超时秒数
        :param max_option: 最大选项编号
        :return: 用户选择的选项索引 (0-based)，或 None（超时）
        """
        result = [None]  # 用列表存结果以便线程修改
        input_done = threading.Event()

        def _read_input():
            try:
                while not input_done.is_set():
                    line = input("  >>> 输入选项编号: ").strip()
                    if not line:
                        continue
                    try:
                        choice = int(line)
                        if 1 <= choice <= max_option:
                            result[0] = choice - 1  # 转为 0-based 索引
                            input_done.set()
                            return
                        else:
                            print(f"  ⚠️ 请输入 1-{max_option} 之间的数字")
                    except ValueError:
                        print("  ⚠️ 请输入数字")
            except EOFError:
                pass

        # 启动输入线程
        input_thread = threading.Thread(target=_read_input, daemon=True)
        input_thread.start()

        # 倒计时显示
        remaining = int(timeout)
        while remaining > 0 and not input_done.is_set():
            if remaining <= 10 or remaining % 5 == 0:
                sys.stdout.write(f"\r  ⏳ 剩余 {remaining}s...  ")
                sys.stdout.flush()
            input_done.wait(1)
            remaining -= 1

        if not input_done.is_set():
            print(f"\r  ⏰ 时间到！自动选择中...        ")

        input_done.set()  # 确保输入线程也能退出
        return result[0]
