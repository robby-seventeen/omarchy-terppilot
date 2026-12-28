import QtQuick
import Quickshell
import Quickshell.Io

// Windowless test of one persistent Socket. Sends only {"cmd":"status"}.
ShellRoot {
  id: root
  readonly property int cap: 65536
  property string pending: ""
  property int replies: 0
  property int connects: 0
  property string last: ""

  function note(text) { console.log("PROBE " + new Date().toISOString().slice(11, 23) + " " + text) }

  function take(line) {
    var reply
    try { reply = JSON.parse(line) } catch (e) { note("bad json"); return }
    replies++
    var s = reply.state || {}
    var now = "pid=" + reply.pid + " phase=" + s.phase + " mood=" + s.mood + " ready=" + s.ready
      + " questionBlank=" + (s.question === "") + " window=" + (reply.parts || {}).window
    if (now !== last) { last = now; note("state " + now) }
  }

  Socket {
    id: link
    path: Quickshell.env("XDG_RUNTIME_DIR") + "/terppilot/terppilot.sock"
    parser: SplitParser {
      splitMarker: ""
      onRead: function(chunk) {
        root.pending += chunk
        var at
        while ((at = root.pending.indexOf("\n")) >= 0) {
          var line = root.pending.slice(0, at)
          root.pending = root.pending.slice(at + 1)
          root.take(line)
        }
        if (root.pending.length > root.cap) { root.pending = ""; link.connected = false }
      }
    }
    onConnectionStateChanged: {
      root.pending = ""
      if (connected) root.connects++
      root.note((connected ? "connected" : "disconnected") + " connects=" + root.connects + " replies=" + root.replies)
    }
    onError: function(e) { root.note("error " + e) }
  }

  Timer {
    interval: 500; running: true; repeat: true; triggeredOnStart: true
    onTriggered: {
      if (link.connected) { link.write('{"cmd":"status"}\n'); link.flush() }
      else link.connected = true
    }
  }
}
