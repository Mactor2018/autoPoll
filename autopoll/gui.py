"""
AutoPoll GUI 模块。

基于 tkinter 的图形界面，提供：
- 监控状态面板
- 投票历史表格
- 新 poll 弹窗（选项按钮 + 倒计时进度条）
- 后台监控线程
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
import random
import time
import queue
from typing import Optional

from .config import Config, ConfigError
from .auth import Auth, AuthError, CookieExpiredError
from .monitor import PollMonitor
from .voter import Voter, VoteError
from .logger import setup_logger, VoteHistoryLogger
from .notifier import notify_new_poll
from .endpoints import ENDPOINTS
from .i18n import _

logger = setup_logger("autopoll.gui")


class PollDialog(tk.Toplevel):
    """
    新 Poll 弹窗。

    显示 poll 标题和选项按钮，带倒计时进度条。
    用户选择选项或超时自动随机提交。
    """

    def __init__(self, parent, poll_title: str, options: list[dict],
                 timeout: float = 30):
        super().__init__(parent)
        self.title(_("dialog.title"))
        self.configure(bg="#1e1e2e")
        self.resizable(False, False)

        self.poll_title = poll_title
        self.options = options
        self.timeout = timeout
        self.selected_index: Optional[int] = None
        self._cancelled = False

        # 窗口置顶
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._on_timeout)

        self._build_ui()
        self._start_countdown()

        # 居中显示
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (w // 2)
        y = (self.winfo_screenheight() // 2) - (h // 2)
        self.geometry(f"+{x}+{y}")

        # 强制弹出提醒
        self.lift()
        self.focus_force()
        self.bell()

        # 如果父窗口被最小化，恢复它
        if parent.state() == 'iconic':
            parent.deiconify()
        parent.lift()

    def _build_ui(self):
        """构建弹窗 UI。"""
        # 标题区域
        title_frame = tk.Frame(self, bg="#313244", padx=20, pady=15)
        title_frame.pack(fill="x")

        tk.Label(
            title_frame, text=_("dialog.sub_header"),
            font=("Segoe UI", 11, "bold"), fg="#89b4fa", bg="#313244"
        ).pack(anchor="w")

        tk.Label(
            title_frame, text=self.poll_title,
            font=("Segoe UI", 14, "bold"), fg="#cdd6f4", bg="#313244",
            wraplength=400
        ).pack(anchor="w", pady=(5, 0))

        # 选项区域
        options_frame = tk.Frame(self, bg="#1e1e2e", padx=20, pady=10)
        options_frame.pack(fill="x")

        tk.Label(
            options_frame, text=_("dialog.prompt"),
            font=("Segoe UI", 10), fg="#a6adc8", bg="#1e1e2e"
        ).pack(anchor="w", pady=(0, 8))

        colors = ["#89b4fa", "#a6e3a1", "#f9e2af", "#fab387",
                  "#cba6f7", "#f38ba8", "#94e2d5", "#f5c2e7"]

        for i, option in enumerate(self.options):
            value = option.get('value', option.get('keyword', f'选项 {i+1}'))
            color = colors[i % len(colors)]

            btn = tk.Button(
                options_frame,
                text=f"  {i+1}. {value}  ",
                font=("Segoe UI", 11),
                fg="#1e1e2e",
                bg=color,
                activebackground=color,
                activeforeground="#1e1e2e",
                relief="flat",
                cursor="hand2",
                command=lambda idx=i: self._on_select(idx),
                padx=15, pady=8,
            )
            btn.pack(fill="x", pady=3)

        # 倒计时区域
        countdown_frame = tk.Frame(self, bg="#1e1e2e", padx=20, pady=15)
        countdown_frame.pack(fill="x")

        self.countdown_label = tk.Label(
            countdown_frame,
            text=_("dialog.countdown", sec=int(self.timeout)),
            font=("Segoe UI", 9), fg="#6c7086", bg="#1e1e2e"
        )
        self.countdown_label.pack(anchor="w")

        style = ttk.Style()
        style.theme_use('default')
        style.configure(
            "countdown.Horizontal.TProgressbar",
            troughcolor="#313244",
            background="#89b4fa",
            thickness=6,
        )

        self.progress = ttk.Progressbar(
            countdown_frame,
            style="countdown.Horizontal.TProgressbar",
            orient="horizontal",
            length=360,
            mode="determinate",
            maximum=self.timeout,
            value=self.timeout,
        )
        self.progress.pack(fill="x", pady=(5, 0))

    def _start_countdown(self):
        """启动倒计时。"""
        self._remaining = self.timeout
        self._tick()

    def _tick(self):
        """每秒更新倒计时。"""
        if self._cancelled or self.selected_index is not None:
            return

        self._remaining -= 1
        self.progress["value"] = max(0, self._remaining)
        self.countdown_label.config(
            text=_("dialog.countdown", sec=max(0, int(self._remaining)))
        )

        if self._remaining <= 0:
            self._on_timeout()
        else:
            self.after(1000, self._tick)

    def _on_select(self, index: int):
        """用户选择了一个选项。"""
        self.selected_index = index
        self.destroy()

    def _on_timeout(self):
        """超时，关闭对话框交由外部处理 fallback。"""
        self._cancelled = True
        self.destroy()


class AutoPollGUI:
    """
    AutoPoll 图形界面主类。

    提供监控状态、投票历史和新 poll 弹窗功能。
    """

    def __init__(self, config: Config):
        self.config = config
        self.root = tk.Tk()
        self.root.title(_("gui.title"))
        self.root.configure(bg="#1e1e2e")
        self.root.minsize(600, 500)

        self.auth: Optional[Auth] = None
        self.monitor: Optional[PollMonitor] = None
        self.voter: Optional[Voter] = None
        self.history_logger = VoteHistoryLogger(config.log_dir)
        self._monitoring = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._event_queue: queue.Queue = queue.Queue()

        self._build_ui()
        self._load_history()
        self._process_events()

    def _build_ui(self):
        """构建主界面。"""
        # ===== 标题栏 =====
        header = tk.Frame(self.root, bg="#313244", padx=20, pady=12)
        header.pack(fill="x")

        tk.Label(
            header, text=_("gui.header"),
            font=("Segoe UI", 16, "bold"), fg="#89b4fa", bg="#313244"
        ).pack(side="left")

        tk.Label(
            header, text="v2.1.1",
            font=("Segoe UI", 10), fg="#6c7086", bg="#313244"
        ).pack(side="left", padx=(8, 0), pady=(5, 0))

        # ===== 状态面板 =====
        status_frame = tk.LabelFrame(
            self.root, text=_("gui.status_label"), font=("Segoe UI", 10, "bold"),
            fg="#cdd6f4", bg="#1e1e2e", padx=15, pady=10,
            relief="groove", bd=1
        )
        status_frame.pack(fill="x", padx=15, pady=(15, 5))

        info_grid = tk.Frame(status_frame, bg="#1e1e2e")
        info_grid.pack(fill="x")

        # 主持人
        tk.Label(
            info_grid, text=_("gui.host"), font=("Segoe UI", 10),
            fg="#a6adc8", bg="#1e1e2e"
        ).grid(row=0, column=0, sticky="w", padx=(0, 8))

        tk.Label(
            info_grid, text=self.config.host,
            font=("Segoe UI", 10, "bold"), fg="#a6e3a1", bg="#1e1e2e"
        ).grid(row=0, column=1, sticky="w")

        tk.Label(
            info_grid, text=_("gui.status"), font=("Segoe UI", 10),
            fg="#a6adc8", bg="#1e1e2e"
        ).grid(row=0, column=2, sticky="w", padx=(30, 8))

        self.status_label = tk.Label(
            info_grid, text=_("gui.status.idle"),
            font=("Segoe UI", 10, "bold"), fg="#f9e2af", bg="#1e1e2e"
        )
        self.status_label.grid(row=0, column=3, sticky="w")

        tk.Label(
            info_grid, text=_("gui.votes_count"), font=("Segoe UI", 10),
            fg="#a6adc8", bg="#1e1e2e"
        ).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(5, 0))

        self.vote_count_label = tk.Label(
            info_grid, text="0",
            font=("Segoe UI", 10, "bold"), fg="#89b4fa", bg="#1e1e2e"
        )
        self.vote_count_label.grid(row=1, column=1, sticky="w", pady=(5, 0))

        tk.Label(
            info_grid, text=_("gui.timeout_label"), font=("Segoe UI", 10),
            fg="#a6adc8", bg="#1e1e2e"
        ).grid(row=1, column=2, sticky="w", padx=(30, 8), pady=(5, 0))

        tk.Label(
            info_grid, text=f"{int(self.config.user_choice_timeout)}s",
            font=("Segoe UI", 10), fg="#cdd6f4", bg="#1e1e2e"
        ).grid(row=1, column=3, sticky="w", pady=(5, 0))

        # ===== 控制按钮 =====
        btn_frame = tk.Frame(self.root, bg="#1e1e2e", pady=5)
        btn_frame.pack(fill="x", padx=15)

        self.start_btn = tk.Button(
            btn_frame, text=_("gui.btn_start"), font=("Segoe UI", 11, "bold"),
            fg="#1e1e2e", bg="#a6e3a1", activebackground="#94d89a",
            relief="flat", cursor="hand2", padx=20, pady=6,
            command=self._toggle_monitoring
        )
        self.start_btn.pack(side="left")

        self.log_text_btn = tk.Button(
            btn_frame, text=_("gui.btn_log"), font=("Segoe UI", 10),
            fg="#cdd6f4", bg="#45475a", activebackground="#585b70",
            relief="flat", cursor="hand2", padx=12, pady=6,
            command=self._toggle_log
        )
        self.log_text_btn.pack(side="left", padx=(10, 0))

        # ===== 投票历史表格 =====
        history_frame = tk.LabelFrame(
            self.root, text=_("gui.history_frame"), font=("Segoe UI", 10, "bold"),
            fg="#cdd6f4", bg="#1e1e2e", padx=10, pady=10,
            relief="groove", bd=1
        )
        history_frame.pack(fill="both", expand=True, padx=15, pady=(5, 15))

        # 表格样式
        style = ttk.Style()
        style.theme_use("default")
        style.configure(
            "history.Treeview",
            background="#313244", foreground="#cdd6f4",
            fieldbackground="#313244", font=("Segoe UI", 9),
            rowheight=28,
        )
        style.configure(
            "history.Treeview.Heading",
            background="#45475a", foreground="#cdd6f4",
            font=("Segoe UI", 9, "bold"), relief="flat",
        )
        style.map("history.Treeview", background=[("selected", "#585b70")])

        columns = ("time", "title", "option", "status")
        self.history_tree = ttk.Treeview(
            history_frame, columns=columns, show="headings",
            style="history.Treeview", height=10
        )
        self.history_tree.heading("time", text=_("gui.col_time"))
        self.history_tree.heading("title", text=_("gui.col_title"))
        self.history_tree.heading("option", text=_("gui.col_option"))
        self.history_tree.heading("status", text=_("gui.col_status"))

        self.history_tree.column("time", width=130, minwidth=100)
        self.history_tree.column("title", width=200, minwidth=100)
        self.history_tree.column("option", width=150, minwidth=80)
        self.history_tree.column("status", width=60, minwidth=50)

        scrollbar = ttk.Scrollbar(
            history_frame, orient="vertical",
            command=self.history_tree.yview
        )
        self.history_tree.configure(yscrollcommand=scrollbar.set)

        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ===== 日志面板（默认隐藏） =====
        self.log_frame = tk.LabelFrame(
            self.root, text=_("gui.log_frame"), font=("Segoe UI", 10, "bold"),
            fg="#cdd6f4", bg="#1e1e2e", padx=10, pady=10,
            relief="groove", bd=1
        )
        self.log_visible = False

        self.log_text = tk.Text(
            self.log_frame, bg="#11111b", fg="#a6adc8",
            font=("Consolas", 9), height=8, relief="flat",
            state="disabled", wrap="word"
        )
        self.log_text.pack(fill="both", expand=True)

    def _toggle_log(self):
        """切换日志面板显示/隐藏。"""
        if self.log_visible:
            self.log_frame.pack_forget()
            self.log_visible = False
        else:
            self.log_frame.pack(fill="x", padx=15, pady=(0, 15))
            self.log_visible = True

    def _append_log(self, message: str):
        """向日志面板追加一行。"""
        self.log_text.config(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _load_history(self):
        """从日志文件加载历史记录到表格。"""
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)

        records = self.history_logger.get_history(limit=50)
        for record in records:
            ts = record.get("timestamp", "")[:19]
            title = record.get("poll_title", "")
            option = record.get("selected_option", "")
            status = "✅" if record.get("status") == "success" else "❌"
            self.history_tree.insert("", "end", values=(ts, title, option, status))

    def _add_history_row(self, timestamp: str, title: str,
                         option: str, success: bool):
        """添加一行到历史表格顶部。"""
        status = "✅" if success else "❌"
        self.history_tree.insert("", 0, values=(timestamp, title, option, status))

    def _toggle_monitoring(self):
        """开始/停止监控。"""
        if self._monitoring:
            self._stop_monitoring()
        else:
            self._start_monitoring()

    def _start_monitoring(self):
        """启动后台监控线程。"""
        self._append_log("正在初始化认证...")
        self.status_label.config(text=_("gui.status.connecting"), fg="#f9e2af")

        try:
            self.auth = Auth(host=self.config.host, cookies=self.config.cookies)
            self.auth.validate_cookie()
        except CookieExpiredError as e:
            messagebox.showerror(_("gui.error.cookie_title"), str(e))
            self.status_label.config(text=_("gui.status.cookie_invalid"), fg="#f38ba8")
            return
        except AuthError as e:
            self._append_log(_("gui.log.cookie_warn", error=e))

        self.history_logger = VoteHistoryLogger(self.config.log_dir)
        self.monitor = PollMonitor(self.auth, poll_interval=self.config.poll_interval)
        self.voter = Voter(self.auth, self.history_logger, config=self.config)

        self.monitor.start()
        self._monitoring = True

        self.status_label.config(text=_("gui.status.monitoring"), fg="#a6e3a1")
        self.start_btn.config(text=_("gui.btn_stop"), bg="#f38ba8")
        self._append_log(_("gui.log.started", host=self.config.host))

        self._monitor_thread = threading.Thread(
            target=self._monitor_loop, daemon=True
        )
        self._monitor_thread.start()

    def _stop_monitoring(self):
        """停止监控。"""
        self._monitoring = False
        if self.monitor:
            self.monitor.stop()
        if self.auth:
            self.auth.close()

        self.status_label.config(text=_("gui.status.stopped"), fg="#f9e2af")
        self.start_btn.config(text=_("gui.btn_start"), bg="#a6e3a1")
        self._append_log(_("gui.log.stopped"))

    def _monitor_loop(self):
        """后台监控线程主循环。"""
        while self._monitoring and self.monitor and self.monitor.is_running:
            try:
                poll_info = self.monitor.check_new_poll()

                if poll_info:
                    poll_uid = poll_info.get('uid', '')
                    poll_type = poll_info.get('type', 'unknown')

                    self._event_queue.put(("log", _("gui.log.new_poll", type=poll_type)))

                    if self.config.answer_delay > 0:
                        time.sleep(self.config.answer_delay)

                    if not self._monitoring:
                        break

                    # 通过事件队列通知主线程显示弹窗
                    self._event_queue.put(("new_poll", {
                        "uid": poll_uid,
                        "type": poll_type,
                    }))

                # 等待下一轮
                for _tick in range(int(self.config.poll_interval * 10)):
                    if not self._monitoring:
                        break
                    time.sleep(0.1)

            except CookieExpiredError:
                self._event_queue.put(("error", _("gui.error.cookie_expired")))
                self._event_queue.put(("stop", None))
                break
            except Exception as e:
                self._event_queue.put(("log", _("gui.log.network_error", error=e)))

    def _process_events(self):
        """处理后台线程发来的事件（在主线程执行）。"""
        try:
            while True:
                event_type, data = self._event_queue.get_nowait()

                if event_type == "log":
                    self._append_log(data)

                elif event_type == "new_poll":
                    self._handle_new_poll(data)

                elif event_type == "error":
                    messagebox.showerror("错误", data)
                    self._append_log(f"❌ {data}")

                elif event_type == "stop":
                    self._stop_monitoring()

        except queue.Empty:
            pass

        self.root.after(200, self._process_events)

    def _handle_new_poll(self, poll_info: dict):
        """处理新 poll：获取选项并弹出选择对话框。"""
        poll_uid = poll_info["uid"]

        try:
            poll_data = self.voter.get_poll_options(poll_uid)
            options = poll_data.get('options', [])
            poll_title = poll_data.get('title', '未知标题')
            state = poll_data.get('state', 'opened')

            if state != 'opened':
                # GUI specific tracking to avoid spamming the log repeatedly for the same locked poll
                if getattr(self, '_last_locked_poll', None) != poll_uid:
                    self._append_log(_("vote.poll_title", title=f"🔒 {poll_title} (Waiting for unlock...)"))
                    self._last_locked_poll = poll_uid
                return
            
            self._last_locked_poll = None

            if not options:
                self._append_log(_("gui.log.no_options", uid=poll_uid))
                return

            option_values = [
                o.get('value', o.get('keyword', '?')) for o in options
            ]

            # 发送系统通知
            notify_new_poll(poll_title, option_values)

            # 弹出选择对话框
            dialog = PollDialog(
                self.root, poll_title, options,
                timeout=self.config.user_choice_timeout
            )
            
            # 在后台启动 LLM 请求（如果有）
            llm_future = None
            if self.config and getattr(self.config, 'llm_enabled', False) and hasattr(self.voter, '_get_llm_recommendation'):
                from concurrent.futures import ThreadPoolExecutor
                executor = ThreadPoolExecutor(max_workers=1)
                llm_future = executor.submit(self.voter._get_llm_recommendation, poll_title, option_values)

            # 等待对话框关闭
            self.root.wait_window(dialog)

            # 获取用户选择
            selected_idx = dialog.selected_index
            if selected_idx is not None:
                selected = options[selected_idx]
            else:
                selected = None
                if llm_future:
                    try:
                        llm_idx = llm_future.result(timeout=1)
                        if llm_idx is not None:
                            selected = options[llm_idx]
                            self._append_log(f"⏰ 超时! 使用 LLM 推荐: {selected.get('value', selected.get('keyword', '?'))}")
                    except Exception:
                        pass
                
                if selected is None:
                    selected = random.choice(options)
                    self._append_log(f"⏰ 超时! 随机选择: {selected.get('value', selected.get('keyword', '?'))}")

            option_id = selected.get('id')
            option_value = selected.get(
                'value', selected.get('keyword', '未知选项')
            )

            # 提交投票
            self._append_log(_("gui.log.submitting", choice=option_value))

            result = self.voter._submit_vote(
                poll_uid, option_id, option_value, poll_title
            )

            # 更新 UI: 只有真正的 success 才算成功
            success = result is not None and result.get("status") == "success"
            
            # 如果仅仅是锁定，不记入已回答，让监控有机会重新抓取
            if result and result.get("status") == "locked":
                success = False
            else:
                self.monitor.mark_answered(poll_uid)
            
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            self._add_history_row(ts, poll_title, str(option_value), success)

            count = self.monitor.answered_count
            self.vote_count_label.config(text=str(count))

            if success:
                self._append_log(_("gui.log.vote_ok", title=poll_title, choice=option_value))
            else:
                self._append_log(_("gui.log.vote_fail", title=poll_title, choice=option_value))

        except CookieExpiredError:
            self._event_queue.put(("error", _("gui.error.cookie_expired_short")))
            self._stop_monitoring()
        except Exception as e:
            self._append_log(_("gui.log.vote_error", error=e))

    def run(self):
        """启动 GUI 主循环。"""
        # 居中窗口
        self.root.update_idletasks()
        w, h = 650, 580
        x = (self.root.winfo_screenwidth() // 2) - (w // 2)
        y = (self.root.winfo_screenheight() // 2) - (h // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        self.root.mainloop()
