// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · los colores de Markai en claro y en oscuro (lupa 4, punto 1; JC 30/11: «diseña cristal claro»). Todo
// lo que dibuja Markai (dock, inicio, panel, barra, modo agente, bienvenida) toma de aquí el tinte del vidrio, el
// texto y los resaltes: nunca colores sueltos en cada pieza (prueba_cara.py lo comprueba).
// Cada pieza que pinta lleva su `Tema { id: tema }` (es solo un QtObject: no dibuja nada y no gasta).
//
// `claro` sigue el esquema de color elegido EN VIVO: lo que diga Qt (styleHints.colorScheme, que el tema de KDE
// actualiza al cambiar el esquema) y, si no lo sabe, la luz del fondo de la paleta (la de kdeglobals: MarkaiClaro o
// Markai). Al cambiar de claro a oscuro en Preferencias, todo cambia sin reiniciar nada.
//
// Oscuro: el vidrio azul noche de siempre (Vidrio.qml). Claro: el mismo cristal claro de la barra de arriba
// (sistema/debian/tema/plasma/generar.py, VIDRIO_CLARO): blanco frío 250,251,254 al 55–56 %, texto #0A0D17,
// secundario #1E2330 (5,6:1 y 4,6:1 aun con negro detrás), lo elegido en el azul de Markai (MarkaiClaro.colors).
import QtQuick

QtObject {
    id: t
    property SystemPalette paleta: SystemPalette { colorGroup: SystemPalette.Active }
    // Qt.ColorScheme: 0 sin saber, 1 claro, 2 oscuro (Qt 6.5+; antes no existe y manda la paleta)
    readonly property int esquema: Qt.styleHints && Qt.styleHints.colorScheme !== undefined ? Qt.styleHints.colorScheme : 0
    readonly property bool claro: esquema === 1 || (esquema !== 2 && paleta.window.hslLightness > 0.5)

    // ── el vidrio ──
    readonly property color tinte: claro ? Qt.rgba(250 / 255, 251 / 255, 254 / 255, 1) : Qt.rgba(0.04, 0.05, 0.09, 1)
    // el filo de alrededor: blanco casi invisible en oscuro; tinta casi invisible en claro (como generar.py)
    readonly property color filo: claro ? Qt.rgba(0.04, 0.05, 0.09, 0.12) : Qt.rgba(1, 1, 1, 0.12)
    // ── el texto ──
    readonly property color fuerte: claro ? "#0A0D17" : "#FFFFFF"       // títulos y lo que se pulsa
    readonly property color texto: claro ? "#0A0D17" : "#F2F4F7"        // el texto normal
    readonly property color secundario: claro ? "#1E2330" : "#D5DBE3"   // lo de debajo (≥ 4,5:1 en los dos)
    readonly property color tenue: claro ? "#1E2330" : "#AEB6C2"        // lo más callado (en claro, el mismo mínimo)
    // ── el azul de Markai ──
    readonly property color acento: claro ? "#2D6BD6" : "#7FB0E8"       // lo elegido, el foco, los anillos
    readonly property color acentoTexto: claro ? "#091B47" : "#C4DCF5"  // un enlace o un texto azul (≥ 4,5:1)
    readonly property color seleccion: claro ? Qt.rgba(45 / 255, 107 / 255, 214 / 255, 0.28) : "#5A5A5A"
    // el botón principal va lleno: blanco en oscuro, tinta en claro; lo de encima, al revés
    readonly property color lleno: claro ? "#0A0D17" : "#FFFFFF"
    readonly property color llenoPulsado: claro ? "#2A303E" : "#D9DCE1"
    readonly property color sobreLleno: claro ? "#FFFFFF" : "#0A0A0C"
    readonly property color sobreAcento: claro ? "#FFFFFF" : "#0B1E4A"   // el ✓ sobre un círculo de acento
    // ── otros ──
    readonly property color campo: claro ? Qt.rgba(1, 1, 1, 0.85) : "#1D1F24"   // dentro de un campo de texto
    readonly property color apagado: claro ? "#B5BCC7" : "#3A4250"              // un punto o un paso sin hacer
    readonly property color escuchaFondo: "#2634C759"    // la píldora «En conversación» al pasar el ratón (verde de escucha)
    readonly property color escuchaFilo: "#8034C759"     // su borde
    readonly property color escucha: "#34C759"           // su punto con el micro abierto
    readonly property color escuchaTenue: "#6634C759"    // su punto mientras Markai habla
    readonly property color escuchaTexto: claro ? "#196932" : "#D5F5DE"   // su texto (≥ 4,5:1 sobre el vidrio)
    readonly property color bien: claro ? "#196932" : "#7FD1A8"                 // el ✓ de lo hecho
    readonly property color nota: claro ? "#7A5410" : "#D8C3A0"                 // las notas (arena)
    readonly property color notaTexto: claro ? "#5A3D0E" : "#EADDC8"

    // El vidrio con una opacidad dada (placas, menús, rótulos). En claro, nunca por debajo del 55 %: es lo mínimo
    // para que el texto oscuro se lea con algo negro detrás.
    function vidrio(a) {
        return claro ? Qt.rgba(250 / 255, 251 / 255, 254 / 255, Math.max(0.55, a)) : Qt.rgba(0.04, 0.05, 0.09, a)
    }
    // El velo de pantalla completa (modo agente, bienvenida): oscurece en oscuro, aclara en claro
    function velo(a) { return claro ? Qt.rgba(0.96, 0.97, 0.99, a) : Qt.rgba(0.02, 0.03, 0.06, a) }
    function notaA(a) { return claro ? Qt.rgba(122 / 255, 84 / 255, 16 / 255, a) : Qt.rgba(216 / 255, 195 / 255, 160 / 255, a) }
    // Resaltes, bordes y rayas: blanco al «a» en oscuro, tinta al «a» en claro
    function tinta(a) { return claro ? Qt.rgba(0.04, 0.05, 0.09, a) : Qt.rgba(1, 1, 1, a) }
    // El acento con transparencia (fondos de lo elegido, anillos suaves)
    function acentoA(a) { return claro ? Qt.rgba(45 / 255, 107 / 255, 214 / 255, a) : Qt.rgba(127 / 255, 176 / 255, 232 / 255, a) }
}
