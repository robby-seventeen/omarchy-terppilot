pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.robby-seventeen.terppilot"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property bool acceptsUnderFullscreen: true
  readonly property string home: Quickshell.env("HOME") || ""
  readonly property string runtime: Quickshell.env("TERPPILOT_HOME") || Quickshell.env("XDG_RUNTIME_DIR") || ""

  property string socketPath: runtime !== "" ? runtime + "/terppilot/terppilot.sock" : ""
  property var launcherPaths: [home + "/.local/bin/terppilot", "/usr/bin/terppilot"]
  property bool popupOpen: false
  property bool popupUsed: false

  readonly property alias client: terp
  readonly property string stateKey: terp.view.key
  readonly property var glyphs: ({
    notInstalled: "\u{F0120}",
    notRunning: "\u{F0ED4}",
    ready: "\u{F05CB}",
    listening: "\u{F07C5}",
    muted: "\u{F0A45}",
    working: "\u{F1460}",
    needsAnswer: "\u{F1738}",
    trouble: "\u{F05D6}"
  })

  onPopupOpenChanged: if (popupOpen) popupUsed = true
  Component.onCompleted: if (popupOpen) popupUsed = true

  function close() {
    popupOpen = false
  }

  function openPopup() {
    popupOpen = true
  }

  function press(mouseButton) {
    if (mouseButton === Qt.LeftButton) {
      popupOpen = !popupOpen
    } else if (mouseButton === Qt.MiddleButton) {
      if (terp.connected) terp.act("talk", !terp.status.open)
      else openPopup()
    } else if (mouseButton === Qt.RightButton) {
      terp.act("stop")
    }
  }

  Commons.Translations {
    id: catalog
    directory: Qt.resolvedUrl("i18n")
  }

  TerpClient {
    id: terp
    socketPath: root.socketPath
    launcherPaths: root.launcherPaths
    watching: root.popupOpen
    paused: root.underFullscreen || (!!root.bar && (root.bar.barHidden === true || root.bar.sessionLocked === true))
    // Stop would answer the question with a no, so the popup says so first.
    onQuestionOpen: root.openPopup()
    onNoticeRaised: root.openPopup()
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.glyphs[root.stateKey]
    active: root.stateKey === "needsAnswer"
    dimmed: root.stateKey === "notRunning" || root.stateKey === "notInstalled"
    tooltipText: catalog.t("tooltip." + root.stateKey)
    onPressed: function(mouseButton) { root.press(mouseButton) }
  }

  // Made on first use and then kept, so that it can fade out.
  Loader {
    id: popupLoader
    active: root.popupUsed && root.bar !== null
    sourceComponent: PopupCard {
      id: popup
      anchorItem: root
      bar: root.bar
      owner: root
      open: root.popupOpen
      contentWidth: popup.fittedContentWidth(Style.space(300))
      contentHeight: popup.fittedContentHeight(panel.implicitHeight)

      TerpPanel {
        id: panel
        width: parent.width
        client: terp
        strings: catalog
        glyph: root.glyphs[root.stateKey]
        onDone: root.close()
      }
    }
  }
}
