// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · protector «Corona» (diseño, JC 22/11): un eclipse con su corona de luz, en bucle de 12 s.
// Lo de dentro es BucleVideo.qml (vídeo H.264 en bucle sobre su imagen fija; ver allí el gasto y las reservas).
// Recibe lo mismo que todos los protectores (Reposo.qml): fondo (aquí no se usa: la escena es entera), ligero y vivo.
import QtQuick

Item {
    id: p
    property string fondo: ""
    property bool ligero: false
    property bool vivo: true
    anchors.fill: parent

    BucleVideo { anchors.fill: parent; nombre: "corona"; vivo: p.vivo; ligero: p.ligero }
}
