// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · un bucle de vídeo de diseño para los protectores (Corona, Risonanza y la reserva de Onde; JC 22/11).
// No es un protector (no empieza por «Protector»): lo usan ProtectorCorona.qml, ProtectorRisonanza.qml y ProtectorOnde.qml.
//
// Debajo, la imagen fija de la escena (protectores/<nombre>.jpg): es lo primero que se ve y lo que queda si no hay vídeo.
// Encima, el vídeo (BucleReproductor.qml, aparte: si QtMultimedia no está en el equipo, ese archivo no carga y se queda
// la imagen con un acercamiento muy lento). Los vídeos son H.264 (el Asus no descodifica H.265 por hardware), sin audio,
// en bucle exacto: protectores/<nombre>-768.mp4 para pantallas de hasta 900 px de alto (el Asus: 1366×768, la mitad de
// píxeles que descodificar) y <nombre>-1080.mp4 para las demás.
// Gasto (optimizar-efectos): el vídeo va a 30 cuadros/s y se pausa con «vivo» = false (tras «maximo» minutos o con la
// pantalla apagada); con «ligero» (equipo sin gráfica) solo la imagen, quieta: cero cuadros.
import QtQuick
import QtQuick.Window

Item {
    id: v
    property string nombre: "corona"
    property bool grande: true          // hay versión de 1080 (Onde, como reserva, solo trae la de 768)
    property bool vivo: true
    property bool ligero: false
    readonly property bool chica: !grande || height * Screen.devicePixelRatio <= 900
    property bool sinVideo: ligero
    readonly property bool enVideo: video.status === Loader.Ready && !!video.item && video.item.cubre === true

    Rectangle { anchors.fill: parent; color: "black" }

    // la imagen fija; sin vídeo (y con gráfica), un acercamiento muy lento a ~15 cuadros/s (una sola textura)
    property real t: 0
    Image {
        id: fijo
        anchors.fill: parent
        source: Qt.resolvedUrl("protectores/" + v.nombre + ".jpg")
        fillMode: Image.PreserveAspectCrop
        sourceSize: Qt.size(v.width, v.height)
        asynchronous: true
        cache: false
        smooth: true
        visible: !v.enVideo
        scale: 1 + 0.025 * (1 - Math.cos(v.t))
    }
    Timer {
        interval: 66
        repeat: true
        running: v.sinVideo && !v.ligero && v.vivo && v.visible
        onTriggered: v.t += 0.066 * 2 * Math.PI / 40      // ida y vuelta en 40 s
    }

    Loader {
        id: video
        anchors.fill: parent
        active: !v.sinVideo
        source: "BucleReproductor.qml"
        onStatusChanged: if (status === Loader.Error) {
            if (typeof puente !== "undefined") puente.log("protector: sin QtMultimedia; " + v.nombre + " con la imagen fija")
            v.sinVideo = true
        }
        onLoaded: {
            item.vivo = Qt.binding(function () { return v.vivo })
            item.fuente = Qt.binding(function () {
                return Qt.resolvedUrl("protectores/" + v.nombre + "-" + (v.chica ? "768" : "1080") + ".mp4")
            })
            item.fallo.connect(function () { v.sinVideo = true })
        }
    }
}
