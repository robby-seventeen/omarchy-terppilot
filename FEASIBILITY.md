# Feasibility

Date: 2026-12-27

**Verdict: feasible.** On a real Omarchy laptop TerpPilot passes its own `doctor`, starts, reports its state, and quits, and one Quickshell `Socket` object reconnected after TerpPilot quit, crashed, and restarted. A live session with real voice and jobs gave every expected state. The finished widget then did the same inside Omarchy's running shell.

## Test machine

Omarchy 4.6.3-1, Hyprland 0.57.2, Quickshell 0.3.2 (Omarchy build, revision `2b4501a`), one 1920x1080 screen. TerpPilot was already installed from `next` at `628df177af7c863ea5dece30b5713eb0a7545dad`, 250 commits behind its last fetched `origin/next`. Its `ipc.py`, `run.py`, and `__main__.py` are identical to the commit read below. `app.py` has a small difference.

## Phase 0 checklist

| Step | Status |
|---|---|
| 1. Install on Omarchy, run `./terppilot doctor` | **Done.** All 18 checks PASS, exit 0 |
| 2. Capture real `status` JSON | **Done**, except trouble. Ready, listening, muted, working, and needs-answer are from a live session (`omarchy-ready.json`, `omarchy-live.jsonl`). Trouble and unfinished setup use the real server with faked activity |
| 3. `Socket` holds a connection from a third-party plugin | **Done.** First as a separate test process, then as the enabled plugin in the running shell |
| 4. This file | Done |

## Socket test on Omarchy

`feasibility/lifecycle.sh` with `feasibility/probe/shell.qml`, polling every 500 ms and sending only `status`:

| Event | Result |
|---|---|
| TerpPilot not running | Connection error each try, probe keeps going |
| Start | Connected on the next try, `phase=asleep`, `window=yes`, `question` blank |
| Quit | Disconnect noticed at once, socket file removed |
| Start again | Reconnected with the new process id |
| `kill -9` | Disconnect noticed at once, **stale socket file left behind**, connections refused |
| Restart | Reconnected. The probe was never restarted |

Hyprland's key bindings were the same before and after. Each failed attempt logged one Quickshell warning, as expected from finding 8.

## Sources read

| Repo | Branch | Commit |
|---|---|---|
| OnlyTerp/TerpPilot | `next` | `1504af4279f006f7f88862173298775657495bc7` |
| omacom/omarchy | `quattro` (default) | `068b151ad0e26ace9f3844d417d82881063d2e6f` |
| quickshell-mirror/quickshell | default | `9b0f339b19057f4731bf3b48293307d7ef241671` |

Omarchy ships a different Quickshell revision, `2b4501a`. The socket test above ran on that one.

`next` moves fast. Test against a recorded commit.

## Known facts, checked

| Claim | Result |
|---|---|
| Socket path, one JSON object per line | Correct |
| `TERPPILOT_HOME` overrides the base | Correct. The socket is then `$TERPPILOT_HOME/terppilot/terppilot.sock`. The shell only sees the variable if its own environment has it |
| `status` returns the listed fields | Correct |
| Phases: asleep, opening, listening, working, holding | `opening` is only in the CLI's text table. The app never sets it. Keep it in the fixed list anyway |
| `talk`, `stop`, `mute`, `type`, `show`, `quit` | Correct, and open to a caller that is not a terminal. `type` and `show` fail when TerpPilot has no window |
| `question` is blank for other callers | Correct, confirmed over the socket |
| `yes` and `no` are refused | Correct by source. Not sent, per the security rules |
| No event subscription | Correct |

## Captured states

`feasibility/capture.py` runs TerpPilot's real `Assistant`, `Desk`, and `ipc.Server` in a temporary folder, with TerpPilot's own test fakes for everything else. Replies are in `feasibility/captures/`.

| State | phase | mood | open | muted | failed | ready |
|---|---|---|---|---|---|---|
| Ready | asleep | off | false | false | false | true |
| Listening | listening | on | true | false | false | true |
| Muted | listening | off | true | true | false | true |
| Working | working | working | false | false | false | true |
| Needs your answer | holding | ask | false | false | false | true |
| Trouble | asleep | broken | false | false | true | true |
| Setup not finished | asleep | off | false | false | false | false |

One connection handled 500 polls at about 0.14 ms each. Replies were about 760 bytes.

## Findings that affect the design

1. **`stop` answers an open question with "no".** Confirmed: sending `stop` during `holding` made the approval return false. It can never approve anything, but a plain right click would decline the question. This needs a decision, see below.
2. **`mute` only works while the call is open.** Otherwise it replies `ok: true` and does nothing. The button should be disabled then.
3. **`talk` is a toggle.** With stale state, a middle click can do the opposite of what the bar shows. The server has no separate start and end commands suited to a click.
4. **Trouble can be missed.** `failed` cleared itself after 4.0 s in the test, so a 5 second idle poll can skip it. Polling every second during and just after activity catches most cases.
5. **Listening can show up to 5 seconds late** when it was started by TerpPilot's own key while the widget was idle.
6. **`ready: false` is not in the list of bar states.** It means first setup is unfinished. Proposal: show it as trouble, with "Finish setup in TerpPilot".
7. **The default `SplitParser` cannot cap a line.** It buffers until it finds a newline. With `splitMarker: ""` it passes chunks through, so our JS can keep its own capped buffer and drop the connection on overflow.
8. **Every failed connection logs a Quickshell warning.** Check that the socket file exists before connecting, and back off, since a crash leaves a stale file behind.
9. **Always discard `question`.** It is blank only because Quickshell is not a terminal program. A shell started by hand in a terminal might qualify, and then the text would be sent.
10. **Omarchy's tooltip already uses `Text.PlainText`.** Escaping would show literal `&lt;`. Passing only our own fixed strings meets the rule better.
11. **`PluginBarApi.run` takes a command string.** Start TerpPilot with an argument list instead (`Quickshell.execDetached([...])`), so no shell is involved.
12. **There is one widget per monitor,** so one connection each. The server allows 32 in total and closes a connection after 10 idle minutes.

## Why the Quickshell part looks feasible

- `Socket` in `Quickshell.Io` keeps a connection open and supports write, flush, and reconnect. Omarchy's shell uses it itself.
- Omarchy documents plugins as unsandboxed code in the shell process. I found no import restriction in the plugin validator.
- `PluginBarApi` provides `barHidden` and `sessionLocked`, which the pause rule needs.

## In the running shell

The enabled widget kept one connection, noticed quit and `kill -9`, and reconnected after each restart of TerpPilot, all in the same shell process. The log had no errors from the plugin beyond the expected socket warnings.

Omarchy 4.6.3 notices an edited plugin and rebuilds it, but from cached code: neither saving the file nor `reloadPlugins` loaded the new version. `omarchy restart shell` did.

## Not seen yet

1. A real trouble reply. It did not happen in the live session.
2. The `type` and `show` windows, opened from the widget.

Confirmed on the machine: the shell's `PATH` includes `~/.local/bin`, `TERPPILOT_HOME` is not set there, and `qmllint` is at `/usr/lib/qt6/bin/qmllint`.
