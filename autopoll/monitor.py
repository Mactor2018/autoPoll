"""
Poll 监控模块。

通过 Firehose 端点轮询检测新的 poll，
发现新 poll 时交由 Voter 处理。
"""

import json
import time
import requests
from typing import Optional

from .endpoints import ENDPOINTS
from .auth import Auth, CookieExpiredError
from .logger import setup_logger

logger = setup_logger("autopoll.monitor")


class PollMonitor:
    """
    PollEv Poll 监控器。

    持续轮询 Firehose 端点，检测新 poll 并返回 poll 信息。
    """

    def __init__(self, auth: Auth, poll_interval: float = 5):
        """
        初始化监控器。

        :param auth: 已认证的 Auth 实例
        :param poll_interval: 轮询间隔（秒）
        """
        self.auth = auth
        self.poll_interval = poll_interval
        self._running = False
        self._answered_polls = set()
        self._firehose_token = None
        self._retry_count = 0
        self._max_retries = 5

    @staticmethod
    def _timestamp() -> int:
        return round(time.time() * 1000)

    def _init_firehose(self):
        """初始化 Firehose Token。"""
        try:
            self._firehose_token = self.auth.get_firehose_token()
            if self._firehose_token:
                logger.info("Firehose Token 获取成功。")
            else:
                logger.info("该主持人不需要 Firehose Token，使用无 Token 模式。")
            self._retry_count = 0
        except CookieExpiredError:
            raise
        except Exception as e:
            logger.warning(f"获取 Firehose Token 失败: {e}")
            self._firehose_token = None

    def check_new_poll(self) -> Optional[dict]:
        """
        检查是否有新的 poll。

        :return: 包含 poll 信息的字典 {'uid': str, 'type': str, ...}，
                 或 None（无新 poll）
        :raises CookieExpiredError: Cookie 过期时
        """
        if self._firehose_token:
            url = ENDPOINTS['firehose_with_token'].format(
                host=self.auth.host,
                token=self._firehose_token,
                timestamp=self._timestamp()
            )
        else:
            url = ENDPOINTS['firehose_no_token'].format(
                host=self.auth.host,
                timestamp=self._timestamp()
            )

        try:
            r = self.auth.session.get(url, timeout=5)

            # 检查 Cookie 有效性
            self.auth.check_response_status(r)

            data = r.json()
            message = data.get('message')
            if not message:
                return None

            poll_info = json.loads(message)
            poll_uid = poll_info.get('uid')

            if not poll_uid:
                return None

            if poll_uid in self._answered_polls:
                return None

            # 重置重试计数
            self._retry_count = 0
            return poll_info

        except CookieExpiredError:
            raise
        except requests.exceptions.ReadTimeout:
            # Firehose 超时是正常的 —— 表示没有活跃 poll
            return None
        except (requests.RequestException, json.JSONDecodeError, KeyError):
            # 网络错误，使用指数退避重试
            self._retry_count += 1
            if self._retry_count >= self._max_retries:
                logger.warning(
                    f"连续 {self._max_retries} 次网络错误，"
                    f"尝试刷新 Firehose Token..."
                )
                self._init_firehose()
            return None

    def mark_answered(self, poll_uid: str):
        """标记 poll 已回答，避免重复投票。"""
        self._answered_polls.add(poll_uid)

    def start(self):
        """启动监控（设置标志位，实际循环在 main 中控制）。"""
        self._running = True
        self._init_firehose()
        logger.info(f"开始监控 [{self.auth.host}] 的 poll（间隔 {self.poll_interval}s）...")

    def stop(self):
        """停止监控。"""
        self._running = False
        logger.info("监控已停止。")

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def answered_count(self) -> int:
        return len(self._answered_polls)
