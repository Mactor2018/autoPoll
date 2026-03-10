"""
Cookie 认证模块。

通过 Cookie 登录 PollEv，支持有效性检测和过期提醒。
"""

import requests
import time
from uuid import uuid4
from typing import Optional

from .endpoints import ENDPOINTS
from .logger import setup_logger

logger = setup_logger("autopoll.auth")


class AuthError(Exception):
    """认证错误。"""


class CookieExpiredError(AuthError):
    """Cookie 已过期。"""


class Auth:
    """
    PollEv Cookie 认证管理器。

    通过加载用户提供的 Cookie 建立认证会话，
    并提供有效性检测和自动过期提醒。
    """

    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )

    def __init__(self, host: str, cookies: dict):
        """
        初始化认证管理器。

        :param host: PollEv 主持人标识（如 'letingzhang727'）
        :param cookies: Cookie 字典，包含 polleverywhere_session_id 或 pe_auth_token
        """
        self.host = host
        self._cookies = cookies
        self.session = self._create_session()

    def _create_session(self) -> requests.Session:
        """创建并配置 HTTP Session。"""
        session = requests.Session()
        session.headers.update({
            'User-Agent': self.USER_AGENT,
            'Accept': 'application/json',
        })

        # 注入用户提供的 Cookie
        for name, value in self._cookies.items():
            session.cookies.set(name, value)

        # 自动生成 visitor / visit UUID Cookie
        session.cookies.set('pollev_visitor', str(uuid4()))
        session.cookies.set('pollev_visit', str(uuid4()))

        return session

    @staticmethod
    def _timestamp() -> int:
        """生成毫秒级时间戳。"""
        return round(time.time() * 1000)

    def get_csrf_token(self) -> str:
        """
        获取 CSRF Token。

        :return: CSRF token 字符串
        :raises AuthError: 获取失败时
        """
        url = ENDPOINTS['csrf'].format(timestamp=self._timestamp())
        try:
            r = self.session.get(url, timeout=10)
            r.raise_for_status()
            return r.json()['token']
        except (requests.RequestException, KeyError) as e:
            raise AuthError(f"获取 CSRF Token 失败: {e}")

    def validate_cookie(self) -> bool:
        """
        验证当前 Cookie 是否有效。

        通过调用 firehose_auth 端点检测登录状态。

        :return: True 表示 Cookie 有效
        :raises CookieExpiredError: Cookie 无效或已过期
        """
        url = ENDPOINTS['firehose_auth'].format(
            host=self.host,
            timestamp=self._timestamp()
        )
        try:
            r = self.session.get(url, timeout=10)

            if r.status_code in (401, 403):
                raise CookieExpiredError(
                    "Cookie 已过期或无效！\n"
                    "请重新从浏览器获取 polleverywhere_session_id 值，\n"
                    "更新 config.json 后重新运行程序。"
                )

            if r.status_code == 404:
                raise AuthError(
                    f"主持人 '{self.host}' 不存在，请检查 config.json 中的 host 设置。"
                )

            r.raise_for_status()

            # 尝试解析返回数据检查有效性
            data = r.json()
            if "presenter not found" in str(data).lower():
                raise AuthError(f"主持人 '{self.host}' 不存在。")

            return True

        except requests.RequestException as e:
            if isinstance(e, (AuthError, CookieExpiredError)):
                raise
            raise AuthError(f"验证 Cookie 时网络错误: {e}")

    def get_firehose_token(self) -> Optional[str]:
        """
        获取 Firehose Token。

        某些主持人不需要 token（返回 null），这种情况也是正常的。

        :return: Firehose token 字符串，或 None
        :raises CookieExpiredError: Cookie 无效时
        """
        url = ENDPOINTS['firehose_auth'].format(
            host=self.host,
            timestamp=self._timestamp()
        )
        try:
            r = self.session.get(url, timeout=10)

            if r.status_code in (401, 403):
                raise CookieExpiredError(
                    "Cookie 已过期！请更新 config.json 中的 pe_auth_token。"
                )

            r.raise_for_status()
            token = r.json().get('firehose_token')
            return token

        except requests.RequestException as e:
            if isinstance(e, (AuthError, CookieExpiredError)):
                raise
            raise AuthError(f"获取 Firehose Token 失败: {e}")

    def check_response_status(self, response: requests.Response) -> bool:
        """
        检查 API 响应是否表示 Cookie 过期。

        在运行中调用此方法检测每个 API 响应，发现过期则抛出异常。

        :param response: HTTP 响应对象
        :return: True 表示响应正常
        :raises CookieExpiredError: 响应表示未授权
        """
        if response.status_code in (401, 403):
            raise CookieExpiredError(
                "Cookie 已过期！请更新 config.json 中的 pe_auth_token，\n"
                "然后重新运行程序。"
            )
        return True

    def refresh_session(self, new_cookies: dict):
        """
        使用新的 Cookie 刷新会话（无需重启程序）。

        :param new_cookies: 新的 Cookie 字典
        """
        self._cookies = new_cookies
        self.session.close()
        self.session = self._create_session()
        logger.info("会话已使用新 Cookie 刷新。")

    def close(self):
        """关闭 HTTP 会话。"""
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
