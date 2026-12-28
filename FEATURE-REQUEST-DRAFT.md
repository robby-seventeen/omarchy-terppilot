# Feature request draft for TerpPilot

Not sent. For https://github.com/OnlyTerp/TerpPilot, about the Linux version on `next`.

**Title:** Linux: a `subscribe` command on the socket, so status widgets need not poll

**Body:**

I made an unofficial Omarchy bar widget that shows whether TerpPilot is ready, listening, working, or waiting for an answer. The socket works well for this. `status` is quick, and leaving `question` blank for other programs is the right call.

The one gap is that a widget has to poll. Mine asks every second while something is going on and every 5 seconds when idle. Listening started with the Talk key can show up late, and `failed` clears itself after about 4 seconds, so a short failure can be missed.

**Suggestion:** a read-only `subscribe` command.

- Request: `{"cmd":"subscribe"}`
- First reply: the same as `status`.
- After that: one line whenever a field that `status` shows has changed, such as `{"event":"state","state":{...}}`.
- `question` stays blank for the same callers as in `status`.
- It gives no new rights: it starts nothing and answers nothing.

`Assistant.watch` already calls listeners when the state changes, so it may fit there. Two details to consider: `_guest` closes a connection after 600 seconds without a request, which a subscriber would run into, and a slow reader should be dropped so that it cannot hold up the app.

**Smaller, separate idea:** `talk` and `mute` only toggle. An optional `"on": true` or `false` would make a click safe when the widget is a moment behind.

I can test a change on Omarchy if that helps.
