"""Capture status replies from TerpPilot's own Assistant, Desk and ipc.Server.

The desktop, voice, brain and pilot are TerpPilot's test fakes, so these are real
wire replies from faked activity. They do not show that TerpPilot works on Omarchy.
Usage: python3 feasibility/capture.py <TerpPilot/linux> <output-dir>
"""
import json, os, shutil, socket, sys, tempfile, time
from pathlib import Path

linux, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.dont_write_bytecode = True
home = tempfile.mkdtemp(prefix="terp-capture-")
os.environ["TERPPILOT_HOME"] = home
sys.path[:0] = [str(linux), str(linux / "tests")]

from fake import FakeDesktop, FakeScreen
from terp import ipc
from terp.app import Assistant
from terp.core import Outcome
from terp.run import Desk
from terp.services import LinuxServices
from terp.wiring import Parts
from test_app import Brains, Pilot, Settings, Voice, hold, until

settings = Settings(ready=True, speaks=False, ears="local", hotkey="", sounds=False, history=False, history_days=0)
pilot = Pilot()
app = Assistant(Parts(settings, tests=True, made=dict(
    services=LinuxServices(settings=settings, practice=True), desktop=FakeDesktop(FakeScreen()),
    pilot=pilot, voice=Voice(), keys=None, brains=Brains())))
desk = Desk(app, lambda: False)
server = ipc.Server(desk.handle)
app.start()
assert until(lambda: all(e.is_set() for e in app.parts.events.values()))

ALLOWED = {"status", "talk", "stop", "mute", "type", "show"}
sock = socket.socket(socket.AF_UNIX)
sock.connect(str(server.at))
reader = sock.makefile("rb")

def ask(cmd, **more):
    assert cmd in ALLOWED
    sock.sendall(json.dumps(dict(cmd=cmd, **more)).encode() + b"\n")
    return json.loads(reader.readline())

def phase(name):
    assert until(lambda: app.state()["phase"] == name), (name, app.state()["phase"])

def capture(name):
    got = ask("status")
    (out / f"{name}.json").write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n")
    s = got["state"]
    print(f"{name:12}", {k: s[k] for k in ("phase", "mood", "open", "muted", "failed", "ready", "busy", "question")})

try:
    phase("asleep"); capture("ready")
    print("mute while asleep:", ask("mute")); time.sleep(.6); print("  muted =", ask("status")["state"]["muted"])
    ask("talk"); phase("listening"); capture("listening")
    ask("mute"); assert until(lambda: app.state()["muted"]); capture("muted")
    ask("talk"); phase("asleep"); print("talk while muted and open: ends listening")

    pilot.does["long job"] = hold(20)
    app.said("long job"); phase("working"); capture("working")
    ask("stop"); phase("asleep"); print("stop while working: job ended")

    answers = []
    def asks(p, goal):
        answers.append(app.approve("Send “see you at 7” to Ada?"))
        return Outcome("done", "Finished")
    pilot.does["needs approval"] = asks
    app.said("needs approval"); phase("holding"); capture("needs-answer")
    ask("stop"); assert until(lambda: answers); print("stop while holding: approve() returned", answers[0]); phase("asleep")

    pilot.does["bad job"] = lambda p, g: Outcome("error", "It broke")
    app.said("bad job"); assert until(lambda: app.state()["failed"]); t = time.monotonic(); capture("trouble")
    assert until(lambda: not app.state()["failed"], 15); print(f"failed flag cleared itself after {time.monotonic() - t:.1f} s")

    settings["ready"] = False
    app.said("poke"); assert until(lambda: not app.state()["ready"]); phase("asleep"); capture("not-set-up")
    print("type, no window:", ask("type")); print("show, no window:", ask("show", page="home"))
    t = time.monotonic()
    for _ in range(500): ask("status")
    print(f"500 polls on one connection: {(time.monotonic() - t) * 2:.2f} ms each")
finally:
    sock.close(); server.close(); app.close()
    shutil.rmtree(home, ignore_errors=True)
