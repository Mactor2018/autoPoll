# 🗳️ AutoPoll — PollEverywhere Automation & GUI Tool / 自动投票与图形化工具

[English](#english) | [中文](#chinese)

---

<a name="english"></a>
## 🌍 English

AutoPoll is an advanced monitoring and voting tool for [PollEverywhere](https://pollev.com/). It real-time monitors presenter activity and allows for interactive or automatic voting.

### ✨ Key Features
- **Real-time Monitoring**: Low-latency detection of new polls via Firehose.
- **Interactive Voting**: Pop-up notifications with option buttons and countdown timers.
- **Auto Fallback**: Automatically submits a random vote if no choice is made within the timeout (default 30s).
- **GUI Mode**: Clean Tkinter-based interface with status panels, history tables, and interactive dialogs.
- **Windows Notifications**: System-level Toast notifications for new polls.
- **Locked Poll Handling**: Automatically records failures if a poll is locked by the presenter.

### 🚀 Getting Started
1. **Clone & Install**:
   ```bash
   git clone https://github.com/Mactor2018/autoPoll.git
   cd AutoPoll
   pip install -r requirements.txt
   ```
2. **Configuration**: 
   - Get your `polleverywhere_session_id` from browser cookies at `pollev.com`.
   - Run `main.py` once to generate `config.json`, then fill in your credentials.
3. **Run**:
   - `python main.py --gui` (GUI Mode)
   - `python main.py` (Interactive CLI)
   - `python main.py --auto` (Fully Automatic)

---

<a name="chinese"></a>
## 🇨🇳 中文

AutoPoll 是一个为 [PollEverywhere](https://pollev.com/) 准备的高级自动化监控与投票工具。它能够实时监控主持人的活动，并支持交互式或全自动投票。

### ✨ 功能特性
- **实时监控**：利用 Firehose 接口低延迟检测新发布的 Poll。
- **交互式投票**：检测到新 Poll 时弹出通知，用户可手动选择选项，带倒计时进度条。
- **自动兜底**：超时未选择时自动随机投票（默认 30s）。
- **GUI 模式**：基于 Tkinter 的图形界面，包含状态面板、历史记录表和选项弹窗。
- **系统通知**：支持 Windows 11 系统级 Toast 消息提醒。
- **锁定处理**：若 Poll 被主持人锁定，将自动记录为失败并继续监控。

### 🚀 快速开始
1. **克隆与安装**：
   ```bash
   git clone https://github.com/Mactor2018/autoPoll.git
   cd AutoPoll
   pip install -r requirements.txt
   ```
2. **配置说明**：
   - 从浏览器登录 `pollev.com` 的 Cookie 中获取 `polleverywhere_session_id`。
   - 运行程序生成 `config.json` 后，填入主持人 ID 与 Cookie。
3. **运行方式**：
   - `python main.py --gui` (图形界面模式)
   - `python main.py` (默认交互模式)
   - `python main.py --auto` (纯自动随机模式)

### ⚠️ Disclaimer / 免责声明
This tool is for educational purposes only. Please comply with the terms of service of the target platform and your institution.  
本工具仅供学习研究使用，请在使用前确保你遵循了目标平台及相关课程的服务协议。
