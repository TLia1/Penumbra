import QtQuick

// Light from above on floating glass, as the login screen draws it: Theme.sheen along the top
// edge, gone by `reach` of the height (or `maximum` pixels down, whichever comes first). Inside
// the parent's rim and as round, so it never spills past the corners.
Rectangle {
    id: root
    property real reach: 0.6
    property real maximum: 140
    readonly property real fade: Math.min(reach, maximum / Math.max(1, height))

    anchors { fill: parent; margins: 1 }
    radius: Math.max(0, (parent?.radius ?? 0) - 1)
    gradient: Gradient {
        GradientStop { position: 0; color: Theme.sheen }
        GradientStop { position: root.fade; color: Theme.alpha(Theme.sheen, 0) }
    }
}
