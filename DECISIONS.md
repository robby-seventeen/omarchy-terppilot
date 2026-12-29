# Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-27 | Do not start Phase 1 until TerpPilot is shown working on Omarchy | Required by the brief, and TerpPilot lists Omarchy as unverified |
| 2026-12-27 | Capture states from TerpPilot's real server with its test fakes, and label them as such | No Omarchy machine here. Gives exact wire output without a microphone, model, or the user's settings |
| 2026-12-27 | Also clone Quickshell into `reference/` | Needed to check line limits and reconnect behavior of `Socket` |
| 2026-12-27 | Leave the existing TerpPilot install in `~/src/TerpPilot` untouched | Outside this directory |
| 2026-12-27 | Test on the Omarchy laptop with TerpPilot started quietly, and never send `talk` unattended | `talk` opens a live microphone |
| 2026-12-27 | Keep the laptop's installed TerpPilot commit | Its socket code matches the commit that was read |
| 2026-12-27 | While a question is open, right click opens the popup and Stop reads "Stop and decline" | TerpPilot treats `stop` as "no". Owner left the choice to us |
| 2026-12-27 | While a question is open, Talk and middle click do nothing but open the popup | Opening the microphone then could let a stray "yes" through |
| 2026-12-27 | Every click reads a fresh status first and says what it wants to end up with | `talk` and `mute` only toggle, and the bar can be up to 5 seconds old |
| 2026-12-27 | The install link opens the browser on click, through `Qt.openUrlExternally` with a fixed address | Owner agreed |
| 2026-12-27 | Unfinished setup shows as Trouble, "Finish setup in TerpPilot" | It is not in the brief's list of states |
| 2026-12-27 | Start runs `terppilot --quiet` with an argument list | No shell involved, and the bar already shows that it runs |
| 2026-12-27 | Installed means `~/.local/bin/terppilot` or `/usr/bin/terppilot` exists | The places its installer and packages use. A running TerpPilot counts either way |
| 2026-12-27 | Look for the socket file before connecting, retry after 1, 2, 4, 8, then every 15 seconds | Quickshell logs a warning for each failed connection |
| 2026-12-27 | The waits start over only after TerpPilot had answered well, not after every connection | One that takes the call and hangs up at once, as TerpPilot does when it has no room, was asked every 2 seconds for ever |
| 2026-12-27 | Anything unexpected on the socket closes it and shows Trouble | Simple, and TerpPilot sends exactly one line per request |
| 2026-12-27 | Also pause under a fullscreen window | The bar cannot be seen there |
| 2026-12-27 | The entry file is `TerpWidget.qml`, not `BarWidget.qml` | `qmllint` takes the latter for Omarchy's own `BarWidget` |
| 2026-12-27 | No `quit` button | Not in the brief's popup |
| 2026-12-27 | Ready and not running use the "account voice" icons, not a robot | Omarchy's agents widget is a robot too, a few places along the bar |
| 2026-12-27 | Test new plugin code in the bar only after `omarchy restart shell` | 4.6.3 keeps running cached code otherwise |
| 2026-12-27 | The preview shows the real widget code drawn offscreen in the current theme, with a fake TerpPilot behind it | Shows four states at once and none of the user's desktop |
| 2026-12-27 | `shots/` is not part of the repository | Test output. `preview.png` is what gets published |
| 2026-12-27 | While a question is open, Unmute does nothing but open the popup, like Talk. Mute still works | TerpPilot takes a "yes" that it hears, and it hears again after an unmute. Found in the code review |
| 2026-12-27 | `talk` and `mute` are only sent for a click that says which way it wants them | A toggle sent blind can open the microphone |
| 2026-12-27 | A status answered with a plain `ok: false` means "still starting": show Starting, ask again every second, give up after 6 in a row | TerpPilot holds the answer for 10 seconds and then says so. It was shown as Trouble, and then as a failed start |
| 2026-12-27 | A click older than 2 seconds when its status arrives is dropped, with a notice. Clicks are dropped when the bar is hidden or the session locks | A late `talk` would open the microphone when nobody expects it |
| 2026-12-27 | A plain stop is sent however late. A late "Stop and decline" is not: the popup comes up again | The brake must work. A late "no" could meet a question that nobody has seen |
| 2026-12-27 | A notice goes after 10 seconds, and "did not start" goes as soon as TerpPilot answers | It was kept until the next click, next to a state it no longer fit |
| 2026-12-27 | When the connection drops, the bar says not running at once, also after Trouble | It waited for the 12 second answer timeout first |
| 2026-12-27 | The install link still hands the shell's `MALLOC_CONF` on to the browser | Removing it needs a second process launch, which the brief rules out. Only programs built on jemalloc read it |
| 2026-12-27 | Scripts under `tests/` check a folder name before `rm -rf`, a pid before `kill -9`, and their backups before they change the installed copy | They run against a real machine. Found in the code review |
| 2026-12-28 | Use the read-only `subscribe` stream when TerpPilot accepts it, and keep polling when it does not | Pushed state changes remove the polling delay. Versions before `cb20eeca` answer a plain no and stay open for status |
| 2026-12-28 | Commands take a second connection while subscribed | The stream is read-only. A click still reads a fresh status first, then sends on that connection as before |
| 2026-12-28 | Check stream events like status replies, and keep `window` when `parts` is absent | Socket data is untrusted. A state event replaces only what it names |
| 2026-12-28 | Version 0.2.0 | The plugin now uses the newer socket stream when TerpPilot offers it |
| 2026-12-29 | While subscribed, clicks decide on the pushed state and send at once; poll fallback keeps its status read | The stream is already newer than a separate status request, and the extra read only added a race |
| 2026-12-29 | Stop and decline carries the question's asked time and is not sent if the question changed | A click must not decline a different question that took the old one's place |
| 2026-12-29 | Path probes use `/usr/bin/test` instead of `FileView` content loads | `FileView` reads whole files; checking existence needs only stat |
| 2026-12-29 | Talk and Mute carry `want`; Talk, Mute, and Stop carry `expect` (`open`, `muted`, `asked`); TerpPilot checks them on its own loop before acting | A state change after a click must not reverse a toggle or dismiss another question. Older versions ignore unknown fields |
| 2026-12-29 | `asked` is kept only while a question is open and finite; a decline needs both the click and status identity and equal values | A missing identifier must fail closed, not decline whichever question is open |
| 2026-12-29 | Version 0.3.0 | The plugin now sends checked actions and refuses unguarded ones |
| 2026-12-29 | Require `guards: true` in status before sending Talk, Mute, or Stop; otherwise show refused and send nothing | Old TerpPilot ignores the fields, so sending would keep the race; refusing is the only fail-closed choice |
| 2026-12-29 | Stop and decline is refused when the question is already gone; plain Stop is unchanged | A decline click must not halt a job the question was just approved for |
