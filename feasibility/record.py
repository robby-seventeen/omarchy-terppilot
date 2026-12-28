"""Record each distinct TerpPilot state seen on the live socket. Sends only status.

Ends once listening, muted, working and holding were all seen and it is idle again, or after 15 minutes.
Usage: python3 record.py   (prints one JSON object per change)
"""
import json, os, socket, time
at = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "terppilot/terppilot.sock")
s = socket.socket(socket.AF_UNIX); s.settimeout(15); s.connect(at); r = s.makefile("rb")
seen, last, calm, end = set(), None, time.monotonic(), time.monotonic() + 900
while time.monotonic() < end:
    s.sendall(b'{"cmd":"status"}\n')
    line = r.readline()
    if not line:
        break
    m = json.loads(line); st = m["state"]
    blank, st["question"] = st.get("question") == "", ""
    key = tuple(st[k] for k in ("phase", "mood", "open", "muted", "failed", "speaking", "dictating", "ready", "locked"))
    if key != last:
        last, calm = key, time.monotonic()
        seen.add("muted" if st["muted"] else st["phase"])
        print(json.dumps(dict(at=time.strftime("%H:%M:%S"), question_blank=blank, reply=m), ensure_ascii=False), flush=True)
    if {"listening", "muted", "working", "holding"} <= seen and st["phase"] == "asleep" and not st["failed"] and time.monotonic() - calm > 10:
        break
    time.sleep(.15)
