import QtQuick
import Quickshell
import Quickshell.Wayland

// A glass sheet that grows from its bar capsule and closes on Escape or a click outside.
PanelWindow {
    id: panel

    property bool open: false
    property string originKey: ""
    // Screen-local bar coordinates also work for keyboard/IPC opens. Clamp to the sheet when
    // a capsule lies outside it; without a bar (startup), grow from its nearest upper corner.
    readonly property real originX: Math.max(0, Math.min(sheetWidth,
        (Ui.panelOrigins[screen?.name]?.[originKey] ?? (anchors.right ? screen?.width ?? sheetWidth : 0))
        - (anchors.right ? (screen?.width ?? implicitWidth) - margins.right - implicitWidth : margins.left)
        - shadowRoom))
    readonly property real attachedLeft: Math.max(Theme.edge, Math.min((screen?.width ?? 1920) - sheetWidth - Theme.edge,
        (Ui.panelOrigins[screen?.name]?.[originKey] ?? (screen?.width ?? 1920) / 2) - sheetWidth / 2))
    readonly property real edgeMargin: Settings.barStyle === "island"
        ? (anchors.right ? (screen?.width ?? 1920) - attachedLeft - sheetWidth : attachedLeft) : Theme.edge
    property real expansion: open ? 1 : 0
    Behavior on expansion {
        enabled: !Theme.reducedMotion
        SpringAnimation { spring: 4.5; damping: 0.82; epsilon: 0.001 }
    }
    property int preferredSheetWidth: 400
    readonly property int sheetWidth: Math.max(1, Math.min(preferredSheetWidth, (screen?.width ?? 1920) - 2 * Theme.edge))
    default property alias content: sheet.data
    property alias sheet: sheet
    // Items that see key presses before the sheet does (which closes on Escape).
    property list<Item> keyTargets
    // False while a dialog of the panel's own is up (a folder chooser), so clicking it doesn't
    // close the panel.
    property bool grabFocus: true
    onOpenChanged: if (open) Ui.panelGrabFocus = grabFocus
    onGrabFocusChanged: if (open) Ui.panelGrabFocus = grabFocus
    signal dismissed()

    // Room around the sheet for its shadow; panels anchor with Theme.edge - shadowRoom, so the
    // sheet itself still sits Theme.edge from the screen's edge.
    readonly property int shadowRoom: Theme.edge

    screen: Ui.screen
    visible: open || sheet.opacity > 0
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    implicitWidth: sheetWidth + 2 * shadowRoom
    // A fixed-height surface; only the sheet takes input, so it can grow and shrink smoothly.
    implicitHeight: (screen?.height ?? 1080) - margins.top - Theme.edge
    mask: Region { item: inputBounds }
    margins.top: Theme.barHeight + 10 + (Settings.barStyle === "floating" ? Theme.gap : 0) - shadowRoom
    WlrLayershell.layer: (Wm.monitorFor(screen)?.activeWorkspace?.hasFullscreen ?? false)
        ? WlrLayer.Overlay : WlrLayer.Top
    WlrLayershell.namespace: "penumbra-panel"
    WlrLayershell.keyboardFocus: open && grabFocus
        ? WlrKeyboardFocus.Exclusive
        : WlrKeyboardFocus.None

    // Outside the scale transform so the Wayland input mask covers the full sheet from the first frame.
    Item {
        id: inputBounds
        x: panel.shadowRoom
        y: panel.shadowRoom
        width: panel.open ? panel.sheetWidth : 0
        height: sheet.height
    }

    // The material, rim and shadow share one transform, so their edges never separate.
    Item {
        id: surface
        x: panel.shadowRoom
        y: panel.shadowRoom
        width: panel.sheetWidth
        height: sheet.height
        transform: Scale {
            origin.x: panel.originX
            origin.y: -Theme.gap - Theme.barHeight / 2
            xScale: 0.86 + 0.14 * panel.expansion
            yScale: xScale
        }

        Rectangle {
            visible: Settings.barStyle !== "floating"
            x: Math.max(0, Math.min(parent.width - width, panel.originX - width / 2))
            y: -12
            width: Math.min(parent.width, 100)
            height: 24
            color: Theme.panel
            opacity: sheet.opacity
        }
        Shadow { target: sheet }
        Rectangle {
            id: sheet
            width: panel.sheetWidth
            // Content sits at x/y = 18; keep the same padding below it.
            implicitHeight: childrenRect.y + childrenRect.height + Theme.padding
            height: implicitHeight
            clip: true
            radius: Theme.corner(Theme.barHeight / 2 + (22 - Theme.barHeight / 2) * panel.expansion)
            color: Theme.panel
            // Lit from above like the capsule it grows from; a gradient fill rather than a child,
            // which would count toward the content's height. Attached to the bar (the tab above),
            // the sheet stays plain so the two meet without a seam.
            gradient: Gradient {
                GradientStop { position: 0; color: Settings.barStyle === "floating" ? Theme.sheened(Theme.panel) : Theme.panel }
                GradientStop { position: Math.min(1, 140 / Math.max(1, sheet.height)); color: Theme.panel }
            }
            border.color: Theme.rim
            opacity: panel.open ? 1 : 0
            focus: panel.open
            Keys.forwardTo: panel.keyTargets
            Keys.onEscapePressed: panel.dismissed()
            Behavior on opacity { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
            // Measure newly loaded content before the first frame of the entrance.
            Behavior on height { enabled: sheet.opacity > 0; NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
        }
        // Outside the sheet so it doesn't count toward the content height.
        GlassEdge {
            anchors.fill: sheet
            radius: sheet.radius
            opacity: sheet.opacity
        }
    }
}
