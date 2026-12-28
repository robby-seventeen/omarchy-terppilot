"""The real widget, offscreen, against the real TerpPilot: Start button, quit, crash, start again.

Run on an Omarchy machine:  python3 tests/real_test.py
Leaves a TerpPilot that already runs alone. Never sends talk.
"""
import json, os, signal, subprocess, sys, time
from pathlib import Path
from live_test import Widget

LAUNCHER = os.path.expanduser("~/.local/bin/terppilot")
SOCK = os.environ["XDG_RUNTIME_DIR"] + "/terppilot/terppilot.sock"


def terp(*words):
    return subprocess.run([LAUNCHER, *words], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=15)


def crash():
    """Only ever a process of TerpPilot's: 0 and -1 stand for whole groups of processes."""
    pid = json.loads(terp("status", "--json").stdout).get("pid")
    if type(pid) is not int or pid <= 1 or b"terp" not in Path(f"/proc/{pid}/cmdline").read_bytes().lower():
        sys.exit(f"no usable pid from TerpPilot: {pid!r}")
    os.kill(pid, signal.SIGKILL)


if terp("status").returncode != 2:
    sys.exit("TerpPilot runs already. Quit it first.")
w = Widget(up=False, sock=SOCK, launcher=LAUNCHER)
try:
    w.until(key="notRunning", reason="notRunning")
    w.tell(start=True)
    w.until(key="ready", seconds=15)
    print("Start button: ready")
    terp("quit")
    w.until(key="notRunning", seconds=5)
    print("quit: not running")
    w.tell(start=True)
    w.until(key="ready", seconds=15)
    crash()
    w.until(key="notRunning", seconds=2)
    print("crash: not running, socket file left behind:", os.path.exists(SOCK))
    time.sleep(2)
    w.tell(start=True)
    w.until(key="ready", seconds=15)
    print("started again: ready")
finally:
    terp("quit")
    wrong, warnings = w.end()
    print("QML errors:", wrong or "none", "| socket warnings:", warnings)
sys.exit(bool(wrong))
