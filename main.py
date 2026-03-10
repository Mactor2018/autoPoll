"""
AutoPoll — PollEverywhere 自动投票工具

监控指定主持人的 poll，检测到新 poll 后通知用户并等待选择，
超时则自动随机投票。

用法:
    python main.py              # 交互模式（通知 + 等待用户选择）
    python main.py --auto       # 自动模式（静默随机投票）
    python main.py --gui        # GUI 模式
    python main.py --help       # 查看帮助

首次运行会自动生成 config.json 模板，请编辑后重新运行。
"""

import argparse
import sys
import time
import signal

from autopoll.config import Config, ConfigError
from autopoll.auth import Auth, AuthError, CookieExpiredError
from autopoll.monitor import PollMonitor
from autopoll.voter import Voter
from autopoll.logger import setup_logger, VoteHistoryLogger


logger = setup_logger("autopoll")

# 优雅退出标志
_shutdown = False


def signal_handler(signum, frame):
    """处理 Ctrl+C 信号。"""
    global _shutdown
    _shutdown = True
    print()  # 换行
    logger.info("收到退出信号，正在停止...")


def print_banner():
    """打印启动横幅。"""
    banner = """
\033[96m╔══════════════════════════════════════════╗
║         🗳️  AutoPoll v2.0.0  🗳️          ║
║   PollEverywhere 自动投票工具             ║
╚══════════════════════════════════════════╝\033[0m
"""
    print(banner)


def print_history(history_logger: VoteHistoryLogger):
    """打印投票历史统计。"""
    stats = history_logger.get_stats()
    history = history_logger.get_history(limit=10)

    print(f"\n\033[96m{'='*45}")
    print(f"  📊 投票统计")
    print(f"{'='*45}\033[0m")
    print(f"  总投票数: {stats['total']}")
    print(f"  成功: \033[92m{stats['success']}\033[0m")
    print(f"  失败: \033[91m{stats['failed']}\033[0m")

    if history:
        print(f"\n\033[96m  最近 {len(history)} 条记录:\033[0m")
        for record in history:
            ts = record['timestamp'][:19]
            status_icon = "✅" if record['status'] == 'success' else "❌"
            print(f"  {status_icon} [{ts}] {record['poll_title'][:25]} → {record['selected_option']}")
    print()


def run_cli(config: Config, auto_mode: bool = False):
    """
    运行终端 CLI 模式。

    :param config: 配置对象
    :param auto_mode: True=自动随机投票，False=交互式（通知+等待用户选择）
    """
    global _shutdown

    # 设置信号处理
    signal.signal(signal.SIGINT, signal_handler)

    # 初始化日志目录
    history_logger = VoteHistoryLogger(config.log_dir)

    # 初始化认证
    logger.info(f"目标主持人: {config.host}")
    mode_str = "自动模式" if auto_mode else "交互模式"
    logger.info(f"运行模式: {mode_str}")
    logger.info("正在验证 Cookie...")

    auth = Auth(host=config.host, cookies=config.cookies)

    try:
        auth.validate_cookie()
        logger.info("✅ Cookie 验证通过！")
    except CookieExpiredError as e:
        logger.error(f"❌ {e}")
        logger.error("请更新 config.json 中的 Cookie 后重试。")
        return 1
    except AuthError as e:
        logger.warning(f"⚠️ Cookie 验证未能确认: {e}")
        logger.info("将继续尝试运行...")

    # 初始化监控器和投票器
    monitor = PollMonitor(auth, poll_interval=config.poll_interval)
    voter = Voter(auth, history_logger)

    # 启动监控
    monitor.start()

    try:
        while not _shutdown and monitor.is_running:
            try:
                poll_info = monitor.check_new_poll()

                if poll_info:
                    poll_uid = poll_info.get('uid', '')
                    poll_type = poll_info.get('type', 'unknown')
                    logger.info(f"🆕 检测到新 poll！(类型: {poll_type}, ID: {poll_uid})")

                    # 等待一小段时间再投票（避免太快）
                    if config.answer_delay > 0:
                        logger.info(f"   等待 {config.answer_delay}s 后投票...")
                        time.sleep(config.answer_delay)

                    if _shutdown:
                        break

                    # 投票
                    if auto_mode:
                        voter.vote(poll_uid)
                    else:
                        voter.interactive_vote(
                            poll_uid,
                            timeout=config.user_choice_timeout
                        )

                    monitor.mark_answered(poll_uid)
                    logger.info(f"📊 已投票 poll 数: {monitor.answered_count}")
                else:
                    # 无新 poll，静默等待
                    pass

                # 等待下一轮轮询
                for _ in range(int(config.poll_interval * 10)):
                    if _shutdown:
                        break
                    time.sleep(0.1)

            except CookieExpiredError as e:
                logger.error(f"❌ {e}")
                logger.error("程序将在 Cookie 更新后自动重试...")
                logger.info("请更新 config.json 中的 Cookie，然后按 Enter 继续...")

                # 等待用户更新 Cookie
                try:
                    input()
                    # 重新加载配置
                    config = Config()
                    auth.refresh_session(config.cookies)
                    auth.validate_cookie()
                    logger.info("✅ 新 Cookie 验证通过！继续监控...")
                except (ConfigError, AuthError) as e:
                    logger.error(f"❌ {e}")
                    continue
                except EOFError:
                    break

    finally:
        monitor.stop()
        auth.close()

    # 打印最终统计
    print_history(history_logger)
    logger.info("AutoPoll 已退出。再见！👋")
    return 0


def run_gui(config: Config):
    """运行 GUI 模式。"""
    try:
        from autopoll.gui import AutoPollGUI
        app = AutoPollGUI(config)
        app.run()
        return 0
    except ImportError as e:
        logger.error(f"GUI 模块加载失败: {e}")
        logger.error("请确保 tkinter 可用。")
        return 1


def main():
    parser = argparse.ArgumentParser(
        description="AutoPoll — PollEverywhere 自动投票工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py              交互模式（通知 + 等待用户选择）
  python main.py --auto       自动模式（静默随机投票）
  python main.py --gui        GUI 图形界面模式
  python main.py --history    查看投票历史

首次运行会自动生成 config.json 模板文件。
Cookie 获取方式：
  1. 浏览器登录 pollev.com
  2. F12 打开 DevTools → Application → Cookies
  3. 复制 polleverywhere_session_id 的值
  4. 粘贴到 config.json 的 cookies 字段
        """
    )
    parser.add_argument(
        '--history', action='store_true',
        help='查看投票历史和统计'
    )
    parser.add_argument(
        '--auto', action='store_true',
        help='自动模式: 检测到 poll 后立即随机投票，不等待用户'
    )
    parser.add_argument(
        '--gui', action='store_true',
        help='启动 GUI 图形界面模式'
    )
    parser.add_argument(
        '--config', type=str, default=None,
        help='指定配置文件路径（默认: config.json）'
    )

    args = parser.parse_args()

    print_banner()

    # 加载配置
    try:
        config = Config(args.config)
    except ConfigError as e:
        logger.info(str(e))
        return 0

    # 查看历史模式
    if args.history:
        history_logger = VoteHistoryLogger(config.log_dir)
        print_history(history_logger)
        return 0

    # GUI 模式
    if args.gui:
        return run_gui(config)

    # 运行 CLI 模式
    return run_cli(config, auto_mode=args.auto)


if __name__ == '__main__':
    sys.exit(main())
