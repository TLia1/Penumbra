import QtQuick

// The corona as a spectrum: rays fan out from behind the moon, the bass along its slanted
// equator, where the long streamers lie, and the treble toward its poles. Sits at the eclipse's
// centre, in scene units.
Item {
    id: corona
    required property var samples
    property real radius: 82
    // The equator's slant, as the streamers in the art.
    property real tilt: -18
    property int count: 96
    readonly property int bands: samples.length

    Repeater {
        model: corona.count
        delegate: Item {
            id: ray
            required property int index
            readonly property real turn: index * 360 / corona.count
            // 1 on the equator, 0 at the poles.
            readonly property real equator: Math.abs(Math.sin(turn * Math.PI / 180))
            readonly property real band: (1 - equator) * Math.max(0, corona.bands - 1)
            readonly property real sample: {
                const a = corona.samples[Math.floor(band)] ?? 0;
                const b = corona.samples[Math.ceil(band)] ?? 0;
                return a + (b - a) * (band % 1);
            }
            // Each ray its own reach, so the fan reads as ragged plumes rather than a dial.
            readonly property real grain: {
                const h = Math.sin(index * 12.9898) * 43758.5453;
                return 0.3 + 0.7 * (h - Math.floor(h));
            }
            // Lavender (#e2d2ff) on the equator, rose (#e48ac0) at the poles.
            readonly property color tint: Qt.rgba(0.89, 0.82 - 0.28 * (1 - equator), 1 - 0.25 * (1 - equator), 1)
            property real level: Math.max(0, Math.min(1, sample))
            Behavior on level {
                NumberAnimation { duration: 90; easing.type: Easing.OutCubic }
            }
            rotation: turn + corona.tilt
            visible: level > 0.01

            Rectangle {
                x: -width / 2
                // From just inside the limb, where the moon hides the base.
                y: -corona.radius + 4 - height
                width: (1.4 + 1.8 * ray.equator) * (0.75 + 0.5 * ray.grain)
                height: 6 + (46 + 200 * ray.equator) * Math.pow(ray.level, 0.85) * ray.grain
                radius: width / 2
                antialiasing: true
                gradient: Gradient {
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 0.5; color: Qt.alpha(ray.tint, 0.3) }
                    GradientStop { position: 0.88; color: Qt.alpha(ray.tint, 0.8) }
                    GradientStop { position: 1; color: "#f7f0ff" }
                }
            }
        }
    }
}
