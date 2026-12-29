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
- TerpPilot for Linux, a preview on its `next` branch with socket action checks (`guards: true` in status replies, TerpPilot pull request #697). Follow [its own install guide](https://github.com/OnlyTerp/TerpPilot/tree/next/linux#install). This plugin never installs it. Older previews show state and Start, but Talk, Mute, and Stop are refused.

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

**When TerpPilot asks a question,** answer it in TerpPilot's own bar. This widget cannot say yes and never shows the question. TerpPilot takes a stop as a "no", so right click opens the popup instead, where the button reads "Stop and decline". That decline names the question and is not sent if the question was replaced or is already gone. Talk and Unmute are off until the question is gone, because TerpPilot would take a "yes" that it hears. Mute still works.

## Privacy

- No network access, no telemetry, and no files written. The install guide opens in your browser, and only when you click it.
- It talks only to TerpPilot's socket on your own PC, and can send seven messages: `status`, `subscribe`, `talk`, `stop`, `mute`, `type`, and `show`.
- From each reply it keeps the phase, six yes-or-no values and when a question was asked. Any text in a reply is thrown away.
- Talk and Mute carry `want`, and Talk, Mute, and Stop carry the exact state they were decided on (`expect`). The widget sends them only when the status reply advertises `guards: true`. A TerpPilot that advertises it checks them before acting, so a change after a click refuses the command instead of reversing it.
- It starts TerpPilot when you click Start, and runs `/usr/bin/test` to check that TerpPilot and its socket exist. No file contents are read.

## Known limits

- TerpPilot before the `subscribe` stream (Linux preview `next` at `cb20eeca`) does not know that command, so the widget asks it for status: every second while something is going on, every 5 seconds when idle. Listening started with TerpPilot's own key can then show up to 5 seconds late, and a short failure can be missed. Newer versions push each change as it happens.
- After TerpPilot is started some other way, it can take up to 15 seconds to show. Opening the popup looks at once.
- Talk, Mute, and Stop need a TerpPilot status reply with `guards: true`. Against older previews those actions show a refusal notice and send nothing; state display, Start, Type, and Open TerpPilot still work. Stop and decline is refused when the question identity is missing or changed before sending.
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
