// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el vidrio de Markai: UNA sola pieza para todo lo que flota (JC 24/11: «está bonita la ventana de la
// derecha… aplicaría el mismo efecto, el color, todo, al dock y a la barra de arriba… deben hablar el mismo idioma»;
// «un tris más de transparencia, que se vea como unas gafas»). La usan el panel, el modo agente, la barra que nace de
// la esfera (v3/cara/qml) y el dock (v3/dock: construir.sh y la actualización copian este archivo junto a Dock.qml).
// La barra de arriba es de Plasma: sus números están repetidos en sistema/debian/tema/plasma/generar.py (VIDRIO) y
// prueba_cara.py comprueba que sean los mismos.
//
// Los tokens (cámbialos aquí y en generar.py, nunca sueltos en cada pieza):
//   color     el tinte, un azul noche muy oscuro (el del panel que gustó el 23/11)
//   cuerpo    54 % con desenfoque: lo que no lleva letras (antes, de verdad, ~64 % en el panel y ~75 % en el modo
//             agente: la sombra caía DEBAJO del vidrio y lo oscurecía; ahora la sombra va solo por fuera)
//   lectura   66 % en total detrás de lo que se lee: el mínimo para que #D5DBE3 quede a ≥ 4,5:1 aun con una ventana
//             blanca detrás (blanco y #F2F4F7 desde el 57–60 %; medido el 24/11 con los nueve fondos y blanco puro)
//   sin desenfoque (efectos ligeros o KWin sin blur): 88 % y 93 %, para que se lea sobre lo nítido
//   filo      1 px blanco al 12 % alrededor y, arriba, una línea más clara en el centro (12 → 45 → 12 %)
//   brillo    blanco al 7 % arriba que se apaga en 22 px (no llega a lo escrito)
//   sombra    tres anillos negros (7, 10, 14 %; 8, 5 y 2 px) solo POR FUERA de la pieza
// Todo plano y fijo (rectángulos y degradados, sin sombreadores ni animaciones): 0 % de CPU quieto. El desenfoque lo
// hace KWin, solo detrás de la pieza (lo pide cada ventana con su región redondeada); nada de desenfoque en QML.
//
// En claro (lupa 4, punto 1; Tema.qml lo sabe en vivo): el cristal claro de la barra de arriba (generar.py,
// VIDRIO_CLARO): blanco frío 250,251,254 al 55 % el cuerpo y 56 % detrás de lo que se lee (93 % sin desenfoque), el
// filo de tinta casi invisible y el brillo blanco al 10 %. La sombra, más suave.
import QtQuick

Item {
    id: vi
    // con el desenfoque de KWin detrás (si no, más opaco)
    property bool desenfoque: true
    // toda la pieza se lee (barra, hojas de texto, piezas del modo agente): al nivel de lectura en toda ella
    property bool lectura: false
    // oscuro que ya hay debajo de la pieza (el velo del modo agente): se descuenta para llegar al mismo total
    property real debajo: 0
    property real radio: 18
    property real escala: 1          // la escala de quien la usa (el brillo mide 22 px a escala 1)
    property bool sombra: true
    readonly property bool claro: tema.claro
    Tema { id: tema }

    // ── tokens (oscuro; en claro, los de VIDRIO_CLARO) ──
    readonly property color tinte: claro ? tema.tinte : Qt.rgba(0.04, 0.05, 0.09, 1)
    readonly property real cuerpo: claro ? (desenfoque ? 0.55 : 0.88) : desenfoque ? 0.54 : 0.88
    readonly property real leer: claro ? (desenfoque ? 0.56 : 0.93) : desenfoque ? 0.66 : 0.93
    readonly property real total: lectura ? leer : cuerpo
    // lo que pinta esta pieza para que, con lo de debajo, quede «total»
    readonly property real alfa: Math.max(0, 1 - (1 - total) / Math.max(0.01, 1 - debajo))
    // la placa de lectura (detrás de lo escrito, sobre una pieza de cuerpo): cuerpo + placa = lectura
    readonly property color placa: Qt.rgba(tinte.r, tinte.g, tinte.b, 1 - (1 - leer) / (1 - cuerpo))

    Repeater {   // sombra: anillos por fuera (más anchos y tenues hacia fuera); su borde de dentro es el de la pieza
        model: vi.sombra && vi.desenfoque ? [{ d: 8, a: 0.07 }, { d: 5, a: 0.10 }, { d: 2, a: 0.14 }] : []
        Rectangle {
            required property var modelData
            x: -modelData.d; y: -modelData.d
            width: vi.width + 2 * modelData.d; height: vi.height + 2 * modelData.d
            radius: vi.radio + modelData.d
            color: "transparent"
            border.width: modelData.d
            border.color: Qt.rgba(0, 0, 0, modelData.a * (vi.claro ? 0.7 : 1))
        }
    }
    Rectangle {   // el tinte y el filo
        anchors.fill: parent
        radius: vi.radio
        color: Qt.rgba(vi.tinte.r, vi.tinte.g, vi.tinte.b, vi.alfa)
        border.width: 1
        border.color: tema.filo
    }
    Rectangle {   // brillo de arriba
        visible: vi.desenfoque
        x: 1; y: 1; width: Math.max(0, parent.width - 2); height: Math.min(parent.height / 2, Math.round(22 * vi.escala))
        radius: Math.max(0, vi.radio - 1)
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.rgba(1, 1, 1, vi.claro ? 0.10 : 0.07) }
            GradientStop { position: 1; color: Qt.rgba(1, 1, 1, 0) }
        }
    }
    Rectangle {   // el filo de arriba, más claro en el centro (el canto del vidrio)
        x: vi.radio; width: Math.max(0, parent.width - 2 * vi.radio); height: 1
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Qt.rgba(1, 1, 1, 0.12) }
            GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.45) }
            GradientStop { position: 1; color: Qt.rgba(1, 1, 1, 0.12) }
        }
    }
}
