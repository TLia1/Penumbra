import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland

// Volume / microphone / brightness feedback, floating above the bottom edge; Caps Lock and the
// keyboard layout show as text in the same pill.
PanelWindow {
    id: root
    screen: Ui.screen
    readonly property bool atTop: Settings.osdPosition === "top"
    // With the island bar it hangs from the top edge like the bar; otherwise it is a pill of
    // glass of its own, at the top just below the bar, where the panels open.
    readonly property bool docked: atTop && Settings.barStyle === "island"
    anchors.bottom: !atTop
    anchors.top: atTop
    // Room around the pill for its shadow.
    readonly property int shadowRoom: 16
    margins.bottom: atTop ? 0 : 80 - shadowRoom
    margins.top: atTop && !docked
        ? Theme.barHeight + 10 + (Settings.barStyle === "floating" ? Theme.gap : 0) - shadowRoom : 0
    exclusionMode: ExclusionMode.Ignore
    implicitWidth: 300 + 2 * shadowRoom
    implicitHeight: 58 + 2 * shadowRoom
    IslandSurface {
        x: root.shadowRoom; y: 0
        width: parent.width - 2 * root.shadowRoom; height: parent.height - root.shadowRoom
        visible: root.docked
        opacity: pill.opacity
    }
    visible: Ui.osdVisible || pill.opacity > 0
    color: "transparent"
    mask: Region {}
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "penumbra-osd"

    readonly property bool textOnly: Ui.osdKind === "capslock" || Ui.osdKind === "layout"
    readonly property string glyph: {
        if (Ui.osdKind === "capslock")
            return Ui.osdMuted ? "󰘲" : "󰪛";
        if (Ui.osdKind === "layout")
            return "󰌌";
        if (Ui.osdKind === "brightness")
            return Ui.osdValue > 66 ? "󰃠" : Ui.osdValue > 33 ? "󰃟" : "󰃞";
        if (Ui.osdKind === "microphone")
            return Ui.osdMuted ? "󰍭" : "󰍬";
        return Ui.osdMuted ? "󰝟" : Ui.osdValue > 60 ? "󰕾" : Ui.osdValue > 25 ? "󰖀" : "󰕿";
    }

    // Docked, the island is the surface: no pill outline, rim light or shadow of a different shape.
    Shadow { target: pill; visible: !root.docked }
    Rectangle {
        id: pill
        anchors { fill: parent; margins: root.shadowRoom }
        radius: Theme.corner(height / 2)
        color: root.docked ? "transparent" : Theme.glassStrong
        border.color: root.docked ? "transparent" : Theme.rim
        opacity: Ui.osdVisible ? 1 : 0
        scale: Ui.osdVisible ? 1 : 0.92
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutBack } }

        Sheen { visible: !root.docked }
        GlassEdge { radius: pill.radius; strength: root.docked ? 0 : 0.22 }

        RowLayout {
            anchors { fill: parent; leftMargin: 20; rightMargin: 20 }
            spacing: 14
            Glyph {
                text: root.glyph
                size: 19
                color: Ui.osdMuted ? Theme.dim : Theme.accentBright
                Layout.preferredWidth: 22
            }
            Label {
                Layout.fillWidth: true
                visible: root.textOnly
                text: Ui.osdText
                font.pixelSize: Theme.textMedium
                font.weight: Font.DemiBold
                color: Ui.osdMuted ? Theme.textSoft : Theme.text
            }
            Rectangle {
                Layout.fillWidth: true
                visible: !root.textOnly
                implicitHeight: 8
                radius: Theme.corner(4)
                color: Theme.raised
                Rectangle {
                    readonly property int maximum: Ui.osdKind === "volume" ? Settings.maxOutputVolume : 100
                    width: parent.width * (Ui.osdMuted ? 0 : Math.min(1, Ui.osdValue / maximum))
                    height: parent.height
                    radius: Theme.corner(4)
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: Theme.accentDeep }
                        GradientStop { position: 1; color: Theme.accent }
                    }
                    Behavior on width { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
                }
            }
            Label {
                Layout.preferredWidth: 38
                visible: !root.textOnly
                horizontalAlignment: Text.AlignRight
                text: Ui.osdMuted ? "Muted" : Ui.osdValue + "%"
                font.pixelSize: Theme.textSmall
                color: Theme.textSoft
            }
        }
    }
}
