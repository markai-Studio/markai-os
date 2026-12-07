// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · protector «Risonanza» (diseño, JC 22/11): la esfera de Markai con sus anillos de partículas que
// resuenan, en bucle de 15 s. Lo de dentro es BucleVideo.qml (vídeo H.264 en bucle sobre su imagen fija).
// Recibe lo mismo que todos los protectores (Reposo.qml): fondo (aquí no se usa: la escena es entera), ligero y vivo.
import QtQuick

Item {
    id: p
    property string fondo: ""
    property bool ligero: false
    property bool vivo: true
    anchors.fill: parent

    BucleVideo { anchors.fill: parent; nombre: "risonanza"; vivo: p.vivo; ligero: p.ligero }
}
