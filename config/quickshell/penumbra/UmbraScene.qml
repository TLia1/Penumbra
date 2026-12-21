import QtQuick
import "moonwake" as Lake
import "umbra" as Umbra
import "umbra/layers.js" as Scene

// Umbra: totality over a black alpine lake. Stars twinkle, the galaxy and the halo breathe, thin
// cloud drifts across the glow, the streamers sway, the diamond ring flares, mist breathes in the
// valley and the corona's light runs over the water. With music, pillars of light rise on the far
// bank as the spectrum, the corona's glow and the lane on the water swell with the bass and motes
// dance along the shores.
WallpaperScene {
    id: root
    folder: "umbra"
    layers: Scene.layers
    width: Scene.width
    height: Scene.height

    // Geometry from tools/draw-umbra.py.
    readonly property point eclipse: Qt.point(1856, 372)
    readonly property real waterline: 1000

    // DesktopDepth disconnects Cava while hidden, disabled or in reduced motion.
    readonly property var spectrum: depth.live ? Media.spectrum : []
    property real swell: ((spectrum[0] ?? 0) + (spectrum[1] ?? 0) + (spectrum[2] ?? 0) + (spectrum[3] ?? 0)) / 4
    Behavior on swell {
        NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
    }

    Stars { scene: root; stars: Scene.stars; color: "#ddd0f5"; z: 1 }
    // Zoomed a touch so its cropped edges never come into view as it turns.
    SceneLayer {
        scene: root; name: "nebula"; z: 2
        opacity: (1 + 0.25 * root.wave(17)) / info.boost
        zoom: 1.05 + 0.02 * root.wave(60)
        angle: 0.8 * root.wave(80)
    }
    SceneLayer {
        scene: root; name: "halo"; z: 3
        pivot: root.eclipse
        opacity: (1 + 0.2 * root.wave(9) + 0.45 * root.swell) / info.boost
        zoom: 1.02 + 0.02 * root.wave(9) + 0.07 * root.swell
    }
    SceneLayer {
        scene: root; name: "veil"; z: 4
        x: info.x + 22 * root.wave(97)
        opacity: 0.8 + 0.2 * root.wave(23, 1)
    }
    DesktopDepth {
        id: depth
        z: 5
        active: root.desktop && !root.clean
        running: root.auraRunning
        covered: root.covered
        radialAura: false
        center: Qt.point(1280, 0)
        orbitRadius: 0
        clockY: 292
        clockSize: 168
        clockInk: "#ece3fb"
        dateInk: "#b69af7"
    }
    // Two sets of streamers swaying against each other read as a living corona.
    SceneLayer {
        scene: root; name: "corona"; z: 6
        pivot: root.eclipse
        angle: 2.5 * root.wave(47)
        opacity: 0.85 + 0.15 * root.wave(6.3)
    }
    SceneLayer {
        scene: root; name: "wisps"; z: 7
        pivot: root.eclipse
        angle: -3.5 * root.wave(37, 1)
        zoom: 1 + 0.04 * root.wave(11)
        opacity: 0.7 + 0.3 * root.wave(5.1, 2)
    }
    SceneLayer { scene: root; name: "body"; z: 9 }
    SceneLayer {
        scene: root; name: "limb"; z: 10
        pivot: root.eclipse
        opacity: 0.85 + 0.15 * root.wave(4.3)
        zoom: 1 + 0.025 * root.swell
    }
    SceneLayer {
        scene: root; name: "bead"; z: 11
        opacity: 0.8 + 0.2 * root.wave(5.7)
        zoom: 0.85 + 0.25 * (0.5 + 0.5 * root.wave(5.7))
    }
    // Shooting stars cross the dark sky to the left.
    Meteor {
        z: 12
        running: root.running
        area: Qt.rect(500, 50, 900, 260)
    }
    SceneLayer { scene: root; name: "range"; z: 13 }
    SceneLayer { scene: root; name: "ridge"; z: 14 }
    SceneLayer {
        scene: root; name: "mist"; z: 15
        opacity: 0.75 + 0.25 * root.wave(31)
    }
    SceneLayer { scene: root; name: "foothills"; z: 16 }
    SceneLayer { scene: root; name: "lake"; z: 17 }
    ShaderEffect {
        y: root.waterline; z: 18
        width: root.width; height: root.height - y
        property real time: root.t
        property real level: root.swell
        fragmentShader: "umbra/reflection.frag.qsb"
    }
    Loader {
        anchors.fill: parent
        z: 19
        active: depth.live
        sourceComponent: Umbra.Pillars { samples: root.spectrum; waterline: root.waterline }
    }
    SceneLayer { scene: root; name: "shores"; z: 20 }
    SceneLayer { scene: root; name: "headland"; z: 21 }
    // Motes rise from the shores with their bands; the music widget and the lyrics keep the
    // near left bank and the middle of the lake.
    Loader {
        anchors.fill: parent
        z: 22
        active: depth.live
        sourceComponent: Lake.Fireflies {
            time: root.t
            samples: depth.samples
            sprite: "umbra/mote.svg"
            readonly property string rose: Qt.resolvedUrl("umbra/mote-rose.svg")
            perches: [
                { x: 70, y: 996, band: 5 }, { x: 152, y: 1020, band: 1, sprite: rose },
                { x: 238, y: 988, band: 3 }, { x: 330, y: 1028, band: 0 },
                { x: 424, y: 1004, band: 7, sprite: rose }, { x: 515, y: 1036, band: 4 },
                { x: 612, y: 1026, band: 2 }, { x: 690, y: 1058, band: 6, sprite: rose },
                { x: 1110, y: 958, band: 2 }, { x: 1236, y: 980, band: 5, sprite: rose },
                { x: 1992, y: 1016, band: 1 }, { x: 2072, y: 986, band: 6 },
                { x: 2160, y: 1008, band: 3, sprite: rose }, { x: 2252, y: 976, band: 0 },
                { x: 2340, y: 996, band: 7 }, { x: 2432, y: 966, band: 4, sprite: rose },
                { x: 1800, y: 1420, band: 2 }, { x: 1932, y: 1380, band: 5 },
                { x: 2052, y: 1336, band: 1, sprite: rose }, { x: 2190, y: 1296, band: 6 },
                { x: 2330, y: 1258, band: 3 },
                { x: 660, y: 1330, band: 0, sprite: rose }, { x: 790, y: 1352, band: 4 },
                { x: 900, y: 1384, band: 7 }
            ]
        }
    }
}
