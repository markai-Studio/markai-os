// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · página «¿Para qué lo vas a usar?» (JC, 29/10; kit 3.2): paquetes de programas por uso, todo de fuentes
   oficiales y gratuito. Lo elegido va a eleccion-instalador.py (lista de ids) y lo instala el paso «markai» si hay
   internet. Las listas de programas viven en el paso «markai» (main.py), no aquí. */
import QtQuick 2.15
import QtQuick.Layouts 1.15
import "Textos.js" as T

Rectangle {
    id: pagina
    color: "#FFFFFF"
    property var elegidos: ["casa"]

    // Calamares 3.3 no deja escribir en Global desde QML: lo elegido va a eleccion-instalador.py (127.0.0.1)
    function enviar(clave, valor) {
        var x = new XMLHttpRequest()
        x.open("POST", "http://127.0.0.1:8771/")
        x.setRequestHeader("Content-Type", "application/json")
        x.send(JSON.stringify({ clave: clave, valor: valor }))
    }
    function cambiar(id) {
        var lista = elegidos.filter(function (x) { return x !== id })
        if (lista.length === elegidos.length) lista.push(id)
        elegidos = lista
        enviar("uso", elegidos)
    }
    Component.onCompleted: enviar("uso", elegidos)
    function onActivate() { enviar("uso", elegidos) }
    function onLeave() { enviar("uso", elegidos) }

    readonly property var usos: [
        { id: "casa", nombre: T.t("Casa"), texto: T.t("Documentos, hojas de cálculo, presentaciones y un reproductor para cualquier video.") },
        { id: "trabajo", nombre: T.t("Trabajo y empresa"), texto: T.t("Oficina completa, correo, impresoras y escáner, carpetas compartidas, VPN y escritorio remoto.") },
        { id: "creatividad", nombre: T.t("Creatividad"), texto: T.t("Fotos, dibujo, ilustración y edición de video.") },
        { id: "ocio", nombre: T.t("Ocio"), texto: T.t("Libros electrónicos, juegos sencillos y todo tipo de video y música.") },
        { id: "tecnico", nombre: T.t("Técnico"), texto: T.t("Máquinas virtuales, herramientas de red y control de versiones.") }
    ]

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 44
        spacing: 16

        Text {
            text: T.t("¿Para qué lo vas a usar?")
            color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 40; font.weight: Font.Bold; font.letterSpacing: -0.8
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: T.t("Marca lo que quieras y lo dejo instalado. Necesita internet; si ahora no hay, me lo pides después.")
            color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 17
        }

        GridLayout {
            columns: 2
            columnSpacing: 12
            rowSpacing: 12
            Layout.fillWidth: true
            Layout.topMargin: 6
            Repeater {
                model: pagina.usos
                delegate: Rectangle {
                    id: tarjeta
                    required property var modelData
                    readonly property bool marcado: pagina.elegidos.indexOf(modelData.id) >= 0
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    implicitHeight: Math.max(92, columna.implicitHeight + 32)
                    radius: 16
                    color: marcado ? "#F5F5F5" : "#FFFFFF"
                    border.color: marcado ? "#000000" : "#E5E5E5"; border.width: marcado ? 2 : 1
                    Accessible.name: modelData.nombre
                    Rectangle {
                        id: marca
                        x: 18; y: 18
                        width: 22; height: 22; radius: 11
                        color: tarjeta.marcado ? "#000000" : "#FFFFFF"
                        border.color: "#000000"; border.width: 1.5
                        Text { anchors.centerIn: parent; visible: tarjeta.marcado; text: "✓"; color: "#FFFFFF"; font.pixelSize: 13; font.weight: Font.Bold }
                    }
                    Column {
                        id: columna
                        anchors { left: marca.right; leftMargin: 14; right: parent.right; rightMargin: 18; top: parent.top; topMargin: 16 }
                        spacing: 4
                        Text { text: tarjeta.modelData.nombre; color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.Bold }
                        Text { text: tarjeta.modelData.texto; width: parent.width; wrapMode: Text.Wrap; color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 14 }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: pagina.cambiar(tarjeta.modelData.id) }
                }
            }
        }
        Item { Layout.fillHeight: true }
    }
}
