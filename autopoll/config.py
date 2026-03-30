"""
配置管理模块。

负责加载、保存和验证 config.json 配置文件。
首次运行时自动生成带默认值的配置模板。
"""

import json
import os
from uuid import uuid4

from .i18n import set_language


# 默认配置模板
DEFAULT_CONFIG = {
    "host": "letingzhang727",
    "cookies": {
        "polleverywhere_session_id": "<从浏览器 DevTools 获取>"
    },
    "poll_interval": 5,
    "answer_delay": 2,
    "user_choice_timeout": 30,
    "log_dir": "logs",
    "language": "auto",
    "llm_concurrency": 3
}

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


class ConfigError(Exception):
    """配置错误。"""


class Config:
    """管理 AutoPoll 配置。"""

    def __init__(self, config_path: str = None):
        self.config_path = config_path or CONFIG_PATH
        self._data = {}
        self.load()

    def load(self):
        """加载配置文件。若不存在则生成默认模板。"""
        if not os.path.exists(self.config_path):
            self._create_default()
            raise ConfigError(
                f"配置文件已生成: {self.config_path}\n"
                f"请编辑配置文件，填入有效的 Cookie 后重新运行程序。\n"
                f"Cookie 获取方式：浏览器登录 pollev.com → F12 → Application → Cookies → 复制 pe_auth_token 的值"
            )

        with open(self.config_path, 'r', encoding='utf-8') as f:
            self._data = json.load(f)

        self._validate()

        # 应用语言设置
        lang = self._data.get("language", "auto")
        if lang in ("zh", "en"):
            set_language(lang)

    def _create_default(self):
        """生成默认配置文件。"""
        os.makedirs(os.path.dirname(self.config_path) or '.', exist_ok=True)
        with open(self.config_path, 'w', encoding='utf-8') as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)

    def _validate(self):
        """验证配置项完整性。"""
        required_keys = ["host", "cookies", "poll_interval", "answer_delay", "log_dir"]
        for key in required_keys:
            if key not in self._data:
                raise ConfigError(f"配置缺少必要字段: {key}")

        cookies = self._data.get("cookies", {})
        if not cookies.get("polleverywhere_session_id") and not cookies.get("pe_auth_token"):
            raise ConfigError(
                "未检测到有效的认证 Cookie (polleverywhere_session_id)。\n"
                "请编辑 config.json，填入从浏览器获取的值。"
            )

    def save(self):
        """保存当前配置到文件。"""
        with open(self.config_path, 'w', encoding='utf-8') as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

    @property
    def host(self) -> str:
        return self._data["host"]

    @property
    def cookies(self) -> dict:
        return self._data["cookies"]

    @property
    def poll_interval(self) -> float:
        return self._data.get("poll_interval", 5)

    @property
    def answer_delay(self) -> float:
        return self._data.get("answer_delay", 2)

    @property
    def user_choice_timeout(self) -> float:
        return self._data.get("user_choice_timeout", 30)

    @property
    def log_dir(self) -> str:
        return self._data.get("log_dir", "logs")

    @property
    def language(self) -> str:
        return self._data.get("language", "auto")

    @property
    def llm_concurrency(self) -> int:
        return self._data.get("llm_concurrency", 3)

    @property
    def llm_enabled(self) -> bool:
        return self._data.get("llm_enabled", False)

    def update_cookie(self, key: str, value: str):
        """更新单个 Cookie 值并保存。"""
        self._data["cookies"][key] = value
        self.save()

    def generate_visit_cookies(self) -> dict:
        """生成 pollev_visitor 和 pollev_visit UUID Cookie。"""
        return {
            "pollev_visitor": str(uuid4()),
            "pollev_visit": str(uuid4()),
        }

    def to_dict(self) -> dict:
        return self._data.copy()

    def __repr__(self):
        return f"Config(host='{self.host}', config_path='{self.config_path}')"
