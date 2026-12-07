// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · banda negra del instalador (kit, sección 3.2): el logo arriba y los pasos sobre una línea vertical,
   con su número en mono. La esfera está en el paso actual y viaja al siguiente; la línea recorrida se enciende. */
import io.calamares.ui 1.0
import io.calamares.core 1.0

import QtQuick 2.15

Rectangle {
    id: banda
    color: "#000000"
    anchors.fill: parent

    readonly property int alto: 46
    readonly property int arriba: 120
    readonly property int lineaX: 24

    Image {
        id: logo
        x: 22; y: 34
        width: Math.min(banda.width - 44, 170)
        height: width * 115.24 / 435.29
        sourceSize.width: width * 2
        sourceSize.height: height * 2
        source: "file:/" + Branding.imagePath(Branding.ProductWelcome).replace("bienvenida.png", "logo-nombre.svg")
        fillMode: Image.PreserveAspectFit
    }

    // La línea: gris, y en Cielo hasta el paso actual
    Rectangle {
        x: banda.lineaX - 1; y: banda.arriba + banda.alto / 2
        width: 2; height: Math.max(0, (pasos.count - 1) * banda.alto)
        color: Qt.rgba(1, 1, 1, 0.22)
    }
    Rectangle {
        x: banda.lineaX - 1; y: banda.arriba + banda.alto / 2
        width: 2; height: esfera.y + esfera.height / 2 - y
        color: "#7FB0E8"
    }

    Repeater {
        id: pasos
        model: ViewManager
        Item {
            x: 0; y: banda.arriba + index * banda.alto
            width: banda.width; height: banda.alto
            readonly property bool actual: index === ViewManager.currentStepIndex
            readonly property bool hecho: index < ViewManager.currentStepIndex
            Rectangle {  // el punto de cada paso
                x: banda.lineaX - 4; anchors.verticalCenter: parent.verticalCenter
                width: 8; height: 8; radius: 4
                color: hecho ? "#7FB0E8" : "#000000"
                border.color: hecho ? "#7FB0E8" : Qt.rgba(1, 1, 1, 0.4); border.width: 1.5
            }
            Text {
                id: numero
                x: banda.lineaX + 16; anchors.verticalCenter: parent.verticalCenter
                text: (index + 1 < 10 ? "0" : "") + (index + 1)
                color: actual ? "#FFFFFF" : "#8FA1B3"
                font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.Medium; font.letterSpacing: 1.2
            }
            Text {
                x: numero.x + 26; anchors.verticalCenter: parent.verticalCenter
                width: banda.width - x - 12
                text: display
                elide: Text.ElideRight
                color: actual ? "#FFFFFF" : (hecho ? Qt.rgba(1, 1, 1, 0.75) : Qt.rgba(1, 1, 1, 0.45))
                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: actual ? Font.Bold : Font.Medium
            }
        }
    }

    // La esfera (26 px): viaja de un paso a otro en 900 ms con la curva «viaje»
    Rectangle {
        id: esfera
        width: 22; height: 22; radius: 11
        x: banda.lineaX - width / 2
        y: banda.arriba + ViewManager.currentStepIndex * banda.alto + (banda.alto - height) / 2
        Behavior on y { NumberAnimation { duration: 900; easing.type: Easing.InOutQuad } }
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#C9DCF5" }
            GradientStop { position: 0.35; color: "#7FB0E8" }
            GradientStop { position: 0.75; color: "#2D6BD6" }
            GradientStop { position: 1.0; color: "#10275C" }
        }
        border.color: Qt.rgba(0.5, 0.69, 0.91, 0.5); border.width: 1
        // Respira al llegar a cada paso (unos 10 s) y luego descansa: sin parar obligaba a repintar la ventana todo
        // el rato, y sin tarjeta gráfica eso le quita procesador a la instalación (05/11)
        Connections { target: ViewManager; function onCurrentStepIndexChanged() { respira.restart() } }
        SequentialAnimation on scale {
            id: respira
            loops: 3
            NumberAnimation { from: 1; to: 1.08; duration: 1600; easing.type: Easing.InOutSine }
            NumberAnimation { from: 1.08; to: 1; duration: 1600; easing.type: Easing.InOutSine }
        }
    }
}
