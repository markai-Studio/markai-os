// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · final del instalador (kit, 3.2): la esfera con su ✓ y «Reiniciar». La memoria USB se quita cuando la
   pantalla se apaga, no antes: la sesión en vivo corre desde ella y, sin ella, el apagado se colgaba (Asus, 04/11).
   El próximo arranque va al disco aunque siga puesta (paso «markai», BootNext), que era lo que pedía JC el 29/10. */
import io.calamares.core 1.0
import io.calamares.ui 1.0

import QtQuick 2.15
import QtQuick.Layouts 1.15
import "Textos.js" as T

Rectangle {
    id: fin
    color: "#FFFFFF"

    readonly property bool fallo: config.failureMessage !== ""

    function onActivate() {}
    function onLeave() {}

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 96, 640)
        spacing: 22

        Rectangle {  // la esfera, en «hecho»
            Layout.alignment: Qt.AlignHCenter
            width: 120; height: 120; radius: 60
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#C9DCF5" }
                GradientStop { position: 0.35; color: "#7FB0E8" }
                GradientStop { position: 0.75; color: "#2D6BD6" }
                GradientStop { position: 1.0; color: "#10275C" }
            }
            Text {
                anchors.centerIn: parent
                text: fin.fallo ? "!" : "✓"
                color: "#FFFFFF"
                font.pixelSize: 58; font.weight: Font.Bold
            }
            scale: 0.6
            Component.onCompleted: scale = 1
            Behavior on scale { NumberAnimation { duration: 600; easing.type: Easing.OutQuart } }
        }
        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: fin.fallo ? T.t("La instalación no ha terminado.") : T.t("Markai OS está instalado.")
            color: "#000000"
            font.family: "Schibsted Grotesk"; font.pixelSize: 40; font.weight: Font.Bold; font.letterSpacing: -0.8
        }
        Text {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: fin.fallo ? T.t("Algo ha fallado. Detalle: ") + config.failureMessage
                            : T.t("Pulsa «Reiniciar». Cuando la pantalla se apague, ya puedes quitar la memoria USB.")
            textFormat: Text.StyledText
            color: "#000000"
            font.family: "Schibsted Grotesk"; font.pixelSize: 20
        }
        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 10
            width: 220; height: 54; radius: 27
            color: zona.pressed ? "#333333" : "#000000"
            Text {
                anchors.centerIn: parent
                text: T.t("Reiniciar")
                color: "#FFFFFF"
                font.family: "Schibsted Grotesk"; font.pixelSize: 19; font.weight: Font.Medium
            }
            MouseArea { id: zona; anchors.fill: parent; onClicked: config.doRestart(true) }
        }
    }
}
