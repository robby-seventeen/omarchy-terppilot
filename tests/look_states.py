"""Runs `omarchy agent look plugin` once for each state, with the fake server behind the widget. Run on an Omarchy machine:

    python3 tests/look_states.py <plugin folder> <folder for pictures>
"""
import json, subprocess, sys, tempfile
from pathlib import Path
from fake_server import FakeTerp

plugin, out = sys.argv[1], Path(sys.argv[2])
bad = 0
for state in ("ready", "listening", "muted", "working", "needsAnswer", "trouble", "setup", "notRunning", "notInstalled"):
    with tempfile.TemporaryDirectory(prefix="terp-look-") as d:
        up = not state.startswith("not")
        f = FakeTerp(d + "/terppilot.sock", state if up else "ready")
        if up:
            f.start()
        launcher = d + "/terppilot"
        if state != "notInstalled":
            Path(launcher).write_text("#!/bin/sh\n")
        r = subprocess.run(["omarchy", "agent", "look", "plugin", plugin, "--set", f"socketPath={f.path}", "--set", "launcherPaths=" + json.dumps([launcher]),
                            "--out", str(out / f"look-{state}.png")], capture_output=True, text=True)
        polls = len(f.got)
        ok = r.returncode == 0 and (polls > 0) == up
        bad += not ok
        print("ok  " if ok else "FAIL", state, f"status requests: {polls}", "" if ok else r.stdout + r.stderr)
sys.exit(bool(bad))
