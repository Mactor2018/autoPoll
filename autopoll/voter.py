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

    def __init__(self, auth: Auth, history_logger: VoteHistoryLogger, config=None):
        """
        初始化投票器。

        :param auth: 已认证的 Auth 实例
        :param history_logger: 投票历史记录器
        :param config: Config 配置实例 (包含 llm_enabled)
        """
        self.auth = auth
        self.history = history_logger
        self.config = config
        self._last_locked_poll = None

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
                    logger.warning(f"🔒 Poll 被锁定，主持人尚未开放投票。")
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
            data = r.json()
            if isinstance(data, dict):
                data["status"] = status
            return data
        except ValueError:
            return {"status": status, "code": r.status_code}

    def _get_llm_recommendation(self, poll_title: str, option_values: list[str]) -> Optional[int]:
        if not self.config or not getattr(self.config, 'llm_enabled', False):
            return None
        
        try:
            import difflib
            from collections import Counter
            from autopoll.api.llm import client, get_n_responses

            prompt = f"{poll_title}\n==================================================\n"
            for i, opt in enumerate(option_values, 1):
                prompt += f" [{i}] {opt}\n"
            
            num_requests = getattr(self.config, 'llm_concurrency', 3)
            logger.info(f"🤖 正在请求 LLM 获取建议 (并发数: {num_requests})...")
            
            responses = get_n_responses(client, prompt, num_requests, answer_truncate=True)
            if not responses:
                logger.warning(f"🤖 LLM 未返回有效结果，请求失败或超时。")
                return None
                
            # Find most frequent response
            counts = Counter(responses)
            best_ans = counts.most_common(1)[0][0]
            
            # Match with option_values
            best_match_idx = None
            highest_ratio = 0.0
            for i, opt in enumerate(option_values):
                ratio = difflib.SequenceMatcher(None, best_ans.lower(), opt.lower()).ratio()
                if ratio > highest_ratio:
                    highest_ratio = ratio
                    best_match_idx = i
                if best_ans.lower() in opt.lower() or opt.lower() in best_ans.lower():
                    # Direct substring match
                    if ratio < 0.5:
                        highest_ratio = 0.5
                        best_match_idx = i
            
            if best_match_idx is not None:
                logger.info(f"🤖 LLM 建议选项: {option_values[best_match_idx]} (匹配度: {highest_ratio:.2f})")
                
                # 发送系统通知
                try:
                    from .notifier import notify_llm_recommendation
                    notify_llm_recommendation(poll_title, option_values[best_match_idx])
                except Exception:
                    pass
                
                return best_match_idx
        except Exception as e:
            logger.error(f"🤖 LLM 请求失败: {e}")
            
        return None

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

            state = poll_data.get('state', 'opened')
            if state != 'opened':
                if getattr(self, '_last_locked_poll', None) != poll_uid:
                    logger.warning(f"⏳ Poll [{poll_title}] 当前状态为 '{state}'，等待开放...")
                    self._last_locked_poll = poll_uid
                return {"status": "locked", "code": 422}
            
            self._last_locked_poll = None

            if not options:
                # Do not record vote history for polls without options (likely closed or unsupported)
                logger.warning(f"Poll [{poll_uid}] 没有可选选项 (状态: {state})，跳过。")
                return None

            selected = None
            if self.config and getattr(self.config, 'llm_enabled', False):
                option_values = [o.get('value', o.get('keyword', '未知选项')) for o in options]
                llm_idx = self._get_llm_recommendation(poll_title, option_values)
                if llm_idx is not None:
                    selected = options[llm_idx]

            if selected is None:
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

            state = poll_data.get('state', 'opened')
            if state != 'opened':
                if getattr(self, '_last_locked_poll', None) != poll_uid:
                    logger.warning(f"⏳ Poll [{poll_title}] 当前状态为 '{state}'，等待开放...")
                    self._last_locked_poll = poll_uid
                return {"status": "locked", "code": 422}
            
            self._last_locked_poll = None

            if not options:
                # Do not record vote history for polls without options (likely closed or unsupported)
                logger.warning(f"Poll [{poll_uid}] 没有可选选项 (状态: {state})，跳过。")
                return None

            option_values = [
                o.get('value', o.get('keyword', '未知选项')) for o in options
            ]

            # 发送系统通知
            notify_new_poll(poll_title, option_values)

            # 在后台启动 LLM 请求（如果有）
            llm_future = None
            if self.config and getattr(self.config, 'llm_enabled', False):
                from concurrent.futures import ThreadPoolExecutor
                executor = ThreadPoolExecutor(max_workers=1)
                llm_future = executor.submit(self._get_llm_recommendation, poll_title, option_values)

            # 在终端显示选项
            print(f"\n\033[96m{'='*50}")
            print(f"  🆕 新 Poll: {poll_title}")
            print(f"{'='*50}\033[0m")
            for i, val in enumerate(option_values, 1):
                print(f"  \033[93m[{i}]\033[0m {val}")
            print(f"\n  ⏳ 请在 {int(timeout)} 秒内输入选项编号（超时将自动选择）")
            print(f"  \033[90m{'─'*50}\033[0m")

            # 等待用户输入（带超时）
            user_choice = self._input_with_timeout(timeout, len(options))

            if user_choice is not None:
                selected = options[user_choice]
                logger.info(f"👤 用户手动选择了: {option_values[user_choice]}")
            else:
                selected = None
                if llm_future:
                    if not llm_future.done():
                        print(f"\n  🤖 LLM 仍在思考中，为它最多延长 60 秒等待...")
                        user_choice_extra = self._input_with_timeout(60, len(options), break_future=llm_future)
                        if user_choice_extra == -2:
                            # LLM returned during the extra 60s!
                            try:
                                llm_idx = llm_future.result(timeout=1)
                                if llm_idx is not None:
                                    selected = options[llm_idx]
                                    logger.info(f"⏰ LLM 结束思考！使用 LLM 推荐: {selected.get('value', selected.get('keyword', '?'))}")
                            except Exception:
                                pass
                        elif user_choice_extra is not None and user_choice_extra >= 0:
                            selected = options[user_choice_extra]
                            logger.info(f"👤 用户手动选择了(延时期间): {option_values[user_choice_extra]}")
                        else:
                            # Timed out again
                            pass
                    else:
                        # LLM already done
                        try:
                            # Waiting a tiny bit just in case it finishes at the exact same sec as timeout
                            llm_idx = llm_future.result(timeout=1)
                            if llm_idx is not None:
                                selected = options[llm_idx]
                                logger.info(f"⏰ 超时！使用 LLM 推荐: {selected.get('value', selected.get('keyword', '?'))}")
                        except Exception as e:
                            pass
                
                if selected is None:
                    selected = random.choice(options)
                    logger.info(f"⏰ 超时！未获取到 LLM 返回，随机选择: {selected.get('value', selected.get('keyword', '?'))}")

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

    def _input_with_timeout(self, timeout: float, max_option: int, break_future=None) -> Optional[int]:
        """
        带超时和倒计时的用户输入。不使用原生的 input() 以避免阻塞后台线程。

        :param timeout: 超时秒数
        :param max_option: 最大选项编号
        :param break_future: 可选的 concurrent.futures.Future 对象，如果它完成则提前结束并返回 -2。
        :return: 用户选择的选项索引 (0-based)，提前结束返回 -2，超时返回 None
        """
        import sys
        
        start_time = time.time()
        result_str = ""
        last_remaining = int(timeout) + 1

        if sys.platform != 'win32':
            import select
            import termios
            import tty
            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            tty.setcbreak(fd)

        try:
            while time.time() - start_time < timeout:
                if break_future is not None and break_future.done():
                    return -2

                remaining = int(timeout - (time.time() - start_time))
                if remaining != last_remaining:
                    # \033[K 清除到行尾
                    sys.stdout.write(f"\r  ⏳ 剩余 {remaining}s | >>> 输入选项编号: {result_str}\033[K")
                    sys.stdout.flush()
                    last_remaining = remaining

                char = None
                if sys.platform == 'win32':
                    import msvcrt
                    if msvcrt.kbhit():
                        try:
                            char = msvcrt.getch().decode('utf-8')
                        except UnicodeDecodeError:
                            pass
                else:
                    import select
                    if select.select([sys.stdin], [], [], 0) == ([sys.stdin], [], []):
                        char = sys.stdin.read(1)

                if char:
                    if char in ('\r', '\n'):
                        print()
                        try:
                            choice = int(result_str.strip())
                            if 1 <= choice <= max_option:
                                return choice - 1
                            else:
                                print(f"  ⚠️ 请输入 1-{max_option} 之间的数字")
                                result_str = ""
                                last_remaining = -1
                        except ValueError:
                            print("\n  ⚠️ 请输入数字")
                            result_str = ""
                            last_remaining = -1
                    elif char in ('\x08', '\x7f'): # backspace
                        if result_str:
                            result_str = result_str[:-1]
                            last_remaining = -1
                    else:
                        if char.isprintable():
                            result_str += char
                            last_remaining = -1

                time.sleep(0.05)
        finally:
            if sys.platform != 'win32':
                import termios
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

        print(f"\r  ⏰ 时间到！自动选择中...\033[K")
        return None
