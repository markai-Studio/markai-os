// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · página «Tu equipo» del instalador (fase 4, kit 3.2): lo que equipo-instalador.py ha visto y lo que
   Markai hace con ello. Lo elegido va a eleccion-instalador.py y lo aplica el paso «markai» al final.
   NVIDIA y la IA más lista no se instalan aquí: Markai los ofrece al primer arranque, con el sistema ya funcionando
   (JC, 28/10). Aquí solo se avisa. */
import QtQuick 2.15
import QtQuick.Layouts 1.15
import "Textos.js" as T
import io.calamares.core 1.0
import "equipo.js" as Equipo

Rectangle {
    id: pagina
    color: "#FFFFFF"
    readonly property var d: Equipo.datos
    property bool terceros: true
    property string efectos: d.efectos

    // Calamares 3.3 no deja escribir en Global desde QML: lo elegido va a eleccion-instalador.py (127.0.0.1)
    function enviar(clave, valor) {
        var x = new XMLHttpRequest()
        x.open("POST", "http://127.0.0.1:8771/")
        x.setRequestHeader("Content-Type", "application/json")
        x.send(JSON.stringify({ clave: clave, valor: valor }))
    }
    function guardar() { enviar("equipo", { "terceros": terceros, "efectos": efectos }) }
    Component.onCompleted: guardar()
    onTercerosChanged: guardar()
    onEfectosChanged: guardar()
    function onActivate() { guardar() }
    function onLeave() { guardar() }

    component Etiqueta: Text {
        color: "#6A6A6A"
        font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.Medium
        font.letterSpacing: 1.2; font.capitalization: Font.AllUppercase
    }
    component Dato: Rectangle {
        property string titulo
        property string valor
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        implicitHeight: 76
        radius: 16
        color: "#F5F5F5"
        Column {
            anchors.fill: parent; anchors.margins: 16
            spacing: 6
            Etiqueta { text: titulo }
            Text {
                text: valor; width: parent.width; elide: Text.ElideRight
                color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 17; font.weight: Font.Medium
            }
        }
    }
    // Una opción que se marca con un clic (sin los controles del sistema: así se ve igual en todos los equipos)
    component Opcion: Rectangle {
        id: opcion
        property bool marcada
        property string titulo
        property string texto
        signal cambiada()
        Layout.fillWidth: true
        implicitHeight: col.implicitHeight + 32
        radius: 16
        color: marcada ? "#F5F5F5" : "#FFFFFF"
        border.color: marcada ? "#000000" : "#E5E5E5"; border.width: marcada ? 2 : 1
        Rectangle {
            id: marca
            x: 18; y: 18
            width: 22; height: 22; radius: 11
            color: opcion.marcada ? "#000000" : "#FFFFFF"
            border.color: "#000000"; border.width: 1.5
            Text { anchors.centerIn: parent; visible: opcion.marcada; text: "✓"; color: "#FFFFFF"; font.pixelSize: 13; font.weight: Font.Bold }
        }
        Column {
            id: col
            anchors { left: marca.right; leftMargin: 14; right: parent.right; rightMargin: 18; top: parent.top; topMargin: 16 }
            spacing: 4
            Text { text: opcion.titulo; color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.Bold }
            Text { text: opcion.texto; width: parent.width; wrapMode: Text.Wrap; color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 15 }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: opcion.cambiada() }
    }
    component Aviso: Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 16
        textFormat: Text.StyledText
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 44
        spacing: 16

        Text {
            text: T.t("He mirado tu equipo.")
            color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 40; font.weight: Font.Bold; font.letterSpacing: -0.8
        }

        RowLayout {
            spacing: 12
            Layout.fillWidth: true
            Dato { titulo: T.t("Procesador"); valor: T.t(pagina.d.procesador) }
            Dato { titulo: T.t("Memoria"); valor: pagina.d.memoria_gb + " GB" }
            Dato { titulo: T.t("Gráfica"); valor: pagina.d.graficas.map(T.t).join(" · ") }
        }

        Opcion {
            Layout.topMargin: 8
            marcada: pagina.terceros
            titulo: T.t("Lo que le falta a este equipo")
            texto: T.t("Los controladores para el wifi, el sonido y la gráfica") +
                   (pagina.d.controladores.length ? " (" + pagina.d.controladores.length + T.t(" paquetes)") : "") +
                   T.t(", y la tienda de aplicaciones Flathub. Con internet se instala ahora; si no hay, Markai te lo ofrece al arrancar.")
            onCambiada: pagina.terceros = !pagina.terceros
        }

        Etiqueta { text: T.t("Efectos"); Layout.topMargin: 8 }
        RowLayout {
            spacing: 12
            Layout.fillWidth: true
            Opcion {
                Layout.preferredWidth: 1
                marcada: pagina.efectos === "completos"
                titulo: T.t("Completos") + (pagina.d.efectos === "completos" ? T.t(" · los mejores aquí") : "")
                texto: T.t("La esfera respira y todo se mueve. Para equipos con tarjeta gráfica.")
                onCambiada: pagina.efectos = "completos"
            }
            Opcion {
                Layout.preferredWidth: 1
                marcada: pagina.efectos === "ligeros"
                titulo: T.t("Ligeros") + (pagina.d.efectos === "ligeros" ? T.t(" · los mejores aquí") : "")
                texto: T.t("Igual de bonito, con menos movimiento. Deja toda la fuerza para Markai.")
                onCambiada: pagina.efectos = "ligeros"
            }
        }

        Aviso {
            Layout.topMargin: 6
            visible: pagina.d.ia_mejor !== null
            text: pagina.d.ia_mejor ? T.t("<b>Tu equipo da para una IA más lista</b> (la ") + T.t(pagina.d.ia_mejor.nivel) + ", " +
                  T.decimal(pagina.d.ia_mejor.descarga_gb) + T.t(" GB). Markai te la ofrecerá al arrancar; mientras, usa la que viene incluida.") : ""
        }
        Aviso {
            visible: pagina.d.nvidia
            text: T.t("<b>Tarjeta NVIDIA:</b> Markai te ofrecerá su controlador al arrancar, con el sistema ya funcionando.")
        }
        Item { Layout.fillHeight: true }
    }
}
