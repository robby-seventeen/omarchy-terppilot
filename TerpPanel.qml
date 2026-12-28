pragma ComponentBehavior: Bound

import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// What the popup shows. All text comes from i18n/, none from TerpPilot.
Column {
  id: root

  property var client: null
  property var strings: null
  property string glyph: ""

  readonly property string guide: "https://github.com/OnlyTerp/TerpPilot/tree/next/linux#install"
  readonly property var view: client ? client.view : ({ key: "notRunning", reason: "notRunning" })
  readonly property var status: client && client.connected ? client.status : null
  readonly property bool asking: view.key === "needsAnswer"
  // Like Talk: nothing that makes TerpPilot hear again while a question is open.
  readonly property bool mayMute: !!status && status.open && !(asking && status.muted)
  readonly property color ink: Commons.Color.popups.text

  // The click hands over to another window.
  signal done()

  spacing: Style.space(10)

  component PlainText: Text {
    textFormat: Text.PlainText
    color: root.ink
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    wrapMode: Text.Wrap
  }

  component Action: Button {
    id: action
    bordered: true
    foreground: root.ink
    opacity: action.enabled ? 1 : 0.45
  }

  Row {
    width: parent.width
    spacing: Style.space(10)

    PlainText {
      id: mark
      anchors.verticalCenter: parent.verticalCenter
      text: root.glyph
      color: root.asking ? Commons.Color.urgent : root.ink
      font.pixelSize: Style.font.display
    }

    Column {
      width: parent.width - mark.width - parent.spacing
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(2)

      PlainText {
        width: parent.width
        text: root.strings.t("state." + root.view.key)
        color: root.asking ? Commons.Color.urgent : root.ink
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      PlainText {
        width: parent.width
        text: root.strings.t("detail." + root.view.reason)
      }
    }
  }

  PlainText {
    width: parent.width
    visible: !!root.client && root.client.notice !== ""
    text: visible ? root.strings.t("notice." + root.client.notice) : ""
  }

  Grid {
    id: actions
    width: parent.width
    visible: root.status !== null
    columns: 2
    spacing: Style.space(6)
    readonly property real cell: Math.floor((width - spacing) / 2)

    Action {
      width: actions.cell
      text: root.strings.t(root.status && root.status.open ? "action.endTalk" : "action.talk")
      enabled: !root.asking
      onClicked: root.client.act("talk", !root.status.open)
    }
    Action {
      width: actions.cell
      text: root.strings.t(root.asking ? "action.stopAndDecline" : "action.stop")
      onClicked: root.client.act("stop", undefined, root.asking)
    }
    Action {
      width: actions.cell
      text: root.strings.t(root.status && root.status.muted ? "action.unmute" : "action.mute")
      enabled: root.mayMute
      onClicked: root.client.act("mute", !root.status.muted)
    }
    Action {
      width: actions.cell
      text: root.strings.t("action.type")
      enabled: !!root.status && root.status.window
      onClicked: {
        root.client.act("type")
        root.done()
      }
    }
  }

  Action {
    width: parent.width
    visible: root.status !== null
    text: root.strings.t("action.show")
    enabled: !!root.status && root.status.window
    onClicked: {
      root.client.act("show")
      root.done()
    }
  }

  Action {
    width: parent.width
    visible: root.view.key === "notRunning"
    text: root.strings.t("action.start")
    enabled: root.view.reason !== "starting"
    onClicked: root.client.start()
  }

  Action {
    width: parent.width
    visible: root.view.key === "notInstalled"
    text: root.strings.t("action.guide")
    onClicked: {
      Qt.openUrlExternally(root.guide)
      root.done()
    }
  }

  PlainText {
    width: parent.width
    visible: root.view.key === "notInstalled"
    text: root.guide
    font.pixelSize: Style.font.caption
    wrapMode: Text.WrapAnywhere
  }
}
