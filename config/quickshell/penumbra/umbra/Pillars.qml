import QtQuick

// The spectrum as pillars of light on the far bank, bass to the left and treble to the right,
// drawn like the corona's streamers: lavender for the bass to rose for the treble, white at the
// crest, each with its soft bloom and a broken reflection on the water. Every pillar rises on the
// same scale, as Moonwake's columns do, so its height reads as its band's loudness. In scene units.
Item {
    id: pillars
    required property var samples
    // The far bank (tools/draw-umbra.py).
    property real waterline: 1000
    // The open water between the two far shores, clear of the motes on the left bank.
    property real start: 1370
    property real end: 2030
    readonly property int bands: samples.length

    Repeater {
        model: pillars.bands
        delegate: Item {
            id: pillar
            required property int index
            readonly property real pitch: index / Math.max(1, pillars.bands - 1)
            // Lavender (#dcc4ff) for the bass, rose (#ee86c8) for the treble.
            readonly property color tint: Qt.rgba(0.86 + 0.07 * pitch, 0.77 - 0.24 * pitch, 1 - 0.22 * pitch, 1)
            property real level: Math.max(0, Math.min(1, pillars.samples[index] ?? 0))
            Behavior on level {
                NumberAnimation { duration: 85; easing.type: Easing.OutCubic }
            }
            // No floor: a band that falls quiet sinks into the water, and fades over its last
            // stretch so it never ends as a stub that blinks out.
            readonly property real reach: 220 * Math.pow(level, 0.8)
            readonly property real fade: Math.min(1, reach / 20)
            x: pillars.start + (index + 0.5) * (pillars.end - pillars.start) / Math.max(1, pillars.bands)
            y: pillars.waterline
            opacity: fade
            visible: reach > 0.5

            // A soft bloom, brightest just under the crest and faded at both ends, so it glows
            // rather than outlining the pillar.
            Rectangle {
                x: -width / 2
                y: 4 - height
                width: 7 + 15 * pillar.fade
                height: pillar.reach + 16 * pillar.fade
                radius: Math.min(width, height) / 2
                gradient: Gradient {
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 0.14; color: Qt.alpha(pillar.tint, 0.2) }
                    GradientStop { position: 0.55; color: Qt.alpha(pillar.tint, 0.08) }
                    GradientStop { position: 1; color: "transparent" }
                }
            }
            Rectangle {
                x: -width / 2
                y: -height
                width: 7
                height: pillar.reach
                radius: Math.min(width, height) / 2
                antialiasing: true
                gradient: Gradient {
                    GradientStop { position: 0; color: "#f7f0ff" }
                    GradientStop { position: 0.3; color: Qt.alpha(pillar.tint, 0.95) }
                    GradientStop { position: 0.8; color: Qt.alpha(pillar.tint, 0.6) }
                    GradientStop { position: 1; color: Qt.alpha(pillar.tint, 0.15) }
                }
            }
            // Its reflection, broken by the ripples and shorter than the pillar.
            Repeater {
                model: 6
                delegate: Rectangle {
                    required property int index
                    readonly property real depth: (index + 0.5) / 6
                    x: -width / 2 + depth * 5 * Math.sin(2.1 * index + pillar.index)
                    y: 6 + depth * pillar.reach * 0.45
                    width: 14 * (1 - 0.5 * depth)
                    height: 2
                    radius: height / 2
                    color: pillar.tint
                    opacity: (0.6 - 0.42 * depth) * Math.sqrt(pillar.level)
                }
            }
        }
    }
}
