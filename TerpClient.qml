pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import "Protocol.js" as Protocol

// One persistent connection to TerpPilot. Requests go out one at a time, and
// every click is decided against the newest state before it is sent.
Item {
  id: root
  visible: false

  property string socketPath: ""
  property var launcherPaths: []
  property bool paused: false
  // Somebody is looking at the popup, so keep up with every change.
  property bool watching: false

  readonly property var view: Protocol.view(link, status, launcher !== "", starting || warming)
  readonly property bool connected: link === "up" && status !== null
  readonly property string launcher: firstLauncher.found ? firstLauncher.target : secondLauncher.found ? secondLauncher.target : ""
  // TerpPilot is there, and says that it is still starting.
  readonly property bool warming: refusals > 0 && link !== "bad"

  property string link: "down"
  property var status: null
  property bool starting: false
  // "", "refused", "late" or "startFailed"
  property string notice: ""
  // TerpPilot accepted the subscribe stream on the current connection.
  property bool live: false
  // This TerpPilot answered subscribe with a no. Poll status until it restarts.
  property bool subscribeDenied: false

  property string kept: ""
  property string waiting: ""
  property string cmdKept: ""
  property string cmdWaiting: ""
  property bool cmdSettling: false
  property bool cmdSettleFrom: false
  property string cmdSettleField: ""
  property var intents: []
  property int failures: 0
  property int refusals: 0
  property double activeUntil: 0
  property bool hungUp: false
  property bool complete: false

  // A question is open, so the click was not sent.
  signal questionOpen()
  // A notice needs to be seen, so the popup can open.
  signal noticeRaised()

  function act(command, want, declines) {
    if (!connected || intents.length >= 4) return
    notice = ""
    intents = intents.concat([{ command: command, want: want, declines: declines === true, asked: declines === true && status ? status.asked : null, at: Date.now() }])
    activeUntil = Date.now() + 10000
    if (live) cmdTurn()
    else poll()
  }

  function start() {
    if (launcher === "" || connected || starting || warming) return
    notice = ""
    starting = true
    failures = 0
    startTimer.restart()
    // An argument list, so no shell reads it. The shell's own allocator setting is not for other programs.
    Quickshell.execDetached({ command: [launcher, "--quiet"], environment: { MALLOC_CONF: null } })
    schedule()
  }

  // Look again now rather than at the next turn.
  function refresh() {
    if (paused || !complete) return
    if (live) cmdTurn()
    else if (socket.connected) poll()
    else attempt()
  }

  function attempt() {
    if (paused || socket.connected) return
    probe(firstLauncher, "-f", launcherPaths[0] || "")
    probe(secondLauncher, "-f", launcherPaths[1] || "")
    // Quickshell logs a warning for each failed connection, so look for the socket first.
    if (socketPath !== "") probe(socketProbe, "-S", socketPath)
    else down()
  }

  function probe(proc, flag, path) {
    if (path === "") { proc.found = false; return }
    if (proc.running) return
    proc.target = path
    proc.settled = false
    proc.command = ["/usr/bin/test", flag, path]
    proc.running = true
  }

  function poll() {
    if (waiting === "" && socket.connected) send("status")
  }

  // Ask for the live stream first. A TerpPilot before it knows subscribe
  // answers a plain no, and the same connection goes on carrying status polls.
  function subscribe() {
    if (!socket.connected || live || waiting !== "") return
    send("subscribe")
  }

  function send(command, intent, status) {
    var line = Protocol.request(command, intent, status)
    if (line === "") return false
    waiting = command
    replyTimer.restart()
    socket.write(line)
    socket.flush()
    return true
  }

  // While subscribed, commands take a second connection because the stream is read-only.
  function sendCmd(command, line) {
    if (line === "") return false
    cmdWaiting = command
    cmdTimer.restart()
    cmdSocket.write(line)
    cmdSocket.flush()
    return true
  }

  function cmdTurn() {
    if (!live || cmdWaiting !== "" || intents.length === 0) return
    if (!status) return
    while (intents.length > 0) {
      if (cmdWaiting !== "") return
      const intent = intents[0]
      // The stream (or the timer) says when a toggle's result is in.
      if (cmdSettling && (intent.command === "talk" || intent.command === "mute")) return
      const what = Protocol.decide(intent, status, Date.now())
      if (what === "send") {
        const line = Protocol.request(intent.command, intent, status)
        if (line === "") {
          intents = intents.slice(1)
          notice = "refused"
          continue
        }
        if (!cmdSocket.connected) {
          cmdSocket.path = socketPath
          cmdSocket.connected = true
          return
        }
        intents = intents.slice(1)
        // Commands answer before they are done. A toggle flips this field, so
        // the stream (or the timer) says when the next click is safe to decide.
        if (intent.command === "talk" || intent.command === "mute") {
          cmdSettleField = intent.command === "talk" ? "open" : "muted"
          cmdSettleFrom = status[cmdSettleField]
        }
        sendCmd(intent.command, line)
        return
      }
      intents = intents.slice(1)
      if (what === "refuse") notice = "refused"
      if (what === "late") notice = "late"
      if (what === "ask") questionOpen()
    }
  }

  function cmdReceive(chunk) {
    var got = Protocol.feed(cmdKept, chunk)
    cmdKept = got.rest
    if (got.overflow) {
      cmdFail()
      return
    }
    for (var i = 0; i < got.lines.length; i++) {
      if (cmdWaiting === "") {
        cmdFail()
        return
      }
      if (!cmdAnswer(got.lines[i])) return
    }
  }

  function cmdAnswer(line) {
    var asked = cmdWaiting
    cmdWaiting = ""
    cmdTimer.stop()
    const ok = Protocol.readAck(line)
    if (ok === null) {
      cmdFail()
      return false
    }
    if (!ok) notice = "refused"
    if (ok && (asked === "talk" || asked === "mute") && status && status[cmdSettleField] === cmdSettleFrom) {
      cmdSettling = true
      cmdSettleTimer.restart()
      return true
    }
    cmdTurn()
    return true
  }

  function cmdFail() {
    cmdKept = ""
    cmdWaiting = ""
    cmdTimer.stop()
    cmdSettling = false
    cmdSettleTimer.stop()
    if (live) {
      fail()
      return
    }
    intents = []
    if (cmdSocket.connected) cmdSocket.connected = false
  }

  function onCmdConnection(on) {
    if (!on) {
      var had = live && (cmdWaiting !== "" || intents.length > 0)
      cmdKept = ""
      cmdWaiting = ""
      cmdTimer.stop()
      cmdSettling = false
      cmdSettleTimer.stop()
      if (had) {
        fail()
        return
      }
      intents = []
      return
    }
    cmdKept = ""
    cmdWaiting = ""
    cmdTurn()
  }

  function leaveLive() {
    live = false
    cmdKept = ""
    cmdWaiting = ""
    cmdTimer.stop()
    cmdSettling = false
    cmdSettleTimer.stop()
    if (cmdSocket.connected) cmdSocket.connected = false
  }

  function applyStatus(next) {
    status = next
    link = "up"
    failures = 0
    refusals = 0
    starting = false
    startTimer.stop()
    if (notice === "startFailed") notice = ""
    if (Protocol.isBusy(next)) activeUntil = Date.now() + 10000
  }

  function schedule(delay) {
    if (paused || live) {
      tick.stop()
      return
    }
    var active = watching || Protocol.isBusy(status) || Date.now() < activeUntil
    tick.interval = delay !== undefined ? delay
      : socket.connected ? Protocol.pollDelay(active)
      : Protocol.retryDelay(failures, starting || (watching && link !== "bad"))
    tick.restart()
  }

  function forget() {
    kept = ""
    waiting = ""
    intents = []
    status = null
    replyTimer.stop()
  }

  // There is no connection.
  function down() {
    var wasUp = link === "up"
    forget()
    leaveLive()
    link = "down"
    refusals = 0
    failures++
    if (wasUp) subscribeDenied = false
    schedule()
  }

  // It answers wrongly or not at all: hang up and try again later.
  function fail() {
    forget()
    leaveLive()
    link = "bad"
    failures++
    hungUp = socket.connected
    socket.connected = false
    schedule()
  }

  // TerpPilot answered, but is not ready yet. False once that has gone on for too long.
  function warm() {
    refusals++
    if (refusals > Protocol.WARM_TRIES) return false
    status = null
    intents = []
    link = "down"
    starting = false
    startTimer.stop()
    schedule(1000)
    return true
  }

  function receive(chunk) {
    var got = Protocol.feed(kept, chunk)
    kept = got.rest
    if (got.overflow) {
      fail()
      return
    }
    for (let i = 0; i < got.lines.length; i++) {
      if (waiting === "") {
        // While subscribed, state changes arrive without a request.
        if (!live) {
          fail()
          return
        }
        if (!liveEvent(got.lines[i])) return
      } else if (!answer(got.lines[i])) return
    }
    if (live) cmdTurn()
  }

  function liveEvent(line) {
    var next = Protocol.readEvent(line, status)
    if (!next) {
      fail()
      return false
    }
    applyStatus(next)
    if (cmdSettling && status[cmdSettleField] !== cmdSettleFrom) {
      cmdSettling = false
      cmdSettleTimer.stop()
    }
    return true
  }

  function answer(line) {
    var asked = waiting
    waiting = ""
    replyTimer.stop()
    if (asked === "subscribe") {
      var snapshot = Protocol.readStatus(line)
      if (snapshot) {
        live = true
        applyStatus(snapshot)
        return true
      }
      // A TerpPilot before the subscribe stream says no and keeps the connection.
      // A server that refuses while starting closes the connection and is polled
      // from the next one on, until it restarts.
      if (Protocol.readAck(line) === false) {
        subscribeDenied = true
        if (starting) startTimer.restart()
        poll()
        return true
      }
      fail()
      return false
    }
    if (asked !== "status") {
      const ok = Protocol.readAck(line)
      if (ok === null) {
        fail()
        return false
      }
      if (!ok) notice = "refused"
      // TerpPilot answers before it has done it.
      schedule(200)
      return true
    }
    var next = Protocol.readStatus(line)
    if (!next) {
      // A plain no to a status is what TerpPilot says while it is still starting.
      if (Protocol.readAck(line) === false && warm()) return true
      fail()
      return false
    }
    applyStatus(next)
    if (intents.length > 0) {
      const intent = intents[0]
      intents = intents.slice(1)
      const what = Protocol.decide(intent, next, Date.now())
      if (what === "send") {
        if (send(intent.command, intent, next)) return true
        notice = "refused"
      } else if (what === "refuse") notice = "refused"
      else if (what === "late") notice = "late"
      else if (what === "ask") questionOpen()
    }
    schedule(intents.length > 0 ? 0 : undefined)
    return true
  }

  onPausedChanged: {
    if (paused) {
      tick.stop()
      // A click is for now, not for when the bar is back.
      intents = []
    } else {
      refresh()
    }
  }
  onWatchingChanged: {
    if (watching) refresh()
    else notice = ""
  }
  // A notice is about the click before it, so it does not wait for a later look.
  onNoticeChanged: {
    if (notice !== "") {
      noticeTimer.restart()
      noticeRaised()
    } else {
      noticeTimer.stop()
    }
  }
  onSocketPathChanged: if (complete) {
    leaveLive()
    subscribeDenied = false
    socket.connected = false
    failures = 0
    schedule(0)
  }
  Component.onCompleted: {
    complete = true
    schedule(0)
  }

  Timer {
    id: tick
    onTriggered: {
      root.refresh()
      // refresh() may find a request still under way; its answer sets the next turn.
    }
  }

  // TerpPilot itself may hold an answer back for 10 seconds while it starts.
  Timer {
    id: replyTimer
    interval: 12000
    onTriggered: root.fail()
  }

  Timer {
    id: startTimer
    interval: 20000
    onTriggered: {
      root.starting = false
      root.notice = "startFailed"
    }
  }

  Timer {
    id: noticeTimer
    interval: 10000
    onTriggered: root.notice = ""
  }

  Timer {
    id: cmdTimer
    interval: 12000
    onTriggered: root.cmdFail()
  }

  Timer {
    id: cmdSettleTimer
    interval: 1000
    onTriggered: {
      if (root.status && root.cmdSettleField !== "" && root.status[root.cmdSettleField] === root.cmdSettleFrom) {
        let dropped = false
        root.intents = root.intents.filter(function(intent) {
          if (intent.command !== "talk" && intent.command !== "mute") return true
          dropped = true
          return false
        })
        if (dropped) root.notice = "late"
      }
      root.cmdSettling = false
      root.cmdTurn()
    }
  }

  Process {
    id: firstLauncher
    property string target: ""
    property bool found: false
    property bool settled: true
    onExited: function(code) {
      settled = true
      if (target !== (root.launcherPaths[0] || "")) { found = false; root.attempt(); return }
      found = code === 0
    }
    onRunningChanged: if (!running && !settled) { settled = true; found = false }
  }

  Process {
    id: secondLauncher
    property string target: ""
    property bool found: false
    property bool settled: true
    onExited: function(code) {
      settled = true
      if (target !== (root.launcherPaths[1] || "")) { found = false; root.attempt(); return }
      found = code === 0
    }
    onRunningChanged: if (!running && !settled) { settled = true; found = false }
  }

  Process {
    id: socketProbe
    property string target: ""
    property bool settled: true
    onExited: function(code) {
      settled = true
      if (root.paused || socket.connected) return
      if (target !== root.socketPath) { root.attempt(); return }
      if (code !== 0) { root.down(); return }
      socket.path = root.socketPath
      socket.connected = true
    }
    onRunningChanged: if (!running && !settled) { settled = true; root.down() }
  }

  Socket {
    id: socket
    // Chunks as they come: a parser that waits for a newline has no limit.
    parser: SplitParser {
      splitMarker: ""
      onRead: function(chunk) { if (root.link !== "bad" || root.waiting !== "") root.receive(chunk) }
    }
    onConnectionStateChanged: {
      root.kept = ""
      root.waiting = ""
      if (connected) {
        root.hungUp = false
        if (root.subscribeDenied) root.poll()
        else root.subscribe()
        return
      }
      // fail() hung up itself, and has said when to look again.
      if (root.hungUp) {
        root.hungUp = false
        return
      }
      // TerpPilot went away. The waits start over only if it had been answering well.
      if (root.link === "up") root.failures = 0
      root.down()
    }
    // While connected, the disconnect that follows is what counts.
    onError: if (!connected) root.down()
  }

  Socket {
    id: cmdSocket
    parser: SplitParser {
      splitMarker: ""
      onRead: function(chunk) { if (root.live) root.cmdReceive(chunk) }
    }
    onConnectionStateChanged: root.onCmdConnection(connected)
    onError: if (!connected) root.onCmdConnection(false)
  }
}
