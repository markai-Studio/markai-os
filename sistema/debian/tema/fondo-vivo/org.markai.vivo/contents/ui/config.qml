// SPDX-License-Identifier: GPL-3.0-or-later
// Ajustes: cuál de los nueve se mueve. Una cuadrícula con su imagen fija y su nombre.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "fondos.js" as Fondos

ColumnLayout {
    id: raiz
    property string cfg_Video: "contraluz"
    property string cfg_VideoDefault: "contraluz"

    GridView {
        id: cuadricula
        Layout.fillWidth: true
        Layout.preferredHeight: cellHeight * 3 + 8
        cellWidth: Math.floor(width / 3)
        cellHeight: Math.round(cellWidth * 9 / 16) + Kirigami.Units.gridUnit * 2
        model: Fondos.LISTA
        interactive: false
        delegate: Item {
            width: cuadricula.cellWidth
            height: cuadricula.cellHeight
            readonly property bool marcado: raiz.cfg_Video === modelData[0]
            Rectangle {
                id: marco
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 6 }
                height: Math.round(width * 9 / 16)
                radius: 8
                color: "transparent"
                border.width: marcado ? 3 : 0
                border.color: Kirigami.Theme.highlightColor
                Image {
                    anchors { fill: parent; margins: marcado ? 3 : 0 }
                    source: Fondos.fija(modelData[0])
                    sourceSize.width: 320
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                }
            }
            QQC2.Label {
                anchors { top: marco.bottom; topMargin: 4; horizontalCenter: parent.horizontalCenter }
                text: modelData[1]
                font.bold: marcado
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: raiz.cfg_Video = modelData[0] }
        }
    }
}
