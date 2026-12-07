// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el reproductor de BucleVideo.qml, en su propio archivo: es lo único que importa QtMultimedia, así
// un equipo sin ese módulo sigue con la imagen fija en vez de perder el protector entero.
// Un solo MediaPlayer en bucle (loops: Infinite, el mismo de los fondos vivos de Markai): el último cuadro se queda en
// pantalla hasta el primero del siguiente pase, sin fundido a negro (la opacidad solo sube una vez, al primer cuadro).
// Si en el equipo se viera un salto al volver al principio, el arreglo es alternar dos reproductores.
import QtQuick
import QtMultimedia

Item {
    id: b
    property url fuente
    property bool vivo: true
    property bool visto: false          // ya hubo un cuadro: desde aquí, siempre opaco
    readonly property bool cubre: salida.opacity >= 1   // ya tapa la imagen fija (que entonces deja de pintarse)
    signal fallo()

    function decidir() {
        if (b.fuente.toString() === "") return
        if (b.vivo && b.visible) reproductor.play()
        else reproductor.pause()        // quieto: el último cuadro se queda, cero descodificación
    }
    onVivoChanged: decidir()
    onVisibleChanged: decidir()
    onFuenteChanged: decidir()

    MediaPlayer {
        id: reproductor
        source: b.fuente
        loops: MediaPlayer.Infinite
        videoOutput: salida
        audioOutput: null               // los vídeos no traen audio
        onPlaybackStateChanged: if (playbackState === MediaPlayer.PlayingState) b.visto = true
        onErrorOccurred: (error, texto) => {
            if (typeof puente !== "undefined") puente.log("protector: el vídeo no se pudo reproducir (" + texto + ")")
            b.fallo()
        }
    }
    VideoOutput {
        id: salida
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectCrop
        opacity: b.visto ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
    }
}
