// SPDX-License-Identifier: GPL-3.0-or-later
// Inicio del escritorio (kit, 3.3; sin cortes, JC 31/10): sigue donde lo dejó la entrada, con la esfera en el centro
// (160 px a 1080). Mientras el escritorio carga, respira; cuando está listo, viaja a su sitio en el dock y el negro se
// aparta.
//
// JC 23/11 («la esfera grande se baja para quedar al final; ella desaparece y después aparece la esfera de nuevo»): la
// esfera aterrizaba a 42 px del borde y a 55 px, medidas del dock viejo, y era un dibujo (esfera.png) distinto de la
// esfera viva del dock. Ahora:
//   · es la MISMA esfera que la del dock (MarkaiEsfera.qml con su líquido, quieta, igual que allí); si no se puede
//     cargar (sin el dock instalado o sin gráfica), el dibujo de antes;
//   · aterriza justo en el sitio y al tamaño de la del dock, con las mismas cuentas que v3/dock/qml/Dock.qml (el
//     centro de la pantalla, el icono según el alto y el «tamaño de todo», que el dock lee de la letra de Plasma);
//   · al llegar se queda: solo se va el negro. Cuando el inicio se cierra, la del dock ya está debajo, idéntica, y el
//     dock se despliega de ella (Dock.qml, «nace»).
//
// JC 24/11 («la esfera parece quieta: el líquido se mueve muy lento»): mientras carga, el líquido va más vivo (viveza
// 2,5 en reposo) y cada 2,4 s sale de debajo de la esfera la onda de agua del protector Onde (onde.frag, el mismo
// shader, sobre el negro), la primera a los 0,3 s. Al bajar al dock: el agua se apaga con el negro, no salen más ondas
// y el líquido vuelve exactamente al dibujo quieto de la esfera del dock (su mismo «tiempo»), así no salta.
// Gasto: solo durante el inicio (unos segundos): un reloj a 30/s y el agua a media resolución (como mucho 540 px de
// alto). Al terminar, el reloj se para y el agua no se dibuja. El dock en reposo no cambia: sigue sin pedir cuadros.
import QtQuick
import QtQuick.Shapes

Rectangle {
    id: raiz
    color: "#000000"
    property int stage
    readonly property real s: Math.max(0.71, height / 1080)

    // ── el sitio de la esfera del dock (mismas cuentas que Dock.qml: base, relleno, margen) ──
    readonly property real tam: Qt.application.font.family === "Schibsted Grotesk" && Qt.application.font.pointSize > 0
                                ? Math.max(0.85, Math.min(1.15, Qt.application.font.pointSize / 10)) : 1
    readonly property real base: Math.round(Math.max(36, Math.min(60, 40 + (height - 768) * 8 / 312)) * tam)
    readonly property real centroDock: height - Math.round(base * 0.12) - Math.round(base * 0.18) - base / 2

    onStageChanged: if (stage >= 5 && !alDock.running && !llegada) alDock.start()
    property bool llegada: false

    // ── el agua de Onde: ondas que salen de debajo de la esfera mientras carga (sin gráfica o sin el shader, nada) ──
    Item {
        id: agua
        anchors.fill: parent
        visible: opacity > 0.01 && GraphicsInfo.api !== GraphicsInfo.Software && onda.status !== ShaderEffect.Error
        readonly property real escala: Math.min(0.5, 540 / Math.max(height, 1))   // resolución interna del agua
        layer.enabled: visible
        layer.smooth: true
        layer.textureSize: Qt.size(Math.round(width * escala), Math.round(height * escala))
        property real t: 0
        property real proxima: 0.3          // la primera onda, enseguida; luego una cada 2,4 s
        property int i: 0
        property var toques: []             // [x, y, instante, fuerza] en unidades de 1080 de alto, como Onde
        property double antes: 0
        readonly property real u: 1080 / Math.max(raiz.height, 1)
        function mat(j) {
            const c = (n) => toques[j * 4 + n] || [0, 0, -100, 0]
            const a = c(0), b = c(1), d = c(2), e = c(3)
            return Qt.matrix4x4(a[0], b[0], d[0], e[0],  a[1], b[1], d[1], e[1],
                                a[2], b[2], d[2], e[2],  a[3], b[3], d[3], e[3])
        }
        Timer {
            interval: 33
            repeat: true
            running: agua.visible
            onTriggered: {
                const ahora = Date.now()
                agua.t += agua.antes > 0 ? Math.min((ahora - agua.antes) / 1000, 0.1) : 0
                agua.antes = ahora
                if (agua.t >= agua.proxima && !alDock.running && !raiz.llegada) {
                    const arr = agua.toques.slice()
                    arr[agua.i] = [esfera.cx * agua.u, esfera.cy * agua.u, agua.t, 1.4]
                    agua.toques = arr; agua.i = (agua.i + 1) % 24
                    agua.proxima = agua.t + 2.4
                    onda.m0 = agua.mat(0); onda.m1 = agua.mat(1); onda.m2 = agua.mat(2)
                    onda.m3 = agua.mat(3); onda.m4 = agua.mat(4); onda.m5 = agua.mat(5)
                }
            }
        }
        ShaderEffect {
            id: onda
            anchors.fill: parent
            fragmentShader: "file:///usr/lib/markai/v3/cara/qml/onde.frag.qsb"
            property vector2d res: Qt.vector2d(width, height)
            property real tempo: agua.t
            property real fase: 0
            // su propia esfera (30 unidades) queda debajo de la de verdad, que es mayor
            property vector2d sfera: Qt.vector2d(esfera.cx * agua.u, esfera.cy * agua.u)
            property matrix4x4 m0; property matrix4x4 m1; property matrix4x4 m2
            property matrix4x4 m3; property matrix4x4 m4; property matrix4x4 m5
        }
    }

    Item {
        id: esfera
        property real cx: raiz.width / 2
        property real cy: raiz.height / 2
        property real d: 160 * raiz.s
        x: cx - d / 2; y: cy - d / 2; width: d; height: d
        // respira (±1,5 %) mientras carga; al bajar, se queda quieta como la del dock
        property real respiro: 1
        scale: respiro
        SequentialAnimation on respiro {
            id: respirar
            loops: Animation.Infinite
            NumberAnimation { from: 1; to: 1.03; duration: 1600; easing.type: Easing.InOutSine }
            NumberAnimation { from: 1.03; to: 1; duration: 1600; easing.type: Easing.InOutSine }
        }

        // el halo de fuera, como el del dock (Dock.qml: Luz de 3 diámetros, radio = 1 diámetro, azul al 30 %)
        Shape {
            visible: viva.status === Loader.Ready
            x: -esfera.d; y: -esfera.d; width: esfera.d * 3; height: width
            preferredRendererType: Shape.CurveRenderer
            opacity: raiz.llegada || alDock.running ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 500 } }
            ShapePath {
                strokeWidth: 0
                fillGradient: RadialGradient {
                    centerX: esfera.d * 1.5; centerY: esfera.d * 1.5; centerRadius: esfera.d
                    focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: Qt.rgba(0.43, 0.65, 0.94, 0.30) }
                    GradientStop { position: 1; color: "transparent" }
                }
                PathRectangle { width: esfera.d * 3; height: esfera.d * 3 }
            }
        }
        // la esfera viva del dock (y si no está, la de la barra); quieta: el mismo líquido que verá en el dock
        Loader {
            id: viva
            anchors.fill: parent
            property int intento: 0
            readonly property var rutas: ["file:///usr/lib/markai/v3/dock/qml/MarkaiEsfera.qml",
                                          "file:///usr/lib/markai/v3/cara/qml/MarkaiEsfera.qml"]
            source: GraphicsInfo.api === GraphicsInfo.Software ? "" : rutas[0]
            onStatusChanged: {
                if (status === Loader.Error && intento + 1 < rutas.length) { intento++; source = rutas[intento] }
                else if (status === Loader.Error) source = ""
            }
            // mientras carga, el líquido más vivo (JC 24/11); con una esfera anterior sin «viveza», como antes
            onLoaded: {
                item.satelites = false
                item.respira = "viveza" in item
                if ("viveza" in item) item.viveza = 2.5
            }
        }
        Image {
            anchors.fill: parent
            visible: viva.status !== Loader.Ready
            source: "esfera.png"; sourceSize.width: 512; smooth: true; mipmap: true
        }
    }

    // A la esfera del dock: mismo centro y mismo tamaño. Llega rápido y frena suave; el negro se va a la vez.
    ParallelAnimation {
        id: alDock
        NumberAnimation { target: esfera; property: "respiro"; to: 1; duration: 300; easing.type: Easing.OutCubic }
        ScriptAction { script: { respirar.stop(); if (viva.item && "viveza" in viva.item) { viva.item.respira = false; viva.item.viveza = 1; vuelve.start() } } }
        NumberAnimation { target: esfera; property: "cy"; to: raiz.centroDock; duration: 900; easing.type: Easing.OutQuart }
        NumberAnimation { target: esfera; property: "d"; to: raiz.base; duration: 900; easing.type: Easing.OutQuart }
        SequentialAnimation {
            PauseAnimation { duration: 350 }
            ParallelAnimation {
                ColorAnimation { target: raiz; property: "color"; to: "transparent"; duration: 550; easing.type: Easing.InOutSine }
                NumberAnimation { target: agua; property: "opacity"; to: 0; duration: 550; easing.type: Easing.InOutSine }
            }
        }
        onFinished: raiz.llegada = true
    }
    // el líquido vuelve al dibujo quieto de la esfera del dock (empieza en el mismo «tiempo», 7): al cambiar una por
    // otra no se nota
    NumberAnimation { id: vuelve; target: viva.item; property: "tiempo"; to: 7; duration: 900; easing.type: Easing.OutQuart }
}
