"""
AutoPoll 国际化（i18n）模块。

根据系统区域设置自动选择语言（中文或英文）。
也支持在 config.json 中通过 "language": "zh" / "en" 强制指定。

用法:
    from autopoll.i18n import _
    print(_("monitor.started"))
"""

import locale
import os
from typing import Optional

# ── 翻译字典 ─────────────────────────────────────────────────────────────────

TRANSLATIONS: dict[str, dict[str, str]] = {
    # ── main.py ──────────────────────────────────────────────────────────────
    "banner.subtitle": {
        "zh": "PollEverywhere 自动投票工具",
        "en": "PollEverywhere Automation Tool",
    },
    "main.target_host": {
        "zh": "目标主持人: {host}",
        "en": "Target host: {host}",
    },
    "main.mode": {
        "zh": "运行模式: {mode}",
        "en": "Running mode: {mode}",
    },
    "main.mode.auto": {
        "zh": "自动模式",
        "en": "Auto Mode",
    },
    "main.mode.interactive": {
        "zh": "交互模式",
        "en": "Interactive Mode",
    },
    "main.validating_cookie": {
        "zh": "正在验证 Cookie...",
        "en": "Validating cookie...",
    },
    "main.cookie_ok": {
        "zh": "✅ Cookie 验证通过！",
        "en": "✅ Cookie validated successfully!",
    },
    "main.cookie_expired_update": {
        "zh": "请更新 config.json 中的 Cookie 后重试。",
        "en": "Please update the cookie in config.json and retry.",
    },
    "main.cookie_warn": {
        "zh": "⚠️ Cookie 验证未能确认: {error}",
        "en": "⚠️ Cookie validation inconclusive: {error}",
    },
    "main.continue_anyway": {
        "zh": "将继续尝试运行...",
        "en": "Continuing anyway...",
    },
    "main.new_poll": {
        "zh": "🆕 检测到新 poll！(类型: {type}, ID: {uid})",
        "en": "🆕 New poll detected! (type: {type}, ID: {uid})",
    },
    "main.answer_delay": {
        "zh": "   等待 {delay}s 后投票...",
        "en": "   Waiting {delay}s before voting...",
    },
    "main.voted_count": {
        "zh": "📊 已投票 poll 数: {count}",
        "en": "📊 Polls voted: {count}",
    },
    "main.shutdown": {
        "zh": "收到退出信号，正在停止...",
        "en": "Shutdown signal received, stopping...",
    },
    "main.cookie_expired_input": {
        "zh": "请更新 config.json 中的 Cookie，然后按 Enter 继续...",
        "en": "Please update cookie in config.json, then press Enter to continue...",
    },
    "main.cookie_refreshed": {
        "zh": "✅ 新 Cookie 验证通过！继续监控...",
        "en": "✅ New cookie validated! Resuming monitoring...",
    },
    "main.exit": {
        "zh": "AutoPoll 已退出。再见！👋",
        "en": "AutoPoll exited. Goodbye! 👋",
    },
    "main.gui_error": {
        "zh": "GUI 模块加载失败: {error}",
        "en": "Failed to load GUI module: {error}",
    },
    "main.gui_tkinter": {
        "zh": "请确保 tkinter 可用。",
        "en": "Please ensure tkinter is available.",
    },
    "history.title": {
        "zh": "📊 投票统计",
        "en": "📊 Vote Statistics",
    },
    "history.total": {
        "zh": "  总投票数: {total}",
        "en": "  Total votes: {total}",
    },
    "history.success": {
        "zh": "  成功: {n}",
        "en": "  Success: {n}",
    },
    "history.failed": {
        "zh": "  失败: {n}",
        "en": "  Failed: {n}",
    },
    "history.recent": {
        "zh": "  最近 {n} 条记录:",
        "en": "  Last {n} records:",
    },
    "argparse.description": {
        "zh": "AutoPoll — PollEverywhere 自动投票工具",
        "en": "AutoPoll — PollEverywhere Automation Tool",
    },
    "argparse.epilog": {
        "zh": (
            "示例:\n"
            "  python main.py              交互模式（通知 + 等待用户选择）\n"
            "  python main.py --auto       自动模式（静默随机投票）\n"
            "  python main.py --gui        GUI 图形界面模式\n"
            "  python main.py --history    查看投票历史\n\n"
            "Cookie 获取方式：\n"
            "  1. 浏览器登录 pollev.com\n"
            "  2. F12 打开 DevTools → Application → Cookies\n"
            "  3. 复制 polleverywhere_session_id 的值\n"
            "  4. 粘贴到 config.json 的 cookies 字段\n"
        ),
        "en": (
            "Examples:\n"
            "  python main.py              Interactive mode (notify + wait for choice)\n"
            "  python main.py --auto       Auto mode (silent random vote)\n"
            "  python main.py --gui        GUI mode\n"
            "  python main.py --history    View vote history\n\n"
            "How to get your cookie:\n"
            "  1. Log in to pollev.com in your browser\n"
            "  2. Press F12 → Application → Cookies\n"
            "  3. Copy the value of polleverywhere_session_id\n"
            "  4. Paste it into the cookies field in config.json\n"
        ),
    },
    "argparse.history": {
        "zh": "查看投票历史和统计",
        "en": "Show vote history and statistics",
    },
    "argparse.auto": {
        "zh": "自动模式: 检测到 poll 后立即随机投票，不等待用户",
        "en": "Auto mode: instantly vote randomly when a poll is detected",
    },
    "argparse.gui": {
        "zh": "启动 GUI 图形界面模式",
        "en": "Launch GUI mode",
    },
    "argparse.config": {
        "zh": "指定配置文件路径（默认: config.json）",
        "en": "Path to config file (default: config.json)",
    },
    # ── monitor.py ────────────────────────────────────────────────────────────
    "monitor.firehose_ok": {
        "zh": "Firehose Token 获取成功。",
        "en": "Firehose token acquired.",
    },
    "monitor.firehose_no_token": {
        "zh": "该主持人不需要 Firehose Token，使用无 Token 模式。",
        "en": "Host requires no Firehose token, using token-less mode.",
    },
    "monitor.firehose_fail": {
        "zh": "获取 Firehose Token 失败: {error}",
        "en": "Failed to acquire Firehose token: {error}",
    },
    "monitor.started": {
        "zh": "开始监控 [{host}] 的 poll（间隔 {interval}s）...",
        "en": "Monitoring [{host}] for polls (interval: {interval}s)...",
    },
    "monitor.stopped": {
        "zh": "监控已停止。",
        "en": "Monitoring stopped.",
    },
    "monitor.retrying_firehose": {
        "zh": "连续 {n} 次网络错误，尝试刷新 Firehose Token...",
        "en": "Network error {n} times in a row, refreshing Firehose token...",
    },
    # ── voter.py ─────────────────────────────────────────────────────────────
    "vote.poll_title": {
        "zh": "🎯 Poll: {title}",
        "en": "🎯 Poll: {title}",
    },
    "vote.options": {
        "zh": "   可选项: {options}",
        "en": "   Options: {options}",
    },
    "vote.random_choice": {
        "zh": "   随机选择: {choice}",
        "en": "   Random choice: {choice}",
    },
    "vote.no_options": {
        "zh": "Poll [{uid}] 没有可选选项，跳过。",
        "en": "Poll [{uid}] has no options, skipping.",
    },
    "vote.success": {
        "zh": "✅ 投票成功！选择了 [{choice}]",
        "en": "✅ Vote submitted! Chose [{choice}]",
    },
    "vote.fail": {
        "zh": "⚠️ 投票可能失败 (HTTP {code}): {text}",
        "en": "⚠️ Vote may have failed (HTTP {code}): {text}",
    },
    "vote.locked": {
        "zh": "🔒 Poll 被锁定，主持人尚未开放投票，记录为失败。",
        "en": "🔒 Poll is locked by the presenter, recording as failed.",
    },
    "vote.error": {
        "zh": "❌ 投票失败: {error}",
        "en": "❌ Vote failed: {error}",
    },
    "vote.unknown_error": {
        "zh": "❌ 未知错误: {error}",
        "en": "❌ Unknown error: {error}",
    },
    "vote.user_choice": {
        "zh": "👤 用户手动选择了: {choice}",
        "en": "👤 User selected: {choice}",
    },
    "vote.timeout_random": {
        "zh": "⏰ 超时！随机选择: {choice}",
        "en": "⏰ Timeout! Random choice: {choice}",
    },
    "vote.interactive_prompt": {
        "zh": "\n[{title}]\n选项:\n",
        "en": "\n[{title}]\nOptions:\n",
    },
    "vote.interactive_input": {
        "zh": "请输入选项编号 (1-{n})，{sec}s 后自动随机选择: ",
        "en": "Enter option number (1-{n}), auto-selecting in {sec}s: ",
    },
    "vote.interactive_invalid": {
        "zh": "无效输入，使用随机选择。",
        "en": "Invalid input, using random choice.",
    },
    # ── auth.py ───────────────────────────────────────────────────────────────
    "auth.cookie_expired": {
        "zh": "Cookie 已过期或无效 (HTTP {code})，请重新获取 polleverywhere_session_id。",
        "en": "Cookie expired or invalid (HTTP {code}). Please refresh your polleverywhere_session_id.",
    },
    "auth.no_cookie": {
        "zh": "未找到有效的 Cookie。请在 config.json 中设置 polleverywhere_session_id。",
        "en": "No valid cookie found. Please set polleverywhere_session_id in config.json.",
    },
    # ── notifier.py ───────────────────────────────────────────────────────────
    "notifier.title": {
        "zh": "🆕 新 Poll 检测到！",
        "en": "🆕 New Poll Detected!",
    },
    "notifier.options_label": {
        "zh": "选项",
        "en": "Options",
    },
    # ── gui.py ────────────────────────────────────────────────────────────────
    "gui.title": {
        "zh": "AutoPoll v2.0 — 自动投票",
        "en": "AutoPoll v2.0 — Auto-Vote",
    },
    "gui.header": {
        "zh": "🗳️ AutoPoll",
        "en": "🗳️ AutoPoll",
    },
    "gui.status_label": {
        "zh": " 状态 ",
        "en": " Status ",
    },
    "gui.host": {
        "zh": "主持人:",
        "en": "Host:",
    },
    "gui.status": {
        "zh": "状态:",
        "en": "Status:",
    },
    "gui.votes_count": {
        "zh": "已投票:",
        "en": "Votes:",
    },
    "gui.timeout_label": {
        "zh": "选择超时:",
        "en": "Timeout:",
    },
    "gui.btn_start": {
        "zh": "▶ 开始监控",
        "en": "▶ Start",
    },
    "gui.btn_stop": {
        "zh": "⏹ 停止监控",
        "en": "⏹ Stop",
    },
    "gui.btn_log": {
        "zh": "📜 日志",
        "en": "📜 Log",
    },
    "gui.history_frame": {
        "zh": " 投票历史 ",
        "en": " Vote History ",
    },
    "gui.log_frame": {
        "zh": " 运行日志 ",
        "en": " Runtime Log ",
    },
    "gui.col_time": {
        "zh": "时间",
        "en": "Time",
    },
    "gui.col_title": {
        "zh": "Poll 标题",
        "en": "Poll Title",
    },
    "gui.col_option": {
        "zh": "选择",
        "en": "Choice",
    },
    "gui.col_status": {
        "zh": "状态",
        "en": "Status",
    },
    "gui.status.idle": {
        "zh": "⏹ 未启动",
        "en": "⏹ Idle",
    },
    "gui.status.connecting": {
        "zh": "🔄 连接中...",
        "en": "🔄 Connecting...",
    },
    "gui.status.monitoring": {
        "zh": "🟢 监控中",
        "en": "🟢 Monitoring",
    },
    "gui.status.stopped": {
        "zh": "⏹ 已停止",
        "en": "⏹ Stopped",
    },
    "gui.status.cookie_invalid": {
        "zh": "❌ Cookie 无效",
        "en": "❌ Invalid Cookie",
    },
    "gui.log.init": {
        "zh": "正在初始化认证...",
        "en": "Initializing authentication...",
    },
    "gui.log.cookie_warn": {
        "zh": "⚠️ Cookie 验证未能确认: {error}，继续尝试...",
        "en": "⚠️ Cookie validation inconclusive: {error}, continuing...",
    },
    "gui.log.started": {
        "zh": "✅ 开始监控 [{host}]",
        "en": "✅ Monitoring started [{host}]",
    },
    "gui.log.stopped": {
        "zh": "⏹ 监控已停止。",
        "en": "⏹ Monitoring stopped.",
    },
    "gui.log.new_poll": {
        "zh": "🆕 新 poll！(类型: {type})",
        "en": "🆕 New poll! (type: {type})",
    },
    "gui.log.no_options": {
        "zh": "Poll [{uid}] 无选项，跳过。",
        "en": "Poll [{uid}] has no options, skipping.",
    },
    "gui.log.submitting": {
        "zh": "✉️ 提交投票: {choice}",
        "en": "✉️ Submitting vote: {choice}",
    },
    "gui.log.vote_ok": {
        "zh": "✅ 投票成功: {title} → {choice}",
        "en": "✅ Vote success: {title} → {choice}",
    },
    "gui.log.vote_fail": {
        "zh": "❌ 投票失败: {title} → {choice}",
        "en": "❌ Vote failed: {title} → {choice}",
    },
    "gui.log.vote_error": {
        "zh": "❌ 投票出错: {error}",
        "en": "❌ Vote error: {error}",
    },
    "gui.log.network_error": {
        "zh": "⚠️ 错误: {error}",
        "en": "⚠️ Error: {error}",
    },
    "gui.error.cookie_expired": {
        "zh": "Cookie 已过期！请更新后重新开始。",
        "en": "Cookie expired! Please update and restart.",
    },
    "gui.error.cookie_expired_short": {
        "zh": "Cookie 已过期！",
        "en": "Cookie expired!",
    },
    "gui.error.title": {
        "zh": "错误",
        "en": "Error",
    },
    "gui.error.cookie_title": {
        "zh": "Cookie 过期",
        "en": "Cookie Expired",
    },
    # ── dialog.py (PollDialog) ────────────────────────────────────────────────
    "dialog.title": {
        "zh": "🆕 新 Poll 检测到！",
        "en": "🆕 New Poll Detected!",
    },
    "dialog.sub_header": {
        "zh": "🗳️ 新 Poll",
        "en": "🗳️ New Poll",
    },
    "dialog.prompt": {
        "zh": "请选择一个选项:",
        "en": "Please select an option:",
    },
    "dialog.countdown": {
        "zh": "⏳ {sec}s 后自动随机选择...",
        "en": "⏳ Auto-selecting randomly in {sec}s...",
    },
}

# ── 语言检测 ─────────────────────────────────────────────────────────────────

_current_lang: Optional[str] = None


def _detect_language() -> str:
    """
    检测系统语言。

    优先级:
    1. 环境变量 AUTOPOLL_LANG
    2. 系统区域设置 (locale)
    3. 默认: 英文
    """
    # 环境变量覆盖
    env_lang = os.environ.get("AUTOPOLL_LANG", "").lower()
    if env_lang in ("zh", "en"):
        return env_lang

    try:
        lang_code = locale.getdefaultlocale()[0] or ""
        if lang_code.startswith("zh"):
            return "zh"
    except Exception:
        pass

    return "en"


def set_language(lang: str):
    """强制设置语言 ("zh" 或 "en")。"""
    global _current_lang
    if lang in ("zh", "en"):
        _current_lang = lang


def get_language() -> str:
    """返回当前语言代码。"""
    global _current_lang
    if _current_lang is None:
        _current_lang = _detect_language()
    return _current_lang


def _(key: str, **kwargs) -> str:
    """
    返回翻译后的字符串。

    :param key: 翻译键
    :param kwargs: 格式化变量
    :return: 翻译字符串，支持 str.format(**kwargs)
    """
    lang = get_language()
    entry = TRANSLATIONS.get(key)
    if entry is None:
        return key  # 未找到时返回 key 本身

    text = entry.get(lang) or entry.get("en") or key
    if kwargs:
        try:
            text = text.format(**kwargs)
        except KeyError:
            pass
    return text
