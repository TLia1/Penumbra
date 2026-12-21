import QtQuick

// Base for an animated wallpaper scene, laid out in the SVG's own coordinates. Its layers are
// PNGs and a layers.js written by tools/build-wallpapers.py into `folder`, next to this file.
Item {
    id: root
    required property string folder
    required property var layers
    property bool running: true
    // The audio aura can keep responding on battery while ambient motion rests.
    property bool auraRunning: running
    property color sceneTint: "#c4a6ff"
    // The lock screen leaves out the wordmark.
    property bool clean: false
    // Only the desktop opts in; lock-screen scenes never contain desktop widgets.
    property bool desktop: false
    // The launcher is open over this screen; the desktop widgets step back (DesktopDepth).
    property bool covered: false
    // Device pixels per scene unit, so layers decode no larger than they are shown.
    property real pixelScale: 1
    readonly property bool backgroundReady: sky.status === Image.Ready

    // A wordmark the foreground would cover (Umbra's, on the shore) is a layer of its own, in
    // front of the whole scene, over the one backdrop there is without it.
    readonly property bool frontWordmark: layers.some(layer => layer.name === "wordmark")
    SceneLayer { id: sky; scene: root; name: root.clean || root.frontWordmark ? "sky-clean" : "sky"; z: 0 }
    Loader {
        z: 100
        active: root.frontWordmark && !root.clean
        sourceComponent: SceneLayer { scene: root; name: "wordmark" }
    }

    // Seconds of animation; ticking at 30 Hz keeps the redraws cheap.
    property real t: 0
    Timer {
        interval: 33
        repeat: true
        running: root.running
        onTriggered: root.t += interval / 1000
    }
    function wave(period, phase = 0) {
        return Math.sin(2 * Math.PI * root.t / period + phase);
    }
}
