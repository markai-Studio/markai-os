// SPDX-License-Identifier: GPL-3.0-or-later
// La esfera de Markai en el centro del dock (kit, 3.5): es el agente; al pulsarla se abre Markai. Es la imagen del
// líquido del kit, no un dibujo vectorial: se ve igual con tarjeta gráfica o sin ella (Plasma sin aceleración no dibuja
// «Shapes»). Con efectos completos respira siempre (cada 3,2 s, a 60 imágenes por segundo). Sin tarjeta gráfica eso
// gastaba el 92 % de un núcleo, e incluso a 2-5 cambios por segundo un 5-12 % (medido el 31/10), así que ahí está
// quieta y solo respira mientras Markai escucha, piensa o habla (lo avisa `escuchar`, lo espera esfera-estado).
// Lo decide /usr/lib/markai/efectos.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: raiz
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: compactRepresentation
    toolTipMainText: "Markai"
    toolTipSubText: "Dime «Markai» o púlsame"
    property bool completos: false
    property bool activa: false   // Markai escucha, piensa o habla
    property real pulso: 0   // 0 → 1 → 0 cada 3,2 s (respiración lenta, sin tarjeta gráfica)
    Timer {
        interval: 200; repeat: true
        running: !raiz.completos && raiz.activa
        property real t: 0
        onTriggered: { t += 0.2; raiz.pulso = 0.5 - 0.5 * Math.cos(2 * Math.PI * t / 3.2) }
        onRunningChanged: if (!running) { t = 0; raiz.pulso = 0 }
    }

    compactRepresentation: Boton {}
    fullRepresentation: Boton {}

    component Boton: MouseArea {
        id: zona
        Layout.minimumWidth: height
        Layout.preferredWidth: height * 1.2
        hoverEnabled: true
        onClicked: abrir.connectSource("/usr/lib/markai/abrir")

        Item {
            id: esfera
            // Algo más grande que los demás iconos (JC, 31/10); sube un poco al pasar por encima y se encoge al pulsar
            width: Math.min(zona.width, zona.height) * 0.92
            height: width
            anchors.centerIn: parent
            anchors.verticalCenterOffset: zona.containsMouse ? -3 : 0
            Behavior on anchors.verticalCenterOffset { NumberAnimation { duration: 240; easing.type: Easing.OutQuart } }

            Rectangle {  // halo de su energía
                anchors.centerIn: parent
                width: parent.width * 1.32; height: width; radius: width / 2
                color: "transparent"
                border.color: "#7FB0E8"; border.width: 1
                opacity: zona.containsMouse ? 0.45 : 0.18 + 0.2 * raiz.pulso
            }
            Image {
                id: liquido
                anchors.fill: parent
                source: "esfera.png"
                sourceSize.width: 128
                smooth: true
                mipmap: true
                scale: zona.pressed ? 0.9 : 1
                Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutQuart } }
            }
            // Sin tarjeta gráfica, mientras Markai está activa: 5 cambios por segundo (la luz del aro y un poco de tamaño)
            scale: raiz.completos ? 1 : 1 + 0.02 * raiz.pulso
            SequentialAnimation {
                running: raiz.completos
                loops: Animation.Infinite
                ScaleAnimator { target: esfera; from: 1; to: 1.03; duration: 1600; easing.type: Easing.InOutSine }
                ScaleAnimator { target: esfera; from: 1.03; to: 1; duration: 1600; easing.type: Easing.InOutSine }
            }
        }
    }

    P5Support.DataSource {
        id: efectos
        engine: "executable"
        connectedSources: ["/usr/lib/markai/efectos"]
        onNewData: (fuente, datos) => {
            raiz.completos = (datos["stdout"] || "").trim() === "completos"
            disconnectSource(fuente)
            if (!raiz.completos) estado.esperar()
        }
    }
    // Espera sin gastar a que Markai pase de quieta a activa o al revés (solo sin tarjeta gráfica)
    P5Support.DataSource {
        id: estado
        engine: "executable"
        property string visto: "quieta"
        function esperar() { connectSource("/usr/lib/markai/esfera-estado " + visto) }
        onNewData: (fuente, datos) => {
            disconnectSource(fuente)
            const ahora = (datos["stdout"] || "").trim()
            if (ahora !== "activa" && ahora !== "quieta") { reintentar.start(); return }  // sin el programa: sin bucle
            visto = ahora
            raiz.activa = visto === "activa"
            esperar()
        }
    }
    Timer { id: reintentar; interval: 60000; onTriggered: estado.esperar() }
    P5Support.DataSource {
        id: abrir
        engine: "executable"
        onNewData: (fuente) => disconnectSource(fuente)
    }
}
