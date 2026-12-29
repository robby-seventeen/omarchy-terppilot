"""The real widget against the fake server, in an offscreen Quickshell. Run on an Omarchy machine:

    python3 tests/live_test.py [name ...]

Each test has a Quickshell and a server of its own, so they run side by side. The running bar is not touched.
"""
import json, os, shutil, socket, stat, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fake_server import FakeTerp  # noqa: E402

SHOTS = HERE.parent / "shots"
SHELL = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy")) / "shell"
ALLOWED = {"status", "subscribe", "talk", "stop", "mute", "type", "show"}
# Exactly what Quickshell and Omarchy say when drawn offscreen, away from Hyprland.
EXPECTED_WARNINGS = (
    "quickshell.io.socket: Socket error", "--- WARNING ---", 'WAYLAND_DISPLAY is present but QT_QPA_PLATFORM is "offscreen"',
    "If you are actually running wayland, set QT_QPA_PLATFORM", "Compositor does not support hyprland-toplevel-mapping-v1",
    "This plugin does not support setting window masks", "does not support the hyprland_focus_grab_v1 protocol", "Learn why $XDG_CURRENT_DESKTOP sucks",
)


class Widget:
    WAIT = 20                                               # seconds for the shell to come up

    def __init__(self, state="ready", up=True, installed=True, sock="", launcher="", subscribe=False, subscribe_closes=False, big=False, hide_asked=False, guards=True):
        self.dir = Path(tempfile.mkdtemp(prefix="terp-live-"))
        self.proc = self.terp = None
        try:
            self._begin(state, up, installed, sock, launcher, subscribe, subscribe_closes, big, hide_asked, guards)
        except BaseException:                               # the shell never came: leave no process and no folder behind
            if self.proc:
                self.proc.kill()
                self.proc.wait()
            if self.terp and self.terp.server:
                self.terp.stop()
            shutil.rmtree(self.dir, ignore_errors=True)
            raise

    def _begin(self, state, up, installed, sock, launcher, subscribe, subscribe_closes, big, hide_asked, guards):
        (self.dir / "config").mkdir()
        for item in SHELL.iterdir():
            if item.name != "shell.qml":
                (self.dir / "config" / item.name).symlink_to(item)
        shutil.copy(HERE / "harness" / "shell.qml", self.dir / "config")
        self.launcher = self.dir / "terppilot"
        if installed:
            self.launcher.write_text(f'#!/bin/sh\nprintf "%s\\n" "$#" "$@" "MALLOC_CONF=${{MALLOC_CONF-unset}}" >{self.dir}/started\n')
            self.launcher.chmod(0o755)
        if big:
            with open(self.launcher, "ab") as f:
                f.truncate(512 * 1024 * 1024)
            self.launcher.chmod(0o755)
            self.sockfile = self.dir / "not-a-socket"
            with open(self.sockfile, "wb") as f:
                f.truncate(512 * 1024 * 1024)
        self.terp = FakeTerp(str(self.dir / "terp.sock"), state, subscribe=subscribe, subscribe_closes=subscribe_closes, hide_asked=hide_asked, guards=guards)
        if up:
            self.terp.start()
        self.seen, self.lines, self.shots = [], threading.Condition(), set()
        ctl = socket.socket(socket.AF_UNIX)
        ctl.bind(str(self.dir / "ctl"))
        ctl.listen(1)
        ctl.settimeout(self.WAIT)
        env = os.environ | dict(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QPA_PLATFORMTHEME="", QT_STYLE_OVERRIDE="", MALLOC_CONF="narenas:1",
                                TERP_TEST_CTL=str(self.dir / "ctl"), TERP_TEST_PLUGIN=str(HERE.parent), TERP_TEST_SOCK=sock or (str(self.sockfile) if big else self.terp.path),
                                TERP_TEST_LAUNCHERS=json.dumps([str(self.dir / "nowhere"), launcher or str(self.launcher)]))
        self.log = self.dir / "log"
        self.proc = subprocess.Popen(["quickshell", "-p", str(self.dir / "config"), "--no-color"], env=env, stdin=subprocess.DEVNULL,
                                     stdout=self.log.open("w"), stderr=subprocess.STDOUT)
        try:
            self.ctl, _ = ctl.accept()
        finally:
            ctl.close()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.ctl.makefile():
            with self.lines:
                got = json.loads(line)
                if "shot" in got:
                    self.shots.add(got["shot"])
                else:
                    self.seen.append((time.monotonic(), got))
                self.lines.notify_all()

    def tell(self, **order):
        self.ctl.sendall(json.dumps(order).encode() + b"\n")

    def tell_all(self, *orders):
        """One after the other, with nothing from TerpPilot dealt with in between."""
        self.ctl.sendall(b"".join(json.dumps(o).encode() + b"\n" for o in orders))

    def arrives(self, seconds=8):
        """Waits until TerpPilot gets the next request."""
        n, end = len(self.terp.got), time.monotonic() + seconds
        while len(self.terp.got) == n:
            assert time.monotonic() < end, "no request came"
            time.sleep(.01)

    @property
    def now(self):
        return self.seen[-1][1] if self.seen else {}

    def until(self, seconds=6, **want):
        end = time.monotonic() + seconds
        with self.lines:
            while not all(self.now.get(k) == v for k, v in want.items()):
                left = end - time.monotonic()
                assert left > 0, f"wanted {want}, have {self.now}"
                self.lines.wait(left)

    def shoot(self, name):
        path = str(SHOTS / f"{name}.png")
        time.sleep(.4)                                      # the icon's fade
        self.tell(shot=path)
        with self.lines:
            assert self.lines.wait_for(lambda: path in self.shots, 5), "no picture"

    def sent(self, since=0.0):
        return [m["cmd"] for t, m in list(self.terp.got) if t >= since]

    def commands(self):
        return [c for c in self.sent() if c not in ("status", "subscribe")]

    def end(self):
        try:
            self.tell(quit=True)
            self.proc.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()
        log = self.log.read_text(errors="replace")
        wrong = [l for l in log.splitlines() if ("WARN" in l or "ERROR" in l) and not any(e in l for e in EXPECTED_WARNINGS)]
        shutil.rmtree(self.dir, ignore_errors=True)
        assert set(self.sent()) <= ALLOWED, self.sent()
        return wrong, log.count("Socket error")


def states(w):
    for state, key in dict(ready="ready", listening="listening", muted="muted", working="working", needsAnswer="needsAnswer", trouble="trouble", setup="trouble", opening="listening").items():
        w.terp.put(state)
        w.tell(popup=False)
        w.tell(popup=True)
        w.until(key=key)
    assert w.terp.accepted == 1, "one connection for all of it"


def restart(w):
    w.until(key="ready")
    w.terp.stop()
    w.until(key="notRunning", seconds=1)
    time.sleep(1.5)
    w.terp.start()
    w.until(key="ready", seconds=9)
    w.terp.stop(crash=True)
    w.until(key="notRunning", seconds=1)
    time.sleep(1.5)
    w.terp.start()
    w.until(key="ready", seconds=9)


def bad_answers(w):
    w.until(key="ready")
    for mode in ("malformed", "notjson", "badphase", "badtype", "oversized", "endless", "flood", "twoline"):
        w.terp.mode = mode
        w.tell(popup=False)
        w.tell(popup=True)
        w.until(key="trouble", reason="noAnswer", seconds=8)
        w.terp.mode = "ok"
        w.terp.cut()
        w.tell(popup=False)
        w.tell(popup=True)
        w.until(key="ready", seconds=8)


def slow_and_chunked(w):
    w.until(key="ready")
    w.terp.mode = "slow"
    w.terp.put("listening")
    w.tell(popup=True)
    w.until(key="listening", seconds=9)
    w.terp.mode = "chunked"
    w.terp.put("working")
    w.until(key="working", seconds=9)
    w.terp.mode = "markup"
    w.terp.put("needsAnswer")
    w.until(key="needsAnswer", seconds=4)
    assert w.terp.accepted == 1


def silent(w):
    w.until(key="ready")
    w.terp.mode = "silent"
    w.tell(popup=True)
    w.until(key="trouble", reason="noAnswer", seconds=15)
    w.terp.mode = "ok"
    w.until(key="ready", seconds=9)


def dropped(w):
    w.until(key="ready")
    w.terp.mode = "drop"
    w.tell(popup=True)
    w.until(key="notRunning", seconds=3)
    w.terp.mode = "ok"
    w.until(key="ready", seconds=9)


def clicks(w):
    w.until(key="ready")
    w.tell(press="middle")
    w.until(key="listening", seconds=2)
    w.tell(act="mute", want=True)
    w.until(key="muted", seconds=2)
    w.tell(act="mute", want=False)
    w.until(key="listening", seconds=2)
    w.tell(press="middle")
    w.until(key="ready", seconds=2)
    w.terp.put("working")
    w.tell(press="right")
    w.until(key="ready", seconds=8)
    time.sleep(.5)
    assert w.commands() == ["talk", "mute", "mute", "talk", "stop"], w.commands()
    sent = [m for _, m in w.terp.got if m["cmd"] in ("talk", "mute", "stop")]
    assert [m["cmd"] for m in sent] == ["talk", "mute", "mute", "talk", "stop"], sent
    assert sent[0] == {"cmd": "talk", "want": True, "expect": {"open": False, "asked": None}}, sent[0]
    assert sent[1] == {"cmd": "mute", "want": True, "expect": {"open": True, "muted": False, "asked": None}}, sent[1]
    assert sent[2] == {"cmd": "mute", "want": False, "expect": {"open": True, "muted": True, "asked": None}}, sent[2]
    assert sent[3] == {"cmd": "talk", "want": False, "expect": {"open": True, "asked": None}}, sent[3]
    assert sent[4]["cmd"] == "stop" and sent[4]["expect"]["asked"] is None, sent[4]
    w.tell(press="left")
    w.until(popup=True, seconds=1)
    w.tell(press="left")
    w.until(popup=False, seconds=1)


def stop_never_declines_by_surprise(w):
    """The bar still says working when the question comes up, and then the right click lands."""
    w.until(key="working")
    w.terp.put("needsAnswer")
    w.tell(press="right")
    w.until(key="needsAnswer", popup=True, seconds=2)
    w.tell(press="middle")
    time.sleep(.5)
    assert w.commands() == [], w.commands()
    w.tell(act="stop", declines=True)
    w.until(key="ready", seconds=2)
    assert w.commands() == ["stop"]
    stop = [m for _, m in w.terp.got if m["cmd"] == "stop"][-1]
    assert type(stop["expect"]["asked"]) in (int, float) and stop["expect"]["asked"] > 0, stop


def stale_talk(w):
    """Listening was started by TerpPilot's own key, and the bar does not know yet: the click must not end it."""
    w.until(key="ready")
    w.terp.put("listening")
    w.tell(press="middle")
    w.until(key="listening", seconds=2)
    time.sleep(.5)
    assert w.commands() == [], w.commands()


def no_hearing_at_a_question(w):
    """Unmute is like Talk: not while a question is open, however the click got there."""
    w.until(key="needsAnswer", mute=False)
    w.tell(act="mute", want=False)
    w.until(popup=True, seconds=2)                          # the popup says where to answer
    w.tell(press="middle")
    time.sleep(.6)
    assert w.commands() == [], w.commands()
    # The bar still says muted when the question comes up, and then the click lands.
    w.tell(popup=False)
    w.terp.put("muted")
    w.until(key="muted", popup=False, mute=True, seconds=7)
    w.terp.put("needsAnswerMuted")
    w.tell(act="mute", want=False)
    w.until(key="needsAnswer", popup=True, mute=False, seconds=2)
    time.sleep(.6)
    assert w.commands() == [], w.commands()
    # Muting stays possible: it only makes TerpPilot hear less.
    w.terp.put("needsAnswer")
    w.until(key="needsAnswer", mute=True, seconds=3)
    w.tell(act="mute", want=True)
    w.until(mute=False, seconds=3)
    assert w.commands() == ["mute"] and w.terp.state["muted"], (w.commands(), w.terp.state)


def slow_start(w):
    """TerpPilot says "still starting" for longer than a Start click waits. That is no trouble, and no failed start."""
    w.until(key="notRunning", reason="notRunning")
    w.terp.mode, w.terp.hold, w.terp.not_yet = "starting", 2.8, 6
    w.tell(popup=True)
    w.until(popup=True, seconds=2)
    clicked = time.monotonic()
    w.tell(start=True)
    w.until(reason="starting", seconds=2)
    w.terp.start()
    w.until(key="ready", seconds=32)
    took = time.monotonic() - clicked
    after = [s for t, s in w.seen if t >= clicked]
    assert took > 20.5, f"too short to show anything: {took:.1f} s"
    assert not [s for s in after if s["key"] == "trouble" or s["notice"]], after
    assert all(s["reason"] == "starting" for s in after[:-1]), after
    assert w.terp.accepted == 1 and len(w.sent()) >= 7, (w.terp.accepted, w.sent())


def never_ready(w):
    """A TerpPilot that says "not yet" for ever is trouble in the end, and is then left in peace."""
    w.until(key="notRunning", reason="notRunning")
    w.terp.mode = "starting"
    w.terp.start()
    w.tell(popup=True)
    w.until(reason="starting", seconds=3)                   # it is there, and said so itself
    w.until(key="trouble", reason="noAnswer", seconds=12)
    at = time.monotonic()
    time.sleep(4)
    assert len(w.sent(at)) <= 2, w.sent(at)
    w.terp.mode = "ok"
    w.tell(popup=False)
    w.tell(popup=True)
    w.until(key="ready", seconds=3)


def late_clicks(w):
    """TerpPilot is slow to answer, so a click is old when its turn comes. Only a stop still goes, and never as a no."""
    w.until(key="ready")
    w.tell(popup=True)
    w.terp.mode, w.terp.hold = "slow", 3.0
    w.arrives()
    w.tell(act="talk", want=True)
    w.until(notice="late", seconds=5)
    assert w.commands() == [], w.commands()
    w.terp.put("working")
    w.arrives()
    w.tell(press="right")
    w.until(key="working", seconds=5)                       # the status that the old click was checked against
    w.until(key="ready", seconds=5)
    assert w.commands() == ["stop"], w.commands()
    w.terp.put("needsAnswer")
    w.arrives()
    w.tell(act="stop", declines=True)
    w.until(key="needsAnswer", seconds=5)
    time.sleep(.6)
    assert w.commands() == ["stop"], w.commands()
    w.terp.mode = "ok"
    w.arrives()
    time.sleep(.3)
    w.tell(act="stop", declines=True)
    w.until(key="ready", seconds=3)
    assert w.commands() == ["stop", "stop"], w.commands()


def a_hidden_bar_drops_clicks(w):
    """A click is not kept for when the bar is back."""
    w.until(key="ready")
    w.terp.mode, w.terp.hold = "slow", 1.0                  # the click still waits for its status when the bar goes
    w.tell_all(dict(act="talk", want=True), dict(hidden=True))
    time.sleep(2)
    assert w.commands() == [], w.commands()
    w.terp.mode = "ok"
    w.tell(hidden=False)
    time.sleep(1.5)
    assert w.commands() == [], w.commands()
    w.tell(act="talk", want=True)
    w.until(key="listening", seconds=2)
    assert w.commands() == ["talk"], w.commands()


def hung_then_killed(w):
    """TerpPilot hangs, and then somebody kills it: the bar says so at once, not after the long wait for an answer."""
    w.until(key="ready")
    w.terp.mode = "silent"
    w.tell(popup=True)
    w.until(key="trouble", reason="noAnswer", seconds=15)
    w.tell(popup=False)
    n, end = w.terp.accepted, time.monotonic() + 4
    while w.terp.accepted == n:                             # it calls again, and waits for an answer once more
        assert time.monotonic() < end, "no new connection"
        time.sleep(.02)
    time.sleep(.4)
    w.terp.stop(crash=True)
    w.until(key="notRunning", seconds=1.5)
    w.terp.mode = "ok"
    w.terp.start()
    w.tell(popup=True)
    w.until(key="ready", seconds=3)


def waits_grow(w):
    """A TerpPilot that takes the call and hangs up at once is asked again after 1, 2, 4 seconds, not every other second for ever."""
    w.until(key="ready")
    w.terp.mode = "closing"
    cut = time.monotonic()
    w.terp.cut()
    time.sleep(9.5)
    calls = [round(t - cut, 1) for t in w.terp.accept_times if t >= cut]
    assert len(calls) == 3 and all(abs(got - want) <= .6 for got, want in zip(calls, (1, 3, 7))), calls
    w.terp.mode = "ok"
    w.tell(popup=True)
    w.until(key="ready", seconds=3)


def refused(w):
    w.until(key="ready")
    w.terp.mode = "refuse"
    w.tell(popup=True)
    w.tell(act="type")
    w.until(notice="refused", key="ready", seconds=2)
    w.tell(popup=False)
    w.until(notice="", seconds=2)
    # With the popup left open, the notice goes by itself.
    w.tell(popup=True)
    w.tell(act="type")
    w.until(notice="refused", seconds=2)
    at = time.monotonic()
    w.until(notice="", seconds=13)
    assert time.monotonic() - at > 8, "the notice went too soon"


def paused(w):
    w.until(key="listening")
    for how in ("hidden", "locked"):
        w.tell(**{how: True})
        time.sleep(.5)
        at = time.monotonic()
        time.sleep(3)
        assert w.sent(at) == [], f"{how}: {w.sent(at)}"
        w.tell(**{how: False})
        time.sleep(.5)
        assert w.sent(at), "looks again at once"
    w.tell(locked=True)
    time.sleep(.3)
    w.terp.stop()
    time.sleep(1)
    w.terp.start()
    n = w.terp.accepted
    time.sleep(2.5)
    assert w.terp.accepted == n, "no connection while locked"
    w.tell(locked=False)
    w.until(key="listening", seconds=2)


def pace(w):
    w.until(key="ready")
    at = time.monotonic()
    time.sleep(11)
    idle = len(w.sent(at))
    w.terp.put("working")
    w.until(key="working")
    at = time.monotonic()
    time.sleep(5)
    active = len(w.sent(at))
    assert 2 <= idle <= 3 and 4 <= active <= 6, (idle, active)


def start_button(w):
    w.until(key="notRunning", reason="notRunning")
    w.tell(start=True)
    w.until(reason="starting", seconds=2)
    w.terp.start()
    w.until(key="ready", seconds=4)
    got = (w.dir / "started").read_text().split("\n")
    assert got[:3] == ["1", "--quiet", "MALLOC_CONF=unset"], got


def start_fails(w):
    w.until(key="notRunning", reason="notRunning")
    w.tell(start=True)
    w.until(reason="notRunning", notice="startFailed", seconds=24)
    # It comes up after all: nothing says that it did not.
    w.terp.start()
    w.tell(popup=True)
    w.until(key="ready", notice="", seconds=3)


def not_installed(w):
    w.until(key="notInstalled")
    w.tell(start=True)
    w.tell(press="right")
    w.tell(press="middle")
    w.until(popup=True, seconds=2)
    assert not (w.dir / "started").exists()


def quiet_when_absent(w):
    w.until(key="notRunning")
    time.sleep(8)


def pictures_running(w):
    for state in ("ready", "listening", "muted", "working", "needsAnswer", "needsAnswerMuted", "trouble", "setup"):
        w.terp.put(state)
        w.tell(popup=False)
        w.tell(popup=True)
        key = dict(setup="trouble", needsAnswerMuted="needsAnswer").get(state, state)
        w.until(key=key, reason=dict(trouble="failed", needsAnswerMuted="needsAnswer").get(state, state), mute=state in ("listening", "muted", "needsAnswer"))
        w.shoot(state)
    w.tell(vertical=True)
    w.shoot("vertical")


def pictures_absent(w):
    w.until(key="notRunning")
    w.shoot("notRunning")
    w.launcher.unlink()
    w.tell(popup=True)
    w.until(key="notInstalled")
    w.shoot("notInstalled")


def live_states(w):
    """A subscribe stream pushes state changes: no status polling, one read-only connection."""
    w.until(key="ready")
    w.tell(popup=True)
    at = time.monotonic()
    w.terp.put("listening")
    w.until(key="listening", seconds=1)
    w.terp.put("working")
    w.until(key="working", seconds=1)
    w.terp.put("needsAnswer")
    w.until(key="needsAnswer", seconds=1)
    assert w.sent(at) == [], w.sent(at)
    assert w.terp.accepted == 1, w.terp.accepted


def live_clicks(w):
    """Clicks send at once on a second connection from the pushed state, with no status read."""
    w.until(key="ready")
    at = time.monotonic()
    w.tell(press="middle")
    w.until(key="listening", seconds=2)
    assert "status" not in w.sent(at), w.sent(at)
    assert w.commands() == ["talk"], w.commands()
    w.tell(press="middle")
    w.until(key="ready", seconds=2)
    assert w.commands() == ["talk", "talk"], w.commands()
    sent = [m for _, m in w.terp.got if m["cmd"] == "talk"]
    assert sent[0] == {"cmd": "talk", "want": True, "expect": {"open": False, "asked": None}}, sent[0]
    assert sent[1] == {"cmd": "talk", "want": False, "expect": {"open": True, "asked": None}}, sent[1]
    assert w.terp.accepted == 2, w.terp.accepted


def live_restart(w):
    """When the stream closes, the next subscribe starts from a new snapshot."""
    w.until(key="ready")
    w.terp.cut()
    w.until(key="notRunning", seconds=2)
    w.terp.put("listening")
    w.until(key="listening", seconds=3)
    w.terp.put("ready")
    w.until(key="ready", seconds=2)


def live_bad_event(w):
    """A malformed event is trouble, and the next subscribe recovers."""
    w.until(key="ready")
    w.terp.bad_event = True
    w.terp.put("working")
    w.until(key="trouble", reason="noAnswer", seconds=3)
    w.terp.bad_event = False
    w.terp.put("ready")
    w.until(key="ready", seconds=4)


def live_click_uses_pushed_state(w):
    """While subscribed, a click decides on the pushed state and sends no status request."""
    w.until(key="needsAnswer")
    at = time.monotonic()
    w.tell(act="talk", want=True)
    w.until(popup=True, seconds=2)
    time.sleep(.3)
    assert w.sent(at) == [], w.sent(at)
    assert w.terp.accepted == 1, w.terp.accepted


def live_guard_refuses_talk_race(w):
    """A talk click decided on the old state is refused if the microphone changed before it arrived."""
    w.until(key="ready")
    w.terp.race_next = "listening"
    w.tell(press="middle")
    w.until(key="listening", notice="refused", seconds=3)
    time.sleep(.2)
    assert w.terp.state["phase"] == "listening" and w.terp.state["open"], w.terp.state
    assert w.commands() == ["talk"], w.commands()
    sent = [m for _, m in w.terp.got if m["cmd"] == "talk"][-1]
    assert sent == {"cmd": "talk", "want": True, "expect": {"open": False, "asked": None}}, sent


def live_guard_refuses_mute_race(w):
    """An unmute click is refused if the mute changed before it arrived."""
    w.until(key="muted")
    w.terp.race_next = "listening"
    w.tell(act="mute", want=False)
    w.until(key="listening", notice="refused", seconds=3)
    time.sleep(.2)
    assert w.terp.state["muted"] is False, w.terp.state
    assert w.commands() == ["mute"], w.commands()
    sent = [m for _, m in w.terp.got if m["cmd"] == "mute"][-1]
    assert sent == {"cmd": "mute", "want": False, "expect": {"open": True, "muted": True, "asked": None}}, sent


def live_guard_refuses_new_question(w):
    """A stop click decided without a question is refused if a question appeared first."""
    w.until(key="working")
    w.terp.race_next = "needsAnswer"
    w.tell(press="right")
    w.until(key="needsAnswer", notice="refused", seconds=3)
    time.sleep(.2)
    assert w.terp.state["phase"] == "holding", w.terp.state
    sent = [m for _, m in w.terp.got if m["cmd"] == "stop"][-1]
    assert sent == {"cmd": "stop", "expect": {"asked": None}}, sent


def live_decline_guard_refuses_new_question(w):
    """A decline click is refused if another question replaced the one it saw."""
    w.until(key="needsAnswer")
    old = w.terp.state["asked"]
    w.terp.race_next = "new_question"
    w.tell(act="stop", declines=True)
    w.until(notice="refused", seconds=3)
    time.sleep(.2)
    assert w.terp.state["phase"] == "holding" and w.terp.state["asked"] > old, w.terp.state
    assert w.commands() == ["stop"], w.commands()
    sent = [m for _, m in w.terp.got if m["cmd"] == "stop"][-1]
    assert sent == {"cmd": "stop", "expect": {"asked": old}}, sent


def live_old_server_refuses_actions(w):
    """Without guard support, actions are refused rather than sent as blind toggles."""
    w.until(key="ready")
    w.tell(press="middle")
    w.until(notice="refused", popup=True, seconds=2)
    w.tell(press="right")
    time.sleep(.2)
    assert w.commands() == [], w.commands()
    assert w.terp.state["phase"] == "asleep"


def live_subscribe_without_guards_refuses_actions(w):
    """A subscribed server without guards still refuses actions visibly."""
    w.until(key="ready")
    w.tell(press="middle")
    w.until(notice="refused", popup=True, seconds=2)
    w.tell(act="mute", want=True)
    time.sleep(.2)
    assert w.commands() == [], w.commands()


def live_missing_question_id(w):
    """A question without an identifier cannot be declined or muted by a click."""
    w.until(key="needsAnswer")
    w.tell(act="stop", declines=True)
    w.until(popup=True, seconds=2)
    w.tell(popup=False)
    w.tell(act="mute", want=True)
    w.until(popup=True, seconds=2)
    time.sleep(.3)
    assert w.commands() == [], w.commands()


def decline_is_not_sent_for_another_question(w):
    """A decline clicked for one question is not sent after another has taken its place."""
    w.until(key="needsAnswer")
    w.terp.mode, w.terp.hold = "slow_now", 1.0
    w.tell(act="stop", declines=True)
    w.arrives()
    w.terp.put("ready")
    w.terp.put("needsAnswer")
    w.until(popup=True, seconds=4)
    time.sleep(.3)
    assert w.commands() == [], w.commands()


def decline_is_not_sent_when_question_is_gone(w):
    """A decline click is dropped when the question closed before the status reply."""
    w.until(key="needsAnswer")
    w.terp.mode, w.terp.hold = "slow_now", 1.0
    w.tell(act="stop", declines=True)
    w.arrives()
    w.terp.put("ready")
    w.until(key="ready", seconds=4)
    time.sleep(.3)
    assert w.commands() == [], w.commands()


def big_paths(w):
    """A large launcher and a regular file at the socket path are not read into the shell."""
    w.until(key="notRunning", seconds=5)
    text = Path(f"/proc/{w.proc.pid}/status").read_text()
    rss = int(next(l for l in text.splitlines() if l.startswith("VmRSS:")).split()[1])
    assert rss < 400 * 1024, f"shell RSS {rss} kB"


def live_cmd_bad(w):
    """A bad answer on the command connection is trouble, and the stream comes back."""
    w.until(key="ready")
    w.terp.mode = "malformed"
    w.tell(press="middle")
    w.until(key="trouble", reason="noAnswer", seconds=3)
    w.terp.mode = "ok"
    w.until(key="ready", seconds=4)


def live_refused_fallback(w):
    """A server that refuses subscribe and closes is polled on the next connection."""
    w.until(key="ready", seconds=6)
    assert "subscribe" in w.sent() and "status" in w.sent(), w.sent()
    w.tell(popup=True)
    w.terp.put("listening")
    w.until(key="listening", seconds=3)


def live_slow_start(w):
    """A long start that refuses subscribe and closes does not say the start failed."""
    w.until(key="notRunning", reason="notRunning")
    w.terp.mode, w.terp.hold, w.terp.not_yet = "starting", 10.0, 2
    w.tell(popup=True)
    w.until(popup=True, seconds=2)
    clicked = time.monotonic()
    w.tell(start=True)
    w.until(reason="starting", seconds=2)
    w.terp.start()
    w.until(key="ready", seconds=30)
    took = time.monotonic() - clicked
    after = [s for t, s in w.seen if t >= clicked]
    assert took > 20.5, f"too short to show anything: {took:.1f} s"
    assert not [s for s in after if s["key"] == "trouble" or s["notice"]], after
    assert all(s["reason"] == "starting" for s in after[:-1]), after


# name: (arguments, how many socket warnings are fine)
TESTS = {
    pictures_running: ({}, 0), pictures_absent: (dict(up=False), 0), states: ({}, 0), restart: ({}, 9), bad_answers: ({}, 20), slow_and_chunked: ({}, 0), silent: ({}, 2), dropped: ({}, 9), clicks: ({}, 0),
    stop_never_declines_by_surprise: (dict(state="working"), 0), stale_talk: ({}, 0), refused: ({}, 0), paused: (dict(state="listening"), 2), pace: ({}, 0),
    start_button: (dict(up=False), 0), start_fails: (dict(up=False), 0), not_installed: (dict(up=False, installed=False), 0), quiet_when_absent: (dict(up=False), 0),
    no_hearing_at_a_question: (dict(state="needsAnswerMuted"), 0), slow_start: (dict(up=False), 0), never_ready: (dict(up=False), 0), late_clicks: ({}, 0),
    a_hidden_bar_drops_clicks: ({}, 0), hung_then_killed: ({}, 5), waits_grow: ({}, 6),
    live_states: (dict(subscribe=True), 0), live_clicks: (dict(subscribe=True), 0),
    live_restart: (dict(subscribe=True), 9), live_bad_event: (dict(subscribe=True), 9),
    live_click_uses_pushed_state: (dict(state="needsAnswer", subscribe=True), 0),
    decline_is_not_sent_for_another_question: (dict(state="needsAnswer"), 0),
    decline_is_not_sent_when_question_is_gone: (dict(state="needsAnswer"), 0),
    big_paths: (dict(up=False, big=True), 0),
    live_cmd_bad: (dict(subscribe=True), 9),
    live_refused_fallback: (dict(subscribe=False, subscribe_closes=True), 9),
    live_slow_start: (dict(up=False, subscribe=False, subscribe_closes=True), 9),
    live_guard_refuses_talk_race: (dict(subscribe=True), 0),
    live_guard_refuses_mute_race: (dict(state="muted", subscribe=True), 0),
    live_guard_refuses_new_question: (dict(state="working", subscribe=True), 0),
    live_decline_guard_refuses_new_question: (dict(state="needsAnswer", subscribe=True), 0),
    live_missing_question_id: (dict(state="needsAnswer", subscribe=True, hide_asked=True), 0),
    live_old_server_refuses_actions: (dict(guards=False), 0),
    live_subscribe_without_guards_refuses_actions: (dict(subscribe=True, guards=False), 0),
}


def one(test):
    options, most = TESTS[test]
    w, error, begun = None, "", time.monotonic()
    try:
        w = Widget(**options)
        test(w)
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        if w:
            error += f"\n    seen: {[s for _, s in w.seen][-6:]}"
    if w:
        try:
            wrong, warnings = w.end()
        except AssertionError as e:
            wrong, warnings = [f"forbidden command: {e}"], 0
        if wrong:
            error += "\n    log: " + "\n         ".join(wrong[:12])
        if warnings > most:
            error += f"\n    {warnings} socket warnings, at most {most} expected"
    return test.__name__, error, time.monotonic() - begun


if __name__ == "__main__":
    chosen = [t for t in TESTS if not sys.argv[1:] or t.__name__ in sys.argv[1:]]
    SHOTS.mkdir(exist_ok=True)
    chosen.sort(key=lambda t: t not in (start_fails, slow_start, late_clicks, hung_then_killed, pace, silent, refused, paused))    # the long ones first
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(one, chosen))
    for name, error, took in results:
        print(f"{'FAIL' if error else 'ok  '} {name} ({took:.1f} s)" + (f"\n    {error}" if error else ""))
    failed = sum(bool(e) for _, e, _ in results)
    print(f"{len(results) - failed} passed, {failed} failed")
    sys.exit(bool(failed))
