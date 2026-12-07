// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · protector «Onde» (diseño, JC 22/11; el de serie): agua negra; la esfera de Markai la roza, recorre
// su camino y deja una estela de anillos. Es un shader vivo (onde.frag → onde.frag.qsb, lo compila construir.sh),
// adaptado de OndeProtettore.qml de diseño (que era para la pantalla de bloqueo y seguía al ratón: aquí mover el ratón
// quita el protector, así que la esfera va siempre por su camino, el mismo del vídeo).
//
// Gasto (optimizar-efectos, Asus: Intel HD 4000):
//   · un solo Timer a 30 cuadros/s (no 60: el agua va lenta y no se nota) mueve la esfera; los 24 «toques» del agua
//     se mandan a la gráfica solo cada 0,12 s;
//   · el shader se pinta a resolución reducida y se agranda: 60 % de la pantalla, como mucho 648 px de alto
//     (1366×768 → 820×461; 1920×1080 → 1152×648; 4K → 1152×648);
//   · con «vivo» = false (tras «maximo» minutos o con la pantalla apagada) el Timer para: cero cuadros, queda el último.
// Reservas: con «ligero» (sin gráfica) o si el shader no carga (falta el .qsb, gráfica sin soporte), el bucle de vídeo
// de Onde (BucleVideo, solo 768: es una reserva) y, si tampoco, su imagen fija.
import QtQuick

Item {
    id: onde
    property string fondo: ""            // no se usa: la escena es entera
    property bool ligero: false
    property bool vivo: true
    anchors.fill: parent

    readonly property bool shaderOk: acqua.status !== ShaderEffect.Error
    readonly property bool conShader: !onde.ligero && onde.shaderOk
    readonly property real scala: Math.min(0.6, 648 / Math.max(height, 1))   // resolución interna del shader

    // --- estado (unidades de dibujo: 1080 de alto, como en el diseño) ---
    readonly property real _W: width * 1080 / Math.max(height, 1)
    readonly property real _PER: 12
    readonly property real _DT: 0.12      // un toque cada 0,12 s · 24 toques = 2,9 s de estela
    property real _t: 0
    property vector2d _p: Qt.vector2d(_W * 0.5, 540)
    property vector2d _v: Qt.vector2d(0, 0)
    property real _prossimo: 0
    property int _i: 0
    property var _tocchi: []             // 24 × [x, y, t, amplitud]
    property double _antes: 0

    function _percorso(t) {              // el mismo camino del vídeo (periodo 12 s)
        let u = 2 * Math.PI * t / _PER; u += 0.42 * Math.sin(2 * u);
        return Qt.vector2d(_W * 0.5 + 600 * Math.sin(u) + 90 * Math.sin(3 * u + 1),
                           540 + 250 * Math.sin(2 * u + 0.6) + 50 * Math.cos(5 * u));
    }
    function _mat(j) {
        const c = (n) => _tocchi[j * 4 + n] || [0, 0, -100, 0];
        const a = c(0), b = c(1), d = c(2), e = c(3);
        // columna n = toque n (QML recibe las filas)
        return Qt.matrix4x4(a[0], b[0], d[0], e[0],  a[1], b[1], d[1], e[1],
                            a[2], b[2], d[2], e[2],  a[3], b[3], d[3], e[3]);
    }

    Timer {
        interval: 33
        repeat: true
        running: onde.vivo && onde.visible && onde.conShader
        onRunningChanged: onde._antes = 0
        onTriggered: {
            const ahora = Date.now()
            const dt = onde._antes > 0 ? Math.min((ahora - onde._antes) / 1000, 0.1) : 0
            onde._antes = ahora
            onde._t += dt
            const mira = onde._percorso(onde._t)
            // muelle con amortiguación crítica: sin rebotes
            const w = 6
            const ax = w * w * (mira.x - onde._p.x) - 2 * w * onde._v.x
            const ay = w * w * (mira.y - onde._p.y) - 2 * w * onde._v.y
            onde._v = Qt.vector2d(onde._v.x + ax * dt, onde._v.y + ay * dt)
            onde._p = Qt.vector2d(onde._p.x + onde._v.x * dt, onde._p.y + onde._v.y * dt)
            if (onde._t >= onde._prossimo) {
                const spd = Math.hypot(onde._v.x, onde._v.y)
                const amp = 0.35 * Math.min(spd / 60, 1) + spd / 260   // quieta = sin anillos nuevos
                const arr = onde._tocchi.slice(); arr[onde._i] = [onde._p.x, onde._p.y, onde._t, amp]
                onde._tocchi = arr; onde._i = (onde._i + 1) % 24
                onde._prossimo = onde._t + onde._DT
                acqua.m0 = onde._mat(0); acqua.m1 = onde._mat(1); acqua.m2 = onde._mat(2)
                acqua.m3 = onde._mat(3); acqua.m4 = onde._mat(4); acqua.m5 = onde._mat(5)
            }
        }
    }

    Rectangle { anchors.fill: parent; color: "black" }

    // el shader a resolución reducida, agrandado a la pantalla
    Item {
        anchors.fill: parent
        visible: onde.conShader
        layer.enabled: visible
        layer.smooth: true
        layer.textureSize: Qt.size(Math.round(width * onde.scala), Math.round(height * onde.scala))
        ShaderEffect {
            id: acqua
            anchors.fill: parent
            fragmentShader: Qt.resolvedUrl("onde.frag.qsb")
            property vector2d res: Qt.vector2d(width, height)
            property real tempo: onde._t
            property real fase: (2 * Math.PI * onde._t / onde._PER) % (2 * Math.PI)
            property vector2d sfera: onde._p
            property matrix4x4 m0; property matrix4x4 m1; property matrix4x4 m2
            property matrix4x4 m3; property matrix4x4 m4; property matrix4x4 m5
        }
    }

    // reserva: el bucle de Onde (y debajo, su imagen fija)
    Loader {
        anchors.fill: parent
        active: !onde.conShader
        sourceComponent: BucleVideo { nombre: "onde"; grande: false; vivo: onde.vivo; ligero: onde.ligero }
        onLoaded: if (!onde.ligero && typeof puente !== "undefined") puente.log("protector: Onde sin shader; va el vídeo")
    }
}
