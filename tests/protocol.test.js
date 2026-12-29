const test = require("node:test")
const assert = require("node:assert")
const fs = require("node:fs")
const path = require("node:path")
const P = require("../Protocol.js")

const root = path.join(__dirname, "..")
const captures = path.join(root, "feasibility", "captures")
const capture = name => JSON.stringify(JSON.parse(fs.readFileSync(path.join(captures, name + ".json"), "utf8")))
const up = line => P.view("up", P.readStatus(line), true, false)
const reply = (state, more) => JSON.stringify({
  ok: true, guards: true, parts: { window: "yes" },
  state: { phase: "asleep", open: false, muted: false, failed: false, ready: true, ...state }, ...more
})

test("captured replies map to the right state", () => {
  const want = {
    ready: "ready", listening: "listening", muted: "muted", working: "working", "needs-answer": "needsAnswer",
    trouble: "trouble", "not-set-up": "trouble", "omarchy-ready": "ready"
  }
  for (const [name, key] of Object.entries(want)) assert.equal(up(capture(name)).key, key, name)
  assert.equal(up(capture("not-set-up")).reason, "setup")
})

test("the live Omarchy session maps in order", () => {
  const lines = fs.readFileSync(path.join(captures, "omarchy-live.jsonl"), "utf8").trim().split("\n")
  const keys = lines.map(l => up(JSON.stringify(JSON.parse(l).reply)).key)
  assert.deepEqual(keys.filter((k, i) => k !== keys[i - 1]),
    ["ready", "listening", "muted", "listening", "working", "listening", "working", "needsAnswer", "working", "listening", "ready"])
})

const asRequest = line => {
  assert.ok(line.endsWith("\n") && line.indexOf("\n") === line.length - 1, line)
  return JSON.parse(line)
}

test("only allowed commands can be sent", () => {
  assert.deepEqual([...P.COMMANDS].sort(), ["mute", "show", "status", "stop", "subscribe", "talk", "type"])
  for (const bad of ["yes", "no", "do", "act", "look", "check", "question", "say", "undo", "quit", "toString", "__proto__", "", undefined])
    assert.equal(P.request(bad), "", String(bad))
  for (const name of ["status", "subscribe", "type", "show"]) assert.equal(asRequest(P.request(name)).cmd, name)
  const ready = P.readStatus(reply({})), listening = P.readStatus(reply({ phase: "listening", open: true })), holding = P.readStatus(reply({ phase: "holding", open: true, asked: 42 }))
  assert.deepEqual(asRequest(P.request("talk", { want: true }, ready)), { cmd: "talk", want: true, expect: { open: false, asked: null } })
  assert.deepEqual(asRequest(P.request("mute", { want: true }, listening)), { cmd: "mute", want: true, expect: { open: true, muted: false, asked: null } })
  assert.deepEqual(asRequest(P.request("mute", { want: true }, holding)), { cmd: "mute", want: true, expect: { open: true, muted: false, asked: 42 } })
  assert.deepEqual(asRequest(P.request("stop", {}, ready)), { cmd: "stop", expect: { asked: null } })
  assert.deepEqual(asRequest(P.request("stop", { declines: true, asked: 42 }, holding)), { cmd: "stop", expect: { asked: 42 } })
  for (const name of ["talk", "mute", "stop"]) assert.equal(P.request(name), "", name)
})

test("actions cannot be sent without checked state", () => {
  const ready = P.readStatus(reply({})), holding = P.readStatus(reply({ phase: "holding", open: true, asked: 42 })), unknown = P.readStatus(reply({ phase: "holding", open: true }))
  assert.equal(P.request("talk", {}, ready), "")
  assert.equal(P.request("talk", { want: true }, holding), "")
  assert.equal(P.request("talk", { want: "yes" }, ready), "")
  assert.equal(P.request("mute", { want: true }, ready), "")
  assert.equal(P.request("mute", { want: "yes" }, holding), "")
  assert.equal(P.request("stop", {}, null), "")
  assert.equal(P.request("stop", { declines: true, asked: 42 }, unknown), "")
  assert.equal(P.request("stop", { declines: true, asked: 41 }, holding), "")
  assert.equal(P.request("stop", { declines: true, asked: 42 }, ready), "")
  assert.equal(P.request("stop", { declines: true }, holding), "")
  assert.equal(P.request("stop", { declines: true, asked: Infinity }, holding), "")
  assert.equal(P.request("mute", { want: true }, { ...ready, phase: "holding", asked: null }), "")
})

test("actions need a TerpPilot that checks state", () => {
  const old = { ...P.readStatus(reply({})), guards: false }
  assert.equal(old.guards, false)
  for (const intent of [{ command: "talk", want: true }, { command: "mute", want: true }, { command: "stop" }]) assert.equal(decide(intent, old), "refuse")
  assert.equal(P.request("talk", { want: true }, old), "")
  assert.equal(P.request("mute", { want: true }, { ...old, open: true }), "")
  assert.equal(P.request("stop", {}, old), "")
  const plain = JSON.stringify({ ok: true, state: { phase: "asleep", open: false, muted: false, failed: false, ready: true }, parts: { window: "yes" } })
  assert.equal(P.readStatus(plain).guards, false)
})

test("no QML file writes to the socket around the list", () => {
  const qml = fs.readdirSync(root).filter(f => f.endsWith(".qml")).map(f => fs.readFileSync(path.join(root, f), "utf8")).join("\n")
  assert.equal(qml.match(/\.write\(/g).length, 2)
  assert.equal(qml.match(/execDetached\(/g).length, 1)
  assert.doesNotMatch(qml, /XMLHttpRequest|bar\.run\(|"cmd"/)
  assert.doesNotMatch(qml, /FileView/)
  assert.equal(qml.match(/\bProcess\s*\{/g).length, 3)
  assert.equal(qml.match(/"\/usr\/bin\/test"/g).length, 1)
})

test("every Text is plain", () => {
  for (const f of fs.readdirSync(root).filter(f => f.endsWith(".qml"))) {
    const lines = fs.readFileSync(path.join(root, f), "utf8").split("\n")
    lines.forEach((l, i) => { if (/(^|\s)Text \{/.test(l)) assert.match(lines[i + 1], /textFormat: Text\.PlainText/, `${f}:${i + 1}`) })
  }
})

test("no socket text gets through", () => {
  const evil = '<img src="https://example.invalid/x">'
  const got = P.readStatus(reply({ question: evil, shortcut_note: evil, mood: evil, source: evil }, { version: evil, problems: [{ why: evil }] }))
  assert.deepEqual(got, { phase: "asleep", open: false, muted: false, failed: false, ready: true, asked: null, window: true, guards: true })
  assert.equal(P.readStatus(reply({ phase: evil })), null)
})

test("malformed status is refused", () => {
  const bad = ["", "nope", "[]", "null", "5", '"x"', "{}", '{"ok":true}', '{"ok":true,"state":[]}', '{"ok":true,"state":null}',
    '{"ok":false,"error":"x"}', '{"ok":1,"state":{}}', reply({ phase: "dancing" }), reply({ phase: 3 }), reply({ phase: ["asleep"] }),
    reply({ phase: "constructor" }), reply({ muted: "yes" }), reply({ open: 1 }), reply({ failed: null }), reply({ ready: undefined }), "[".repeat(50000)]
  for (const line of bad) assert.equal(P.readStatus(line), null, line.slice(0, 60))
  assert.equal(P.readStatus(reply({ pad: "x".repeat(P.MAX_LINE) })), null)
})

test("window needs an exact yes", () => {
  for (const parts of [undefined, null, [], {}, { window: "no" }, { window: true }])
    assert.equal(P.readStatus(reply({}, { parts })).window, false)
})

test("subscribe events replace the state and keep window when parts is absent", () => {
  const prev = P.readStatus(reply({}))
  const state = { phase: "listening", open: true, muted: false, failed: false, ready: true, question: "", shortcut: "<img src=x>" }
  const ev = extra => JSON.stringify({ event: "state", state, ...extra })
  assert.deepEqual(P.readEvent(ev({}), prev), { phase: "listening", open: true, muted: false, failed: false, ready: true, asked: null, window: true, guards: true })
  assert.equal(P.readEvent(ev({}), { ...prev, guards: false }).guards, false)
  assert.equal(P.readEvent(ev({ guards: false }), prev).guards, false)
  assert.equal(P.readEvent(ev({ guards: "yes" }), prev).guards, false)
  assert.equal(P.readEvent(ev({ parts: { window: "no" } }), prev).window, false)
  assert.equal(P.readEvent(ev({ parts: {} }), prev).window, false)
  assert.equal(P.readEvent(ev({ parts: [] }), prev).window, false)
  assert.equal(P.readEvent(ev({}), P.readStatus(reply({}, { parts: { window: "no" } }))).window, false)
  const bad = ["", "nope", "[]", "null", "{}", '{"event":"state"}', '{"event":"state","state":null}', '{"event":"other","state":{}}',
    JSON.stringify({ event: "state", state: { ...state, phase: "dancing" } }), JSON.stringify({ event: "state", state: { ...state, phase: "<img src=x>" } }),
    JSON.stringify({ event: "state", state: { ...state, muted: "yes" } }), JSON.stringify({ event: "state", state: { ...state, open: 1 } }),
    JSON.stringify({ event: "state", state: { ...state, failed: null } }), JSON.stringify({ event: "state", state: { ...state, ready: undefined } }),
    JSON.stringify({ event: "state", state: { ...state, pad: "x".repeat(P.MAX_LINE) } })]
  for (const line of bad) assert.equal(P.readEvent(line, prev), null, line.slice(0, 60))
})

test("asked is kept only while a question is open and it is finite", () => {
  const holding = asked => P.readStatus(reply({ phase: "holding", asked }))
  assert.equal(holding(12.5).asked, 12.5)
  for (const asked of [undefined, null, "12.5", true, [], {}])
    assert.equal(holding(asked).asked, null, String(asked))
  assert.equal(holding(1e999).asked, null)
  assert.equal(P.readStatus(reply({ asked: 12.5 })).asked, null)
  assert.equal(P.readStatus(reply({ phase: "working", asked: 12.5 })).asked, null)
})

test("acknowledgements", () => {
  assert.equal(P.readAck('{"ok":true}'), true)
  assert.equal(P.readAck('{"ok":false,"error":"There is no window."}'), false)
  for (const bad of ["", "{}", "[true]", '{"ok":"true"}']) assert.equal(P.readAck(bad), null)
})

test("still starting is a plain no, not nonsense", () => {
  const starting = '{"ok": false, "error": "TerpPilot is still starting."}'
  assert.equal(P.readStatus(starting), null)
  assert.equal(P.readAck(starting), false)
  for (const bad of ["", "nope", "null", "[false]", '{"ok":"false"}', '{"ok":0}', '{"error":"TerpPilot is still starting."}']) assert.equal(P.readAck(bad), null, bad)
  assert.ok(P.WARM_TRIES >= 1 && P.WARM_TRIES <= 10)
})

test("lines are put together from chunks", () => {
  let got = P.feed("", '{"a"')
  assert.deepEqual(got, { lines: [], rest: '{"a"', overflow: false })
  got = P.feed(got.rest, ':1}\n{"b"')
  assert.deepEqual(got, { lines: ['{"a":1}'], rest: '{"b"', overflow: false })
})

test("a line, a tail or a flood over the limit overflows", () => {
  const long = "x".repeat(P.MAX_LINE + 1)
  assert.equal(P.feed("", "x".repeat(P.MAX_LINE)).overflow, false)
  for (const [kept, chunk] of [["", long], ["", long + "\n"], ["x".repeat(P.MAX_LINE), "x"], ["", "\n".repeat(P.MAX_LINES + 1)]])
    assert.deepEqual(P.feed(kept, chunk), { lines: [], rest: "", overflow: true })
})

test("state without a connection", () => {
  assert.equal(P.view("down", null, false, false).key, "notInstalled")
  assert.equal(P.view("down", null, true, false).key, "notRunning")
  assert.equal(P.view("down", null, true, true).reason, "starting")
  assert.equal(P.view("bad", null, true, false).key, "trouble")
  assert.equal(P.view("up", P.readStatus(reply({})), false, false).key, "ready")
})

test("which state wins", () => {
  assert.equal(up(reply({ phase: "holding", muted: true, open: true, failed: true })).key, "needsAnswer")
  assert.equal(up(reply({ phase: "working", muted: true, open: true })).key, "working")
  assert.equal(up(reply({ phase: "listening", open: true, failed: true })).key, "trouble")
  assert.equal(up(reply({ phase: "opening" })).key, "listening")
})

const status = more => P.readStatus(reply(more))
// A click made half a second before the status came.
const decide = (intent, s) => P.decide({ at: 1000, ...intent }, s, 1500)

test("clicks are checked against the fresh status", () => {
  const holding = status({ phase: "holding", open: true, asked: 100 }), listening = status({ phase: "listening", open: true }), asleep = status({})
  assert.equal(decide({ command: "stop" }, holding), "ask")
  assert.equal(decide({ command: "stop", declines: "true", asked: 100 }, holding), "ask")
  assert.equal(decide({ command: "stop", declines: true, asked: 100 }, holding), "send")
  assert.equal(decide({ command: "stop", declines: true }, holding), "ask")
  assert.equal(decide({ command: "stop" }, listening), "send")
  assert.equal(decide({ command: "talk", want: false }, holding), "ask")
  assert.equal(decide({ command: "talk", want: true }, asleep), "send")
  assert.equal(decide({ command: "talk", want: true }, listening), "skip")
  assert.equal(decide({ command: "talk", want: false }, listening), "send")
  assert.equal(decide({ command: "mute", want: true }, asleep), "skip")
  assert.equal(decide({ command: "mute", want: true }, listening), "send")
  assert.equal(decide({ command: "mute", want: false }, listening), "skip")
  assert.equal(decide({ command: "type" }, asleep), "send")
  assert.equal(decide({ command: "show" }, P.readStatus(reply({}, { parts: {} }))), "refuse")
  assert.equal(decide({ command: "yes" }, holding), "refuse")
})

test("nothing makes TerpPilot hear while a question is open", () => {
  const heard = status({ phase: "holding", open: true, asked: 100 }), muted = status({ phase: "holding", open: true, muted: true, asked: 100 }), closed = status({ phase: "holding", asked: 100 })
  for (const s of [heard, muted, closed]) for (const want of [true, false]) assert.equal(decide({ command: "talk", want }, s), "ask")
  assert.equal(decide({ command: "mute", want: false }, muted), "ask")
  assert.equal(decide({ command: "mute", want: true }, heard), "send")
  assert.equal(decide({ command: "mute", want: true }, muted), "skip")
  assert.equal(decide({ command: "mute", want: false }, heard), "skip")
  for (const want of [true, false]) assert.equal(decide({ command: "mute", want }, closed), "skip")
  assert.equal(decide({ command: "mute", want: true }, status({ phase: "holding", open: true })), "ask")
  // with no question, unmute is an ordinary click
  assert.equal(decide({ command: "mute", want: false }, status({ phase: "listening", open: true, muted: true })), "send")
})

test("a toggle says what it wants to end up with", () => {
  const listening = status({ phase: "listening", open: true, muted: true })
  for (const want of [undefined, null, 0, 1, "true", "false", {}]) {
    assert.equal(decide({ command: "talk", want }, listening), "refuse", String(want))
    assert.equal(decide({ command: "mute", want }, listening), "refuse", String(want))
  }
})

test("a decline names the question it answers", () => {
  const one = status({ phase: "holding", open: true, asked: 100 })
  const other = status({ phase: "holding", open: true, asked: 200 })
  const unknown = status({ phase: "holding", open: true })
  assert.equal(decide({ command: "stop", declines: true, asked: 100 }, one), "send")
  assert.equal(decide({ command: "stop", declines: true, asked: 100 }, other), "ask")
  assert.equal(decide({ command: "stop", declines: true, asked: 100 }, unknown), "ask")
  assert.equal(decide({ command: "stop", declines: true }, one), "ask")
  assert.equal(decide({ command: "stop", declines: true, asked: null }, one), "ask")
  assert.equal(decide({ command: "stop", declines: true, asked: 100 }, status({})), "refuse")
  assert.equal(decide({ command: "stop", declines: true, asked: 100 }, status({ phase: "working" })), "refuse")
})

test("a click is for now, and only a stop is never too late", () => {
  const asleep = status({}), working = status({ phase: "working" }), listening = status({ phase: "listening", open: true })
  const holding = status({ phase: "holding", open: true, asked: 100 }), at = 50000
  for (const [age, fresh] of [[0, true], [P.CLICK_MS, true], [P.CLICK_MS + 1, false], [600000, false], [-1, false], [NaN, false]]) {
    const now = at + age, late = fresh ? "send" : "late"
    assert.equal(P.decide({ command: "talk", want: true, at }, asleep, now), late, `talk after ${age}`)
    assert.equal(P.decide({ command: "talk", want: false, at }, listening, now), late, `end after ${age}`)
    assert.equal(P.decide({ command: "mute", want: true, at }, listening, now), late, `mute after ${age}`)
    assert.equal(P.decide({ command: "type", at }, asleep, now), late, `type after ${age}`)
    assert.equal(P.decide({ command: "show", at }, asleep, now), late, `show after ${age}`)
    assert.equal(P.decide({ command: "stop", at }, working, now), "send", `stop after ${age}`)
    assert.equal(P.decide({ command: "stop", at }, holding, now), "ask", `stop at a question after ${age}`)
    // an old click never says no to a question: another one may have taken its place
    assert.equal(P.decide({ command: "stop", declines: true, asked: 100, at }, holding, now), fresh ? "send" : "ask", `decline after ${age}`)
    assert.equal(P.decide({ command: "stop", declines: true, at }, holding, now), "ask", `decline without id after ${age}`)
  }
  for (const at of [undefined, null, "49000", {}]) {
    assert.equal(P.decide({ command: "talk", want: true, at }, asleep, 50000), "late", String(at))
    assert.equal(P.decide({ command: "stop", declines: true, asked: 100, at }, holding, 50000), "ask", String(at))
  }
  assert.equal(P.CLICK_MS, 2000)
})

test("timing", () => {
  assert.equal(P.pollDelay(true), 1000)
  assert.equal(P.pollDelay(false), 5000)
  // after the first, second, ... try in a row that came to nothing
  assert.deepEqual([1, 2, 3, 4, 5, 6, 99].map(n => P.retryDelay(n, false)), [1000, 2000, 4000, 8000, 15000, 15000, 15000])
  assert.equal(P.retryDelay(0, false), 1000)
  assert.equal(P.retryDelay(99, true), 1000)
  assert.equal(P.isBusy(null), false)
  assert.equal(P.isBusy(P.readStatus(reply({}))), false)
  assert.equal(P.isBusy(P.readStatus(reply({ failed: true }))), true)
})

test("every state and reason has its strings", () => {
  const en = JSON.parse(fs.readFileSync(path.join(root, "i18n", "en.json"), "utf8"))
  for (const key of ["notInstalled", "notRunning", "ready", "listening", "working", "needsAnswer", "muted", "trouble"])
    assert.ok(en["tooltip." + key] && en["state." + key], key)
  for (const reason of ["notInstalled", "notRunning", "starting", "ready", "listening", "working", "needsAnswer", "muted", "failed", "setup", "noAnswer"])
    assert.ok(en["detail." + reason], reason)
  const qml = ["TerpWidget.qml", "TerpPanel.qml", "TerpClient.qml"].map(f => fs.readFileSync(path.join(root, f), "utf8")).join("\n")
  for (const [, key] of qml.matchAll(/"((?:action|notice)\.\w+)"/g)) assert.ok(en[key], key)
  for (const n of ["refused", "late", "startFailed"]) assert.ok(en["notice." + n])
})
