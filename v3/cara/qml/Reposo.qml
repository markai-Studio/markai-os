// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el protector de pantalla temporal (JC 20/11: «no hay protector de pantalla antes de suspender»).
//
// Lo pide el núcleo (v3/nucleo/reposo.py) cuando KWin avisa de que nadie toca nada desde hace N minutos (2 de serie,
// siempre antes de que Plasma oscurezca, bloquee o suspenda). Nunca con la pantalla bloqueada: el núcleo lo mira antes
// y cada 5 s mientras se ve. No retrasa ni inhibe nada de Plasma: es una ventana más, y el bloqueo la tapa.
// Cualquier tecla, clic, rueda o movimiento del ratón lo quita al momento (y el núcleo también lo quita al volver).
//
// Esta ventana solo pone el marco: a pantalla completa, fundido de entrada y lo que lo quita. Lo que se ve es un
// archivo aparte, uno por protector:  Protector<Nombre>.qml. Los de diseño (JC 22/11): ProtectorOnde.qml (el de serie,
// un shader vivo), ProtectorCorona.qml y ProtectorRisonanza.qml (bucles de vídeo, BucleVideo.qml); y ProtectorEsfera.qml,
// el primero. Para añadir otro: un Protector<Nombre>.qml nuevo y su nombre en reposo.PROTECTORES. Recibe:
//     property string fondo     la imagen del escritorio (file://…) o «» si no hay; se pone oscurecida debajo
//     property bool ligero      equipo sin gráfica: sin shaders (lo mismo que puente.ligero)
//     property bool vivo        false tras «maximo» minutos: que se quede quieto (cero cuadros)
// Reglas de gasto (optimizar-efectos): como mucho ~15 cuadros/s con un solo Timer (nada de animaciones a 60/s
// sin parar), sin desenfoques ni sombras en vivo, imágenes con sourceSize del tamaño de la pantalla.
// Se elige diciendo «pon el protector Corona» o desde «configura» (reposo.elegir → ~/.config/markai/protector.json
// {"cual": "Onde"}); si el archivo no carga, sale el de la esfera. Con la pantalla apagada por Plasma, el núcleo manda
// «quieto» (quieto() aquí): el protector deja de animarse (cero cuadros, el vídeo en pausa).
//
// ReposoCapa.qml es esta misma ventana como capa de Plasma (layer-shell, por encima de todo, también del dock y
// la barra); si esa importación no está en el equipo, Cara.qml carga esta, a pantalla completa normal.
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: r
    property string cual: "Onde"
    property string fondo: ""
    property bool ligero: false
    property bool capa: false
    readonly property int maximo: 15     // minutos animado; luego quieto (para entonces Plasma ya oscureció)
    signal quitar()

    visible: false
    transientParent: null      // ventana propia, no hija de la barra
    color: "#000000"
    flags: Qt.FramelessWindowHint
    title: T.t("Markai · reposo")
    width: Screen.width > 0 ? Screen.width : 1366
    height: Screen.height > 0 ? Screen.height : 768

    function mostrar() {
        if (capa) visible = true
        else showFullScreen()
        requestActivate()
        entra.start()
        armado.start()
        cansado.start()
        foco.forceActiveFocus()
    }

    // los primeros 0,8 s no cuentan: al aparecer, el ratón «entra» en la ventana sin que nadie lo mueva
    property bool listo: false
    Timer { id: armado; interval: 800; onTriggered: r.listo = true }
    Timer { id: cansado; interval: r.maximo * 60000; onTriggered: if (contenido.item) contenido.item.vivo = false }
    function tocado() { if (r.listo) r.quitar() }
    function quieto() { cansado.stop(); if (contenido.item) contenido.item.vivo = false }

    Item {
        id: foco
        anchors.fill: parent
        focus: true
        opacity: 0
        NumberAnimation on opacity { id: entra; running: false; to: 1; duration: 1200; easing.type: Easing.InOutQuad }
        Keys.onPressed: (e) => { e.accepted = true; r.quitar() }   // una tecla siempre lo quita (también al principio)

        Loader {
            id: contenido
            anchors.fill: parent
            source: "Protector" + r.cual + ".qml"
            onStatusChanged: if (status === Loader.Error && source.toString().indexOf("ProtectorEsfera") < 0) {
                puente.log("Protector" + r.cual + ".qml no cargó: sale el de la esfera")
                source = "ProtectorEsfera.qml"
            }
            onLoaded: { item.fondo = r.fondo; item.ligero = r.ligero }
        }

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.AllButtons
            cursorShape: Qt.BlankCursor
            property point desde: Qt.point(-1, -1)
            onPositionChanged: (m) => {
                if (desde.x < 0 || !r.listo) { desde = Qt.point(m.x, m.y); return }
                if (Math.abs(m.x - desde.x) + Math.abs(m.y - desde.y) > 12) r.tocado()   // un temblor no cuenta
            }
            onPressed: r.quitar()
            onWheel: r.quitar()
        }
    }
}
