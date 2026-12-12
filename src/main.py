"""The bot's entry point: makes sure it runs alone, then starts it."""

import os
import signal
import sys
from typing import Any

from dotenv import load_dotenv
import psutil  # type: ignore[import-untyped]  # upstream package has no typing metadata

from .bot import Bot
from .services.config_manager import ensure_data_dir
from .utils.mysql_runtime import prepare_storage
from .utils.runtime_logging import runtime_logging

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
# Holds the PID of the running bot; the control panel reads it too.
LOCK_FILE = "bot.lock"


def signal_handler(signum: Any, frame: Any) -> None:
    """Handle a termination signal."""
    print(f"[資訊] 收到信號 {signum}，正在關閉")
    sys.exit(0)


def already_running() -> bool:
    """Whether the lock file names a process that is still alive."""
    if not os.path.exists(LOCK_FILE):
        return False
    print("[警告] 檢測到鎖定文件，機器人實例可能已在運行")
    try:
        with open(LOCK_FILE, "r", encoding="utf-8") as f:
            old_pid = f.read().strip()
        print(f"[警告] 舊實例 PID: {old_pid}")
        try:
            return bool(psutil.pid_exists(int(old_pid)))
        except OSError:
            print("[資訊] 舊實例已停止，繼續啟動")
    except Exception as e:
        print(f"[警告] 鎖定文件檢查失敗: {e}")
    return False


def main() -> None:
    """Start the bot and keep the lock file for as long as it runs."""
    if not TOKEN:
        print("[錯誤] 未設置 DISCORD_TOKEN 環境變數")
        sys.exit(1)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    if already_running():
        print("[錯誤] 已有機器人實例運行，取消啟動")
        sys.exit(1)
    with open(LOCK_FILE, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))

    try:
        # Include all initialization in cleanup, even when MySQL is unavailable.
        ensure_data_dir()
        prepare_storage()
        bot = Bot()
        print("[資訊] 啟動機器人")
        # Logging goes to files only while the bot runs; before and after
        # that, these lines are all the operator sees.
        with runtime_logging():
            bot.run(TOKEN, log_handler=None)
    except KeyboardInterrupt:
        print("[資訊] 用戶請求機器人關閉")
    except Exception as e:
        print(f"[錯誤] 機器人啟動失敗: {e}")
        raise
    finally:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
        print("[資訊] 機器人已關閉")


if __name__ == "__main__":
    main()
