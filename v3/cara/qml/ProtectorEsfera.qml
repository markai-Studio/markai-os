// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · protector «Esfera» (el primero; temporal hasta los de diseño, JC 20/11): el escritorio oscurecido,
// la esfera de Markai flotando despacio por la pantalla y la hora.
//
// Gasto (optimizar-efectos, Asus con Intel Ivy Bridge): UN solo reloj a 15 cuadros/s mueve la esfera y su líquido; la
// esfera va sin «respira» (su propia animación de escala va a 60/s) y su reloj interno se para solo al asentarse.
// El fondo es una imagen fija con sourceSize de la pantalla (una textura). Sin desenfoques. Con «ligero» (sin gráfica),
// la esfera sin shader. Tras «maximo» minutos (Reposo.qml) se queda quieto: cero cuadros.
// Medir en el equipo: python3 /usr/lib/markai/v3/nucleo/reposo.py --probar 60  y, a la vez, bash medir.sh (cara).
import QtQuick
import "Textos.js" as T

Item {
    id: p
    property string fondo: ""
    property bool ligero: false
    property bool vivo: true
    anchors.fill: parent

    Rectangle { anchors.fill: parent; color: "#05070B" }
    Image {
        anchors.fill: parent
        source: p.fondo
        visible: p.fondo.length > 0 && status === Image.Ready
        fillMode: Image.PreserveAspectCrop
        sourceSize: Qt.size(p.width, p.height)
        asynchronous: true
        cache: false
        opacity: 0.38            // oscurecido: es un reposo, no el escritorio
    }
    Rectangle {                  // viñeta: más oscuro abajo, donde va la hora
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#33000000" }
            GradientStop { position: 0.6; color: "#22000000" }
            GradientStop { position: 1; color: "#B3000000" }
        }
    }

    // ── la esfera: recorre la pantalla en una curva que no se repite (dos senos que no encajan), a ~20 px/s ──
    readonly property real d: Math.round(Math.min(width, height) * 0.2)
    property real t: Math.random() * 400   // cada vez empieza en otro sitio de la curva
    MarkaiEsfera {
        id: esfera
        width: p.d; height: p.d
        respira: false
        ligero: p.ligero
        estado: "riposo"
        x: (p.width - width) / 2 + (p.width - width) * 0.36 * Math.sin(0.043 * p.t + 1.1)
        y: (p.height - height) * 0.42 + (p.height - height) * 0.26 * Math.sin(0.031 * p.t)
    }

    // ── la hora y el día, abajo a la izquierda; se corren unos px cada minuto (pantallas que marcan lo fijo) ──
    property string hora: ""
    property string dia: ""
    property int corrido: 0
    function reloj() {
        const ahora = new Date()
        const h = Qt.formatTime(ahora, "h:mm")
        if (h === hora) return
        hora = h
        dia = T.idioma === "en" ? ahora.toLocaleDateString(Qt.locale("en_US"), "dddd, MMMM d")
            : T.idioma === "it" ? ahora.toLocaleDateString(Qt.locale("it_IT"), "dddd d MMMM")
                                : ahora.toLocaleDateString(Qt.locale("es_CO"), "dddd, d 'de' MMMM")
        corrido = (corrido + 1) % 8
    }
    Column {
        x: Math.round(p.width * 0.06) + p.corrido * 3
        y: Math.round(p.height * 0.80) - p.corrido * 2
        spacing: 2
        Text { text: p.hora; color: "#E6FFFFFF"; font.family: "Schibsted Grotesk"; font.pixelSize: Math.round(p.height * 0.085)
               font.weight: Font.Light }
        Text { text: p.dia; color: "#99FFFFFF"; font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(p.height * 0.026)) }
    }

    property double antes: 0
    Timer {
        interval: 66                     // ~15 cuadros/s: la esfera va tan despacio que no se nota más
        repeat: true
        triggeredOnStart: true
        running: p.vivo && p.visible
        onTriggered: {
            const ahora = Date.now()
            const dt = p.antes > 0 ? Math.min(0.2, (ahora - p.antes) / 1000) : 0
            p.antes = ahora
            p.t += dt
            if (!p.ligero) esfera.tiempo += dt * 0.22   // el líquido, muy lento
            p.reloj()
        }
    }
    Timer { interval: 20000; repeat: true; running: !p.vivo && p.visible; onTriggered: p.reloj() }   // quieto: solo la hora
    Component.onCompleted: reloj()
}
