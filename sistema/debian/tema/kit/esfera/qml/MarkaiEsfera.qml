// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS · la esfera viva para Qt 6.8 / Plasma 6 (SDDM, KSplash, panel, overlay del agente).
// Equivalente al componente web (esfera/markai-esfera.js): mismos estados, mismas curvas, mismo líquido.
//
//   MarkaiEsfera { width: 160; height: 160; estado: "ascolta"; nivel: micro.level; agudo: micro.pitch }
//
// estado   "riposo" | "ascolta" | "pensa" | "parla" | "permesso" | "fatto" | "errore"
// nivel    volumen de la voz 0–1 (escucha y habla)      agudo   tono 0–1 (habla: ondas más rápidas y más luz)
// ligero   sin shader: degradado radial, solo transform y opacity
// chiaro   sobre fondo blanco (anillos Blu en vez de Cielo)
// Reposo: el líquido se queda quieto y solo respira (ScaleAnimator en el hilo de render; lección de CPU del 27/10).
// Requiere esfera.frag.qsb junto a este archivo (ver esfera.frag). No probado aún en Qt: es la base para la sesión del SO.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string estado: "riposo"
    property real nivel: 0
    property real agudo: 0
    property bool ligero: false
    property bool chiaro: false
    implicitWidth: 120; implicitHeight: 120

    readonly property color acento: chiaro ? "#2D6BD6" : "#7FB0E8"
    readonly property real d: Math.min(width, height)
    readonly property real px: d / 100              // 1 unidad = radio/50, como el viewBox del JS
    function trazo(u, max) { return Math.min(u * px, max) }   // grosor con tope en píxeles

    // ── parámetros que siguen al estado (400–500 ms, curva settle ≈ OutQuart) ──
    readonly property var vels: ({ riposo: 0, ascolta: 1.5, pensa: 3.2, parla: 2, permesso: 0.6, fatto: 1.4, errore: 0.45 })
    readonly property var escalas: ({ riposo: 1, ascolta: 1.1, pensa: 0.96, parla: 1.04, permesso: 1, fatto: 1, errore: 0.95 })
    property real vel: vels[estado] ?? 0
    property real remolino: estado === "parla" ? 1.4 + 0.6 * nivel : estado === "pensa" ? 0.7 : estado === "ascolta" ? 0.5 : 0
    property real calido: estado === "errore" ? 1 : 0
    property real escala: escalas[estado] ?? 1
    property real destello: estado === "parla" ? 0.3 * agudo * nivel : 0
    Behavior on vel { NumberAnimation { duration: 450; easing.type: Easing.OutQuart } }
    Behavior on remolino { NumberAnimation { duration: 450; easing.type: Easing.OutQuart } }
    Behavior on calido { NumberAnimation { duration: 400; easing.type: Easing.OutQuart } }
    Behavior on escala { NumberAnimation { duration: 500; easing.type: Easing.OutQuart } }

    // reloj del líquido: solo corre fuera del reposo
    property real tiempo: 7
    FrameAnimation {
        running: root.visible && !root.ligero && root.vel > 0.01
        onTriggered: root.tiempo += frameTime * root.vel
    }

    Item {
        id: k
        anchors.centerIn: parent
        width: root.d; height: root.d
        scale: root.escala * (root.estado === "parla" ? 1 + 0.035 * root.nivel : 1)

        // halo
        Shape {
            preferredRendererType: Shape.CurveRenderer
            anchors.centerIn: parent; width: root.d * 1.9; height: width
            opacity: 0.55 + 0.3 * (root.estado === "ascolta") + 0.45 * (root.estado === "parla") * root.nivel - 0.3 * root.calido
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: root.d * 0.95; centerY: root.d * 0.95; centerRadius: root.d * 0.95; focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: root.chiaro ? "#382D6BD6" : "#6B2D6BD6" }
                    GradientStop { position: 0.55; color: root.chiaro ? "#102D6BD6" : "#1F2D6BD6" }
                    GradientStop { position: 1; color: "#002D6BD6" }
                }
                PathAngleArc { centerX: root.d * 0.95; centerY: root.d * 0.95; radiusX: root.d * 0.95; radiusY: radiusX; sweepAngle: 360 }
            }
        }

        // escucha: 60 ticks que vibran con la voz (24 en ligero) y ondas que llegan
        Item {
            anchors.fill: parent
            visible: opacity > 0.01
            opacity: root.estado === "ascolta" ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 250 } }
            Repeater {
                model: root.ligero ? 24 : 60
                Rectangle {
                    required property int index
                    readonly property real gap: Math.min(8 * root.px, 22)
                    readonly property real largo: Math.min((6 + 12 * (0.4 + root.nivel) * (0.35 + 0.65 * Math.abs(Math.sin(index * 1.7 + root.tiempo * 4)))) * root.px, 40)
                    width: root.trazo(1.6, 2.5); height: largo; radius: width / 2; color: root.acento
                    x: root.d / 2 - width / 2; y: -gap - largo
                    transform: Rotation { origin.x: width / 2; origin.y: root.d / 2 + gap + largo; angle: index * 360 / (root.ligero ? 24 : 60) }
                }
            }
            Repeater {
                model: root.ligero ? 1 : 3
                Rectangle {
                    required property int index
                    anchors.centerIn: parent; width: root.d; height: width; radius: width / 2
                    color: "transparent"; border.color: root.acento; border.width: root.trazo(1.4, 2.5) / scale
                    SequentialAnimation on scale { running: root.estado === "ascolta"; loops: Animation.Infinite
                        PauseAnimation { duration: index * 400 }
                        NumberAnimation { from: Math.min(2.24, 1 + 520 / root.d); to: 1.08; duration: 1250; easing.type: Easing.OutQuart } }
                    opacity: 0.5
                }
            }
        }

        // habla: ondas que salen al ritmo de la voz; más rápidas cuanto más agudo
        Repeater {
            model: root.ligero ? 1 : 3
            Rectangle {
                id: onda
                required property int index
                anchors.centerIn: parent; width: root.d; height: width; radius: width / 2
                color: "transparent"; border.color: root.acento; border.width: root.trazo(1.8, 3) / scale
                visible: root.estado === "parla"
                property real p: 0
                scale: 1 + Math.min(1.4, 600 / root.d) * (1 - Math.pow(1 - p, 4))
                opacity: (1 - p) * (0.35 + 0.65 * root.nivel)
                SequentialAnimation on p { running: onda.visible; loops: Animation.Infinite
                    PauseAnimation { duration: onda.index * 300 }
                    NumberAnimation { from: 0; to: 1; duration: 900 / (1 + 0.8 * root.agudo) } }
            }
        }

        // permiso: anillo quieto que late despacio y un satélite aparcado arriba a la derecha (la pregunta)
        Rectangle {
            anchors.centerIn: parent; width: root.d + 2 * Math.min(10 * root.px, 16); height: width; radius: width / 2
            color: "transparent"; border.color: root.acento; border.width: root.trazo(2, 3)
            visible: root.estado === "permesso"
            SequentialAnimation on opacity { running: root.estado === "permesso"; loops: Animation.Infinite
                NumberAnimation { from: 0.35; to: 0.85; duration: 1300; easing.type: Easing.InOutSine }
                NumberAnimation { from: 0.85; to: 0.35; duration: 1300; easing.type: Easing.InOutSine } }
        }

        // error: anillo Sabbia roto que gira
        Shape {
            preferredRendererType: Shape.CurveRenderer
            anchors.centerIn: parent; width: root.d * 1.24; height: width
            visible: opacity > 0.01; opacity: root.calido * 0.9
            RotationAnimator on rotation { running: root.estado === "errore"; from: 0; to: 360; duration: 14000; loops: Animation.Infinite }
            ShapePath {
                strokeColor: "#D8C3A0"; strokeWidth: root.trazo(2.4, 3.5); fillColor: "transparent"
                strokeStyle: ShapePath.DashLine; dashPattern: [6, 3]; capStyle: ShapePath.RoundCap
                PathAngleArc { centerX: root.d * 0.62; centerY: root.d * 0.62; radiusX: root.d * 0.62; radiusY: radiusX; sweepAngle: 360 }
            }
        }

        // núcleo: shader (completo) o degradado (ligero)
        ShaderEffect {
            id: liquido
            anchors.fill: parent
            visible: !root.ligero
            property real t: root.tiempo
            property real a: root.remolino
            property real w: root.calido
            property real g: root.destello + hecho.flash
            // borde suavizado ~1,2 px a cualquier tamaño (antes, con tope 0,035, una esfera de 40 px quedaba dentada)
            property real e: Math.max(0.004, Math.min(0.09, 2.4 / Math.max(1, width)))
            // detalle del líquido según el tamaño: pequeña, manchas grandes (si no, a 40 px el ruido se ve pixelado)
            property real k: root.d > 2000 ? 2.6 : root.d > 900 ? 1.8 : root.d < 90 ? 0.62 : 1
            fragmentShader: "esfera.frag.qsb"
        }
        Item {
            id: nucleoLigero
            anchors.fill: parent
            visible: root.ligero
            Shape {
            preferredRendererType: Shape.CurveRenderer
                anchors.fill: parent
                ShapePath {
                    strokeColor: "#8C7FB0E8"; strokeWidth: 1
                    fillGradient: RadialGradient {
                        centerX: root.d * 0.34; centerY: root.d * 0.29; centerRadius: root.d * 0.8; focalX: centerX; focalY: centerY
                        GradientStop { position: 0; color: "#EEF4FF" }
                        GradientStop { position: 0.17; color: "#9CC2EE" }
                        GradientStop { position: 0.6; color: "#2D6BD6" }
                        GradientStop { position: 1; color: "#0B1E4A" }
                    }
                    PathAngleArc { centerX: root.d / 2; centerY: root.d / 2; radiusX: root.d / 2; radiusY: radiusX; sweepAngle: 360 }
                }
            }
            Rectangle { anchors.fill: parent; radius: width / 2; color: "#D8C3A0"; opacity: root.calido * 0.45 }
        }

        // pensar: tres satélites en órbitas inclinadas, delante y detrás del núcleo (uno en ligero)
        Repeater {
            model: root.ligero ? 1 : 3
            Item {
                id: sat
                required property int index
                readonly property real rx: (84 + index * 12) * root.px
                readonly property real ry: rx * [0.36, 0.27, 0.2][index]
                readonly property real rot: [-20, 38, 100][index] * Math.PI / 180
                property real fase: index * 2.1
                NumberAnimation on fase { running: root.estado === "pensa"; loops: Animation.Infinite; from: sat.index * 2.1; to: sat.index * 2.1 + 2 * Math.PI; duration: 2860 / [1, 0.72, 0.5][sat.index] }
                readonly property real x0: Math.cos(fase) * rx
                readonly property real y0: Math.sin(fase) * ry
                readonly property real z0: Math.sin(fase)
                visible: root.satelites && root.estado === "pensa"
                z: z0 >= 0 ? 2 : -1
                x: root.d / 2 + x0 * Math.cos(rot) - y0 * Math.sin(rot) - width / 2
                y: root.d / 2 + x0 * Math.sin(rot) + y0 * Math.cos(rot) - height / 2
                width: (13 - 2 * index) * root.px * (0.75 + 0.35 * z0); height: width
                opacity: z0 < 0 ? 0.55 : 1
                Rectangle {
                    anchors.fill: parent; radius: width / 2
                    gradient: Gradient { GradientStop { position: 0; color: "#9CC2EE" } GradientStop { position: 0.55; color: "#2D6BD6" } GradientStop { position: 1; color: "#0B1E4A" } }
                }
            }
        }

        // hecho: destello + ✓ blanco que entra con settle
        Item {
            id: hecho
            anchors.fill: parent
            property real flash: 0
            Shape {
            preferredRendererType: Shape.CurveRenderer
                anchors.centerIn: parent; width: root.d * 0.5; height: width
                opacity: root.estado === "fatto" ? 1 : 0
                scale: root.estado === "fatto" ? 1 : 0.6
                Behavior on opacity { NumberAnimation { duration: 300 } }
                Behavior on scale { NumberAnimation { duration: 450; easing.type: Easing.OutQuart } }
                ShapePath {
                    strokeColor: "white"; strokeWidth: root.d * 0.07; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
                    PathSvg { path: "M %1 %2 L %3 %4 L %5 %6".arg(root.d * 0.08).arg(root.d * 0.26).arg(root.d * 0.2).arg(root.d * 0.38).arg(root.d * 0.44).arg(root.d * 0.12) }
                }
            }
            SequentialAnimation {
                running: root.estado === "fatto"
                NumberAnimation { target: hecho; property: "flash"; from: 0; to: 1; duration: 160 }
                NumberAnimation { target: hecho; property: "flash"; to: 0; duration: 900; easing.type: Easing.OutCubic }
            }
        }
    }

    // respiración del reposo (hilo de render, sin coste en el hilo de la interfaz)
    SequentialAnimation {
        running: root.visible && (root.estado === "riposo" || root.estado === "permesso")
        loops: Animation.Infinite
        ScaleAnimator { target: root; from: 1; to: 1.03; duration: 1600; easing.type: Easing.InOutSine }
        ScaleAnimator { target: root; from: 1.03; to: 1; duration: 1600; easing.type: Easing.InOutSine }
    }
    // «hecho»: traga y suelta
    SequentialAnimation {
        running: root.estado === "fatto"
        ScaleAnimator { target: k; to: 0.88 * root.escala; duration: 180; easing.type: Easing.OutQuart }
        ScaleAnimator { target: k; to: 1.1 * root.escala; duration: 300; easing.type: Easing.OutQuart }
        ScaleAnimator { target: k; to: root.escala; duration: 450; easing.type: Easing.OutQuart }
    }
    // «error»: sacudida corta
    SequentialAnimation {
        running: root.estado === "errore"
        NumberAnimation { target: k; property: "anchors.horizontalCenterOffset"; to: 0.06 * root.d; duration: 40 }
        NumberAnimation { target: k; property: "anchors.horizontalCenterOffset"; to: -0.05 * root.d; duration: 70 }
        NumberAnimation { target: k; property: "anchors.horizontalCenterOffset"; to: 0.03 * root.d; duration: 70 }
        NumberAnimation { target: k; property: "anchors.horizontalCenterOffset"; to: 0; duration: 120; easing.type: Easing.OutQuart }
    }
}
