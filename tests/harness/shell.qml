import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Loads the real TerpWidget with Omarchy's own PluginBarApi and takes orders from
// tests/live_test.py over a socket. Not part of the plugin.
ShellRoot {
  id: root
  property var widget: null
  property string last: ""

  function report() {
    if (!widget) return
    var c = widget.client
    var now = JSON.stringify({ key: c.view.key, reason: c.view.reason, popup: widget.popupOpen, notice: c.notice, link: c.link,
                               mute: !!panel.item && panel.item.mayMute })
    if (now !== last) { last = now; ctl.write(now + "\n"); ctl.flush() }
  }

  function order(line) {
    var o = JSON.parse(line)
    if (o.press) widget.press({ left: Qt.LeftButton, middle: Qt.MiddleButton, right: Qt.RightButton }[o.press])
    if (o.act) widget.client.act(o.act, o.want, o.declines)
    if (o.start) widget.client.start()
    if (o.hidden !== undefined) bar.barHidden = o.hidden
    if (o.locked !== undefined) bar.sessionLocked = o.locked
    if (o.popup !== undefined) widget.popupOpen = o.popup
    if (o.vertical !== undefined) { bar.vertical = o.vertical; bar.position = o.vertical ? "left" : "top" }
    if (o.shot) frame.grabToImage(function(image) {
      image.saveToFile(o.shot)
      ctl.write(JSON.stringify({ shot: o.shot }) + "\n")
      ctl.flush()
    })
    if (o.quit) Qt.quit()
  }

  PluginBarApi {
    id: bar
    pluginId: "test"
    moduleName: "test"
    barSize: 26
    fontFamily: Style.font.family
    foreground: Commons.Color.foreground
    barForeground: Commons.Color.bar.text
    background: Commons.Color.bar.background
    urgent: Commons.Color.urgent
    _requestPopout: function(owner) { bar.activePopout = owner }
    _releasePopout: function(owner) { bar.activePopout = null }
  }

  FloatingWindow {
    implicitWidth: 360
    implicitHeight: 300

    // For the pictures: a strip of bar, and the popup's content on the popup's own colors.
    Rectangle {
      id: frame
      width: 340
      height: card.y + card.height + 12
      color: Qt.darker(Commons.Color.background, 1.3)

      Rectangle {
        width: bar.vertical ? bar.barSize : parent.width
        height: bar.vertical ? parent.height : bar.barSize
        color: Commons.Color.bar.background
        Item { id: host; anchors.fill: parent }
      }

      BorderSurface {
        id: card
        x: bar.vertical ? bar.barSize + 6 : 20
        y: bar.vertical ? 12 : bar.barSize + 6
        width: 300
        height: panel.item ? panel.item.implicitHeight + 32 : 0
        color: Commons.Color.popups.background
        borderSpec: Border.localOrSurfaceSpec("popups", "border", Commons.Color.popups.border, Commons.Color.popups.border, 2)
        radius: Style.cornerRadius
        Loader { id: panel; x: 16; y: 16; width: parent.width - 32 }
      }
    }

    Commons.Translations { id: words; directory: "file://" + Quickshell.env("TERP_TEST_PLUGIN") + "/i18n" }
  }

  Socket {
    id: ctl
    path: Quickshell.env("TERP_TEST_CTL")
    connected: true
    parser: SplitParser { onRead: function(line) { root.order(line) } }
  }

  Component.onCompleted: {
    var made = Qt.createComponent("file://" + Quickshell.env("TERP_TEST_PLUGIN") + "/TerpWidget.qml")
    if (made.status !== Component.Ready) { console.log("LOAD_ERROR " + made.errorString()); Qt.quit(); return }
    widget = made.createObject(host, {
      bar: bar,
      socketPath: Quickshell.env("TERP_TEST_SOCK"),
      launcherPaths: JSON.parse(Quickshell.env("TERP_TEST_LAUNCHERS"))
    })
    widget.anchors.centerIn = host
    panel.setSource("file://" + Quickshell.env("TERP_TEST_PLUGIN") + "/TerpPanel.qml", { client: widget.client, strings: words })
    panel.item.glyph = Qt.binding(function() { return widget.glyphs[widget.stateKey] })
  }

  Timer { interval: 30; repeat: true; running: true; onTriggered: root.report() }
}
