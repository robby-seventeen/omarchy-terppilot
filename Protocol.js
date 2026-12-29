// TerpPilot's socket protocol and the widget's state mapping. Plain JavaScript,
// so QML and Node (tests/) load the same file. Socket data is untrusted here.

var MAX_LINE = 65536
var MAX_LINES = 64
var PHASES = ["asleep", "opening", "listening", "working", "holding"]

// The only commands the plugin can send. A command not listed has no line.
var COMMANDS = ["status", "subscribe", "talk", "stop", "mute", "type", "show"]
var REQUESTS = {
  status: '{"cmd":"status"}\n',
  subscribe: '{"cmd":"subscribe"}\n',
  type: '{"cmd":"type"}\n',
  show: '{"cmd":"show","page":"home"}\n'
}

var RETRY_SECONDS = [1, 2, 4, 8, 15]
// A click is for now. Older than this when the status comes, it is not sent.
var CLICK_MS = 2000
// How often in a row TerpPilot may say that it is still starting.
var WARM_TRIES = 6

function isFiniteNumber(value) {
  return typeof value === "number" && isFinite(value)
}

function hasAsked(status) {
  return status.phase !== "holding" || isFiniteNumber(status.asked)
}

// Commands that change the microphone or stop a job carry the exact state they
// were decided on, and microphone commands also carry the wanted result.
// TerpPilot checks them before acting, so a state change that lands after a
// click cannot reverse it.
function action(command, intent, status) {
  if (!isObject(intent) || !isObject(status) || status.guards !== true || !hasAsked(status)) return ""
  if (command === "talk") {
    if (typeof intent.want !== "boolean" || typeof status.open !== "boolean" || status.phase === "holding") return ""
    return JSON.stringify({ cmd: "talk", want: intent.want, expect: { open: status.open, asked: null } }) + "\n"
  }
  if (command === "mute") {
    if (typeof intent.want !== "boolean" || typeof status.open !== "boolean" || typeof status.muted !== "boolean" || !status.open) return ""
    var question = status.phase === "holding" ? status.asked : null
    return JSON.stringify({ cmd: "mute", want: intent.want, expect: { open: status.open, muted: status.muted, asked: question } }) + "\n"
  }
  if (command === "stop") {
    if (status.phase === "holding") {
      if (intent.declines !== true || !isFiniteNumber(intent.asked) || !isFiniteNumber(status.asked) || intent.asked !== status.asked) return ""
      return JSON.stringify({ cmd: "stop", expect: { asked: intent.asked } }) + "\n"
    }
    if (intent.declines === true) return ""
    return JSON.stringify({ cmd: "stop", expect: { asked: null } }) + "\n"
  }
  return ""
}

function request(command, intent, status) {
  if (COMMANDS.indexOf(command) < 0) return ""
  if (command === "talk" || command === "mute" || command === "stop") return action(command, intent, status)
  return Object.prototype.hasOwnProperty.call(REQUESTS, command) ? REQUESTS[command] : ""
}

// Adds a chunk to what was kept and returns the whole lines in it.
function feed(kept, chunk) {
  var parts = (kept + chunk).split("\n")
  var rest = parts.pop()
  var overflow = rest.length > MAX_LINE || parts.length > MAX_LINES
  for (var i = 0; i < parts.length && !overflow; i++) overflow = parts[i].length > MAX_LINE
  return overflow ? { lines: [], rest: "", overflow: true } : { lines: parts, rest: rest, overflow: false }
}

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value)
}

function parse(line) {
  if (typeof line !== "string" || line.length > MAX_LINE) return null
  try {
    var value = JSON.parse(line)
    return isObject(value) ? value : null
  } catch (e) {
    return null
  }
}

// One state object reduced to checked values, or null. No text from the socket
// gets past this point: `phase` is one of PHASES and the rest are booleans.
function readState(state) {
  if (!isObject(state)) return null
  var at = PHASES.indexOf(state.phase)
  if (at < 0) return null
  var flags = ["open", "muted", "failed", "ready"]
  for (var i = 0; i < flags.length; i++) if (typeof state[flags[i]] !== "boolean") return null
  return {
    phase: PHASES[at],
    open: state.open,
    muted: state.muted,
    failed: state.failed,
    ready: state.ready,
    asked: PHASES[at] === "holding" && isFiniteNumber(state.asked) ? state.asked : null
  }
}

// A status reply, or the first line of a subscribe stream, reduced to checked
// values, or null.
function readStatus(line) {
  var reply = parse(line)
  if (!reply || reply.ok !== true || !isObject(reply.state)) return null
  var status = readState(reply.state)
  if (!status) return null
  status.window = isObject(reply.parts) && reply.parts.window === "yes"
  status.guards = reply.guards === true
  return status
}

// A subscribe stream's state event: the state replaces the last one, and
// `window` is kept when `parts` is absent. Null when the line is not valid.
function readEvent(line, prev) {
  var reply = parse(line)
  if (!reply || reply.event !== "state") return null
  var status = readState(reply.state)
  if (!status) return null
  status.window = Object.prototype.hasOwnProperty.call(reply, "parts")
    ? isObject(reply.parts) && reply.parts.window === "yes"
    : !!(prev && prev.window)
  status.guards = Object.prototype.hasOwnProperty.call(reply, "guards")
    ? reply.guards === true
    : !!(prev && prev.guards)
  return status
}

// true or false as TerpPilot answered a command, null when that was no answer.
function readAck(line) {
  var reply = parse(line)
  return reply && typeof reply.ok === "boolean" ? reply.ok : null
}

// What the bar shows. `link` is "up", "down" or "bad" (it answers wrongly or not at all).
function view(link, status, installed, starting) {
  if (link === "bad") return { key: "trouble", reason: "noAnswer" }
  if (link !== "up" || !status) {
    if (starting) return { key: "notRunning", reason: "starting" }
    return installed ? { key: "notRunning", reason: "notRunning" } : { key: "notInstalled", reason: "notInstalled" }
  }
  if (status.phase === "holding") return { key: "needsAnswer", reason: "needsAnswer" }
  if (status.phase === "working") return { key: "working", reason: "working" }
  if (status.failed) return { key: "trouble", reason: "failed" }
  if (!status.ready) return { key: "trouble", reason: "setup" }
  if (status.muted) return { key: "muted", reason: "muted" }
  if (status.phase === "listening" || status.phase === "opening") return { key: "listening", reason: "listening" }
  return { key: "ready", reason: "ready" }
}

// Whether a click still makes sense for the status just read: "send", "skip"
// (it is already so), "ask" (a question is open), "late" (the click is old) or
// "refuse". `talk` and `mute` only toggle, so the click says what it wanted to
// end up with. `intent.at` and `now` are in milliseconds.
function decide(intent, status, now) {
  var age = typeof intent.at === "number" ? now - intent.at : NaN
  var fresh = age >= 0 && age <= CLICK_MS
  var asking = status.phase === "holding"
  if ((intent.command === "talk" || intent.command === "mute" || intent.command === "stop") && status.guards !== true) return "refuse"
  if (intent.command === "stop") {
    if (asking) {
      if (intent.declines !== true || !fresh) return "ask"
      // The click answered one question; another may have taken its place since.
      if (!isFiniteNumber(intent.asked) || !isFiniteNumber(status.asked) || intent.asked !== status.asked) return "ask"
      return "send"
    }
    if (intent.declines === true) return "refuse"
    return "send"
  }
  if (!fresh) return "late"
  switch (intent.command) {
  case "talk":
    if (typeof intent.want !== "boolean") return "refuse"
    if (asking) return "ask"
    return status.open === intent.want ? "skip" : "send"
  case "mute":
    if (typeof intent.want !== "boolean") return "refuse"
    if (!status.open || status.muted === intent.want) return "skip"
    if (asking && !isFiniteNumber(status.asked)) return "ask"
    // Hearing again while a question is open could let a stray "yes" through, as with talk.
    return asking && !intent.want ? "ask" : "send"
  case "type":
  case "show":
    return status.window ? "send" : "refuse"
  }
  return "refuse"
}

function isBusy(status) {
  return !!status && (status.phase !== "asleep" || status.open || status.failed)
}

function pollDelay(active) {
  return active ? 1000 : 5000
}

// `failures`: how many tries in a row came to nothing. The wait after the first is the shortest.
function retryDelay(failures, eager) {
  if (eager) return 1000
  return RETRY_SECONDS[Math.max(0, Math.min(failures - 1, RETRY_SECONDS.length - 1))] * 1000
}

if (typeof module !== "undefined") {
  module.exports = {
    MAX_LINE: MAX_LINE, MAX_LINES: MAX_LINES, PHASES: PHASES, COMMANDS: COMMANDS, REQUESTS: REQUESTS, CLICK_MS: CLICK_MS, WARM_TRIES: WARM_TRIES,
    request: request, feed: feed, readStatus: readStatus, readEvent: readEvent, readAck: readAck, view: view,
    decide: decide, isBusy: isBusy, pollDelay: pollDelay, retryDelay: retryDelay
  }
}
