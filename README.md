# TerpPilot Bar

An [Omarchy](https://omarchy.org) bar widget that shows what [TerpPilot](https://github.com/OnlyTerp/TerpPilot) is doing and controls it.

**Unofficial.** This is a separate project. It is not made, checked, or endorsed by TerpPilot or Omarchy.

![The popup when ready, listening, working, and waiting for an answer](preview.png)

## What it shows

| State | Meaning |
|---|---|
| Not installed | TerpPilot was not found. The popup links to its install guide |
| Not running | TerpPilot is installed. The popup has a Start button |
| Ready | Waiting for you |
| Listening | The microphone is open |
| Working | It is doing what you asked |
| Needs your answer | It has asked you something. Shown in the theme's urgent color |
| Muted | It is on, but does not hear you |
| Trouble | The last request failed, setup is not finished, or TerpPilot does not answer as expected |

## Requirements

- Omarchy with the Quickshell bar. Tested on 4.6.3.
- TerpPilot for Linux, a preview on its `next` branch. Follow [its own install guide](https://github.com/OnlyTerp/TerpPilot/tree/next/linux#install). This plugin never installs it. Tested with commit `628df17`.

The plugin has no other dependencies.

## Install

```bash
omarchy plugin add https://github.com/robby-seventeen/omarchy-terppilot.git
omarchy plugin enable io.github.robby-seventeen.terppilot
```

Plugins run unsandboxed inside the Omarchy shell, so read the code first.

After an update, run `omarchy restart shell`. On 4.6.3 the running shell can keep using the old code until then.

## Controls

| Click | Does |
|---|---|
| Left | Opens the popup |
| Middle | Starts or ends listening |
| Right | Stops what TerpPilot is doing |

The popup has Talk, Stop, Mute, Type, and Open TerpPilot.

**When TerpPilot asks a question,** answer it in TerpPilot's own bar. This widget cannot say yes and never shows the question. TerpPilot takes a stop as a "no", so right click opens the popup instead, where the button reads "Stop and decline". Talk and Unmute are off until the question is gone, because TerpPilot would take a "yes" that it hears. Mute still works.

## Privacy

- No network access, no telemetry, and no files written. The install guide opens in your browser, and only when you click it.
- It talks only to TerpPilot's socket on your own PC, and can send seven messages: `status`, `subscribe`, `talk`, `stop`, `mute`, `type`, and `show`.
- From each reply it keeps the phase, five yes-or-no values and when a question was asked. Any text in a reply is thrown away.
- It starts TerpPilot when you click Start, and runs `/usr/bin/test` to check that TerpPilot and its socket exist. No file contents are read.

## Known limits

- TerpPilot before the `subscribe` stream (Linux preview `next` at `cb20eeca`) does not know that command, so the widget asks it for status: every second while something is going on, every 5 seconds when idle. Listening started with TerpPilot's own key can then show up to 5 seconds late, and a short failure can be missed. Newer versions push each change as it happens.
- After TerpPilot is started some other way, it can take up to 15 seconds to show. Opening the popup looks at once.
- While subscribed, a click acts on the pushed state with no separate status read, and a decline carries the question's asked time so it is not sent for a different question. A status change can still land just before a click fires or just before TerpPilot acts on its command: a toggle can reverse, a question can be answered without being seen, and a change arriving as the button is clicked changes what it does. Without the stream, clicks read status first and a quick second toggle can use state from before the first took effect. Only TerpPilot can close these gaps.
- A click is dropped if TerpPilot takes more than 2 seconds to answer, or if the bar is hidden first. A stop is the exception: it is sent however late.
- While TerpPilot is still starting, the popup says "Starting TerpPilot." After about a minute of that it shows as Trouble, until TerpPilot answers.
- The widget knows TerpPilot's phases by name. If a newer TerpPilot adds one, it shows as Trouble until the plugin is updated.
- TerpPilot is found at `~/.local/bin/terppilot` or `/usr/bin/terppilot`. Started from elsewhere it still shows, but Start does not work.
- If you set `TERPPILOT_HOME`, the Omarchy shell must have it in its environment too.
- Quickshell logs a warning when TerpPilot quits, and now and then after a crash until it runs again.
- English only so far. Translations go in `i18n/`.

## Uninstall

```bash
omarchy plugin remove io.github.robby-seventeen.terppilot
```

This leaves TerpPilot as it is.

## Tests

```bash
node --test tests/protocol.test.js    # anywhere
tests/lint.sh                         # on Omarchy
python3 tests/live_test.py            # on Omarchy: the real widget against a fake TerpPilot, offscreen
```

## License

[MIT](LICENSE)
