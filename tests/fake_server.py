"""A stand-in for TerpPilot's socket: every state, and every way to answer badly.

By hand:  python3 tests/fake_server.py /tmp/x/terppilot.sock [state]   then type a state or a mode and Enter.
"""
import json, math, os, socket, stat, sys, threading, time

STATES = {
    "ready": {}, "listening": dict(phase="listening", open=True), "muted": dict(phase="listening", open=True, muted=True),
    "working": dict(phase="working"), "needsAnswer": dict(phase="holding", open=True), "trouble": dict(failed=True),
    "setup": dict(ready=False), "opening": dict(phase="opening", open=True), "needsAnswerMuted": dict(phase="holding", open=True, muted=True),
}
MODES = ("ok", "malformed", "notjson", "badphase", "badtype", "oversized", "endless", "flood", "twoline", "slow", "slow_now", "silent", "drop", "chunked", "refuse", "markup", "starting", "closing")
STARTING = b'{"ok": false, "error": "TerpPilot is still starting."}\n'            # what TerpPilot says when asked too early


class FakeTerp:
    def __init__(self, path, state="ready", subscribe=False, subscribe_closes=False, hide_asked=False, guards=True):
        self.path, self.mode, self.got, self.accepted, self.conns = path, "ok", [], 0, set()
        self.subscribe = subscribe      # whether the socket knows the read-only subscribe stream
        self.subscribe_closes = subscribe_closes    # a refused subscribe ends the connection
        self.streams = set()
        self.bad_event = False
        self.hide_asked = hide_asked    # leave question identity out of status and events
        self.guards = guards            # advertise and enforce action preconditions
        self.race_next = None           # change state just before the next command is checked
        self.hold = 0.0                 # seconds a "slow" or "starting" answer is kept back
        self.not_yet = None             # how many "starting" answers come before it is "ok" again. None: no end
        self.accept_times = []
        self.asked = time.time()
        self.put(state)
        self.server = None

    def put(self, state):
        prev = self.state["phase"] if getattr(self, "state", None) else None
        self.state = dict(phase="asleep", open=False, muted=False, failed=False, ready=True, question="", **{}) | STATES[state]
        if self.state["phase"] == "holding" and prev != "holding":
            self.asked += 1.0
        self.state["asked"] = self.asked
        self._publish()

    def _publish(self):
        if self.bad_event:
            line = b'{"event":"state","state":{"phase":"<img src=x>"}}\n'
        else:
            state = dict(self.state)
            if self.hide_asked:
                state.pop("asked", None)
            line = json.dumps(dict(event="state", state=state)).encode() + b"\n"
        for c in list(self.streams):
            try:
                c.sendall(line)
            except OSError:
                self.streams.discard(c)

    def _stream(self, c):
        self.streams.add(c)
        try:
            c.sendall(json.dumps(self._status()).encode() + b"\n")
            c.settimeout(0.1)
            while self.server is not None:
                try:
                    if not c.recv(4096):
                        return
                except socket.timeout:
                    continue
                except OSError:
                    return
        finally:
            self.streams.discard(c)

    def start(self):
        if os.path.lexists(self.path):
            if not stat.S_ISSOCK(os.lstat(self.path).st_mode):
                raise FileExistsError(f"{self.path} is there and is no socket")
            os.unlink(self.path)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(self.path)
        self.server.listen(16)
        threading.Thread(target=self._accept, args=(self.server,), daemon=True).start()
        return self

    def stop(self, crash=False):
        """A crash leaves the socket file behind, as a killed TerpPilot does."""
        s, self.server = self.server, None
        s.shutdown(socket.SHUT_RDWR)
        s.close()
        self.cut()
        if not crash:
            os.unlink(self.path)

    def cut(self):
        for c in list(self.conns):
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _accept(self, server):
        while True:
            try:
                c, _ = server.accept()
            except OSError:
                return
            self.accepted += 1
            self.accept_times.append(time.monotonic())
            if self.mode == "closing":                      # as TerpPilot does when it has no room for another caller
                c.close()
                continue
            self.conns.add(c)
            threading.Thread(target=self._guest, args=(c,), daemon=True).start()

    def _guest(self, c):
        try:
            for line in c.makefile("rb"):
                m = json.loads(line)
                self.got.append((time.monotonic(), m))
                if m["cmd"] == "subscribe":
                    if not self.subscribe:
                        if self.mode == "starting":
                            time.sleep(self.hold)
                            if self.not_yet is not None:
                                self.not_yet -= 1
                                if self.not_yet <= 0:
                                    self.mode, self.not_yet = "ok", None
                            c.sendall(STARTING)
                        else:
                            c.sendall(b'{"ok": false, "error": "That is no command I know."}\n')
                        if self.subscribe_closes:
                            return
                        continue
                    self._stream(c)
                    return
                self._answer(c, m)
        except OSError:
            pass
        finally:
            self.conns.discard(c)
            c.close()

    def _status(self):
        state = dict(self.state)
        if self.hide_asked:
            state.pop("asked", None)
        reply = dict(ok=True, version="fake", pid=1, state=state, parts=dict(window="yes"), took={}, problems=[])
        if self.guards:
            reply["guards"] = True
        return reply

    def _question_id(self, s):
        return s["asked"] if s["phase"] == "holding" else None

    def _guard_error(self, m):
        exp = m.get("expect")
        if exp is None:
            return None
        if not isinstance(exp, dict):
            return "The expectation must be an object."
        s = self.state
        for key, value in exp.items():
            if key == "asked":
                now = self._question_id(s)
                if value is None:
                    if now is not None:
                        return "The question changed."
                elif type(value) not in (int, float) or isinstance(value, bool) or not math.isfinite(value) or value != now:
                    return "The state changed."
            elif key in ("open", "muted"):
                if type(value) is not bool or s[key] is not value:
                    return "The state changed."
            elif key == "phase":
                if not isinstance(value, str) or s["phase"] != value:
                    return "The state changed."
            else:
                return "Unknown expectation."
        return None

    def _apply_race(self):
        if self.race_next is None:
            return
        what, self.race_next = self.race_next, None
        if what == "new_question":
            self.asked += 1.0
            self.state["asked"] = self.asked
            self._publish()
        else:
            self.put(what)

    def _answer(self, c, m):
        cmd = m["cmd"]
        s, mode = self.state, self.mode
        if cmd != "status":
            if mode == "malformed":
                return c.sendall(b'{"ok": true, "state": {"phase": \n')
            if mode == "refuse":
                return c.sendall(b'{"ok": false, "error": "<b>There is no window.</b>"}\n')
            self._apply_race()
            s = self.state
            if self.guards and cmd in ("talk", "mute", "stop"):
                if cmd == "stop" and "want" in m:
                    return c.sendall(b'{"ok": false, "error": "want is only for talk and mute."}\n')
                if "expect" in m and (not isinstance(m["expect"], dict) or not m["expect"]):
                    return c.sendall(b'{"ok": false, "error": "expect must be an object with a field to check."}\n')
                if cmd in ("talk", "mute") and "want" in m and type(m["want"]) is not bool:
                    return c.sendall(b'{"ok": false, "error": "want is not a yes or no."}\n')
                problem = self._guard_error(m)
                if problem:
                    return c.sendall(json.dumps(dict(ok=False, error=problem)).encode() + b"\n")
            if cmd == "talk":
                want = m.get("want") if self.guards else None
                if want is None:
                    self.put("ready" if s["open"] else "listening")
                elif s["open"] != want:
                    self.put(("muted" if s["muted"] else "listening") if want else "ready")
            elif cmd == "stop":
                self.put("ready")
            elif cmd == "mute" and s["open"]:
                want = m.get("want") if self.guards else None
                s["muted"] = (not s["muted"]) if want is None else want
                self._publish()
            return c.sendall(b'{"ok": true}\n')
        good = json.dumps(self._status()).encode() + b"\n"
        if mode == "malformed":
            c.sendall(b'{"ok": true, "state": {"phase": \n')
        elif mode == "notjson":
            c.sendall(b"\xff\xfe\x00 hello\n")
        elif mode == "badphase":
            c.sendall(good.replace(b'"asleep"', b'"<img src=x>"'))
        elif mode == "badtype":
            c.sendall(good.replace(b'"muted": false', b'"muted": "false"'))
        elif mode == "oversized":
            c.sendall(b'{"ok": true, "pad": "' + b"x" * 300_000 + b'"}\n')
        elif mode == "endless":
            while True:
                c.sendall(b"x" * 65536)
        elif mode == "flood":
            c.sendall(good * 200)
        elif mode == "twoline":
            c.sendall(good + b'{"ok": true}\n')
        elif mode == "slow":
            time.sleep(self.hold or 2.5)
            c.sendall(good)
        elif mode == "slow_now":
            time.sleep(self.hold or 2.5)
            c.sendall(json.dumps(self._status()).encode() + b"\n")
        elif mode == "starting":
            time.sleep(self.hold)
            if self.not_yet is not None:
                self.not_yet -= 1
                if self.not_yet <= 0:
                    self.mode, self.not_yet = "ok", None
            c.sendall(STARTING)
        elif mode == "silent":
            pass
        elif mode == "drop":
            c.sendall(good[:40])
            c.shutdown(socket.SHUT_RDWR)
        elif mode == "chunked":
            for i in range(0, len(good), 7):
                c.sendall(good[i:i + 7])
                time.sleep(.002)
        elif mode == "markup":
            c.sendall(json.dumps(self._status() | dict(version="<h1>v</h1>", state=s | dict(question="<b>send it?</b>", shortcut_note="<img src=x>"))).encode() + b"\n")
        else:
            c.sendall(good)


if __name__ == "__main__":
    f = FakeTerp(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "ready").start()
    print("states:", *STATES, "\nmodes:", *MODES)
    for word in map(str.strip, sys.stdin):
        if word in STATES:
            f.put(word)
        elif word in MODES:
            f.mode = word
        else:
            print("not known")
    f.stop()
