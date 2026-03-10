"""
AutoPoll — PollEverywhere Auto-Vote Tool

Usage:
    python main.py              # Interactive mode (notify + wait for user choice)
    python main.py --auto       # Auto mode (silent random vote)
    python main.py --gui        # GUI mode
    python main.py --help       # Help

On first run, config.json is auto-generated — fill in your cookie and rerun.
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
from autopoll.i18n import _, get_language


logger = setup_logger("autopoll")

# Graceful shutdown flag
_shutdown = False


def signal_handler(signum, frame):
    global _shutdown
    _shutdown = True
    print()
    logger.info(_("main.shutdown"))


def print_banner():
    lang = get_language()
    subtitle = _("banner.subtitle")
    # Fixed-width banner: pad subtitle to 36 chars
    padded = subtitle.ljust(36)
    banner = f"""
\033[96m╔══════════════════════════════════════════╗
║         🗳️  AutoPoll v2.0.0  🗳️          ║
║   {padded}║
╚══════════════════════════════════════════╝\033[0m
"""
    print(banner)


def print_history(history_logger: VoteHistoryLogger):
    stats = history_logger.get_stats()
    history = history_logger.get_history(limit=10)

    print(f"\n\033[96m{'='*45}")
    print(f"  {_('history.title')}")
    print(f"{'='*45}\033[0m")
    print(_("history.total", total=stats['total']))
    print(f"  \033[92m{_('history.success', n=stats['success'])}\033[0m")
    print(f"  \033[91m{_('history.failed', n=stats['failed'])}\033[0m")

    if history:
        print(f"\n\033[96m  {_('history.recent', n=len(history))}\033[0m")
        for record in history:
            ts = record['timestamp'][:19]
            status_icon = "✅" if record['status'] == 'success' else "❌"
            print(f"  {status_icon} [{ts}] {record['poll_title'][:25]} → {record['selected_option']}")
    print()


def run_cli(config: Config, auto_mode: bool = False):
    global _shutdown

    signal.signal(signal.SIGINT, signal_handler)

    history_logger = VoteHistoryLogger(config.log_dir)

    logger.info(_("main.target_host", host=config.host))
    mode_key = "main.mode.auto" if auto_mode else "main.mode.interactive"
    logger.info(_("main.mode", mode=_(mode_key)))
    logger.info(_("main.validating_cookie"))

    auth = Auth(host=config.host, cookies=config.cookies)

    try:
        auth.validate_cookie()
        logger.info(_("main.cookie_ok"))
    except CookieExpiredError as e:
        logger.error(f"❌ {e}")
        logger.error(_("main.cookie_expired_update"))
        return 1
    except AuthError as e:
        logger.warning(_("main.cookie_warn", error=e))
        logger.info(_("main.continue_anyway"))

    monitor = PollMonitor(auth, poll_interval=config.poll_interval)
    voter = Voter(auth, history_logger)

    monitor.start()

    try:
        while not _shutdown and monitor.is_running:
            try:
                poll_info = monitor.check_new_poll()

                if poll_info:
                    poll_uid = poll_info.get('uid', '')
                    poll_type = poll_info.get('type', 'unknown')
                    logger.info(_("main.new_poll", type=poll_type, uid=poll_uid))

                    if config.answer_delay > 0:
                        logger.info(_("main.answer_delay", delay=config.answer_delay))
                        time.sleep(config.answer_delay)

                    if _shutdown:
                        break

                    if auto_mode:
                        voter.vote(poll_uid)
                    else:
                        voter.interactive_vote(
                            poll_uid,
                            timeout=config.user_choice_timeout
                        )

                    monitor.mark_answered(poll_uid)
                    logger.info(_("main.voted_count", count=monitor.answered_count))

                for _tick in range(int(config.poll_interval * 10)):
                    if _shutdown:
                        break
                    time.sleep(0.1)

            except CookieExpiredError as e:
                logger.error(f"❌ {e}")
                logger.info(_("main.cookie_expired_input"))

                try:
                    input()
                    config = Config()
                    auth.refresh_session(config.cookies)
                    auth.validate_cookie()
                    logger.info(_("main.cookie_refreshed"))
                except (ConfigError, AuthError) as e:
                    logger.error(f"❌ {e}")
                    continue
                except EOFError:
                    break

    finally:
        monitor.stop()
        auth.close()

    print_history(history_logger)
    logger.info(_("main.exit"))
    return 0


def run_gui(config: Config):
    try:
        from autopoll.gui import AutoPollGUI
        app = AutoPollGUI(config)
        app.run()
        return 0
    except ImportError as e:
        logger.error(_("main.gui_error", error=e))
        logger.error(_("main.gui_tkinter"))
        return 1


def main():
    parser = argparse.ArgumentParser(
        description=_("argparse.description"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_("argparse.epilog"),
    )
    parser.add_argument('--history', action='store_true', help=_("argparse.history"))
    parser.add_argument('--auto', action='store_true', help=_("argparse.auto"))
    parser.add_argument('--gui', action='store_true', help=_("argparse.gui"))
    parser.add_argument('--config', type=str, default=None, help=_("argparse.config"))

    args = parser.parse_args()

    # 打包 exe 后双击运行时，默认进入 GUI 模式
    is_frozen = getattr(sys, 'frozen', False)
    if is_frozen and not args.history and not args.auto:
        args.gui = True

    if not is_frozen:
        print_banner()

    try:
        config = Config(args.config)
    except ConfigError as e:
        if is_frozen:
            # exe 模式下弹窗提示
            try:
                import tkinter as tk
                from tkinter import messagebox
                root = tk.Tk()
                root.withdraw()
                messagebox.showinfo("AutoPoll", str(e))
                root.destroy()
            except Exception:
                pass
        else:
            logger.info(str(e))
        return 0

    if args.history:
        history_logger = VoteHistoryLogger(config.log_dir)
        print_history(history_logger)
        return 0

    if args.gui:
        return run_gui(config)

    return run_cli(config, auto_mode=args.auto)


if __name__ == '__main__':
    sys.exit(main())
