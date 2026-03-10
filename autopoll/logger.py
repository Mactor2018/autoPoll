"""
日志 & 投票历史记录模块。

双通道日志：
1. 控制台日志 —— 彩色实时输出运行状态
2. 投票历史文件 —— JSONL 格式写入 logs/vote_history.jsonl
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone, timedelta


# 北京时区 (UTC+8)
CST = timezone(timedelta(hours=8))


class ColorFormatter(logging.Formatter):
    """终端彩色日志格式化器。"""

    COLORS = {
        logging.DEBUG: "\033[90m",      # 灰色
        logging.INFO: "\033[92m",       # 绿色
        logging.WARNING: "\033[93m",    # 黄色
        logging.ERROR: "\033[91m",      # 红色
        logging.CRITICAL: "\033[95m",   # 紫色
    }
    RESET = "\033[0m"

    def format(self, record):
        color = self.COLORS.get(record.levelno, self.RESET)
        # 时间戳用灰色
        timestamp = datetime.now(CST).strftime("%H:%M:%S")
        prefix = f"\033[90m[{timestamp}]\033[0m {color}"
        message = super().format(record)
        return f"{prefix}{message}{self.RESET}"


def setup_logger(name: str = "autopoll", level: int = logging.INFO) -> logging.Logger:
    """
    设置并返回带彩色输出的控制台 Logger。

    :param name: Logger 名称
    :param level: 日志级别
    :return: 配置好的 Logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False  # 防止日志重复输出

    # 避免重复添加 handler
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)
        handler.setFormatter(ColorFormatter("%(message)s"))
        logger.addHandler(handler)

    return logger


class VoteHistoryLogger:
    """
    投票历史记录器。

    将每次投票记录以 JSONL 格式追加写入日志文件。
    """

    def __init__(self, log_dir: str = "logs"):
        self.log_dir = log_dir
        self.log_file = os.path.join(log_dir, "vote_history.jsonl")
        os.makedirs(log_dir, exist_ok=True)

    def record_vote(self, poll_id: str, poll_title: str,
                    selected_option: str, selected_option_id: int,
                    status: str, response_code: int):
        """
        记录一次投票。

        :param poll_id: Poll 唯一标识
        :param poll_title: Poll 标题
        :param selected_option: 选中的选项文本
        :param selected_option_id: 选中的选项 ID
        :param status: 投票状态 (success/failed)
        :param response_code: HTTP 响应码
        """
        record = {
            "timestamp": datetime.now(CST).isoformat(),
            "poll_id": poll_id,
            "poll_title": poll_title,
            "selected_option": selected_option,
            "selected_option_id": selected_option_id,
            "status": status,
            "response_code": response_code,
        }

        with open(self.log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')

    def get_history(self, limit: int = 50) -> list:
        """
        读取最近的投票历史记录。

        :param limit: 最多返回的记录数
        :return: 投票记录列表（最新在前）
        """
        if not os.path.exists(self.log_file):
            return []

        records = []
        with open(self.log_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))

        # 返回最新的若干条，倒序
        return records[-limit:][::-1]

    def get_stats(self) -> dict:
        """获取投票统计信息。"""
        history = self.get_history(limit=999999)
        total = len(history)
        success = sum(1 for r in history if r.get("status") == "success")
        failed = total - success
        return {
            "total": total,
            "success": success,
            "failed": failed,
        }
