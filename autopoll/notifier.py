"""
Windows 11 系统通知模块。

检测到新 poll 时弹出 Windows Toast 通知提醒用户。
"""

import sys
from .logger import setup_logger
from .i18n import _

logger = setup_logger("autopoll.notifier")

# win11toast 仅在 Windows 上可用
_toast_available = False

if sys.platform == "win32":
    try:
        from win11toast import notify
        _toast_available = True
    except ImportError:
        logger.warning(
            "win11toast 未安装，系统通知功能不可用。"
            "请运行: pip install win11toast"
        )


def notify_new_poll(title: str, options: list[str] | None = None):
    """
    发送 Windows 11 Toast 通知。

    :param title: Poll 标题
    :param options: 可选的选项列表（用于通知正文）
    """
    if not _toast_available:
        return

    body = _("notifier.title")
    if options:
        options_label = _("notifier.options_label")
        body += f"\n{options_label}: " + " / ".join(options[:5])

    try:
        notify(
            title=f"🗳️ {title}",
            body=body,
            app_id="AutoPoll",
            duration="short",
        )
    except Exception as e:
        logger.debug(f"Notification failed: {e}")

def notify_llm_recommendation(title: str, recommendation: str):
    """
    发送 Windows 11 Toast 通知提醒 LLM 推荐答案。
    """
    if not _toast_available:
        return

    try:
        notify(
            title=f"🤖 AutoPoll AI 推荐",
            body=f"{title}\n建议选择: {recommendation}",
            app_id="AutoPoll",
            duration="short",
        )
    except Exception as e:
        logger.debug(f"LLM Notification failed: {e}")
