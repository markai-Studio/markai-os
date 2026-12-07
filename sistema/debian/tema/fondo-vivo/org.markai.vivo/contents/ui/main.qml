// SPDX-License-Identifier: GPL-3.0-or-later
// Markai en movimiento · el fondo en bucle, ligero: 1080p H.264 (lo descodifica la gráfica si puede) y quieto
// cuando no se ve (una ventana maximizada o a pantalla completa lo tapa). Debajo, la imagen fija del mismo fondo:
// lo primero que se ve y lo que queda si el video no puede reproducirse.
import QtQuick
import QtMultimedia
import org.kde.plasma.plasmoid
import org.kde.taskmanager as TaskManager
import "fondos.js" as Fondos

WallpaperItem {
    id: raiz
    readonly property string elegido: raiz.configuration.Video || "contraluz"
    property int tapan: 0

    Image {
        anchors.fill: parent
        source: Fondos.fija(raiz.elegido)
        fillMode: Image.PreserveAspectCrop
        sourceSize: Qt.size(raiz.width, raiz.height)
        asynchronous: true
    }

    MediaPlayer {
        id: reproductor
        source: Fondos.video(raiz.elegido)
        loops: MediaPlayer.Infinite
        videoOutput: salida
        audioOutput: null
        Component.onCompleted: raiz.decidir()
        onSourceChanged: raiz.decidir()
    }

    VideoOutput {
        id: salida
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectCrop
        opacity: reproductor.playbackState === MediaPlayer.PlayingState ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
    }

    function decidir() {
        if (tapan > 0) reproductor.pause()
        else reproductor.play()
    }
    onTapanChanged: decidir()

    TaskManager.VirtualDesktopInfo { id: escritorios }
    TaskManager.ActivityInfo { id: actividades }
    TaskManager.TasksModel {
        id: tareas
        filterByVirtualDesktop: true
        filterByActivity: true
        filterByScreen: false
        filterHidden: true
        filterMinimized: true
        virtualDesktop: escritorios.currentDesktop
        activity: actividades.currentActivity
        groupMode: TaskManager.TasksModel.GroupDisabled
    }
    Instantiator {
        model: tareas
        delegate: QtObject {
            readonly property bool tapa: model.IsMaximized === true || model.IsFullScreen === true
            onTapaChanged: raiz.tapan += tapa ? 1 : -1
            Component.onCompleted: if (tapa) raiz.tapan += 1
            Component.onDestruction: if (tapa) raiz.tapan = Math.max(0, raiz.tapan - 1)
        }
    }
}
