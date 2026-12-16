// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · página «Internet» del instalador (v3). Calamares 3.3 no trae página de wifi: esta enseña si hay
   conexión y, si no, las redes wifi que se ven; la clave se escribe aquí mismo. Lo hace eleccion-instalador.py
   (127.0.0.1) con NetworkManager, y el paso networkcfg de Calamares copia la red al sistema instalado.
   Sin internet también se instala: lo que la necesite, Markai lo hace después. */
import QtQuick 2.15
import QtQuick.Layouts 1.15
import "Textos.js" as T

Rectangle {
    id: pagina
    color: "#FFFFFF"
    property bool cargando: true
    property bool conectado: false
    property bool recordar: false   // conectado, pero la clave no está en el sistema: se pide una vez
    property string ssid: ""        // la red de ese perfil (el nombre del perfil puede ser otro: «Casa 1»)
    property string nombre: ""
    property var redes: []
    property string elegida: ""
    property bool conectando: false
    property string aviso: ""

    // Calamares 3.3 no deja escribir en Global desde QML: todo pasa por eleccion-instalador.py (127.0.0.1)
    function pedir(metodo, ruta, cuerpo, alAcabar) {
        var x = new XMLHttpRequest()
        x.onreadystatechange = function () {
            if (x.readyState !== XMLHttpRequest.DONE) return
            var datos = null
            try { datos = JSON.parse(x.responseText) } catch (e) { datos = null }
            alAcabar(x.status, datos)
        }
        x.open(metodo, "http://127.0.0.1:8771" + ruta)
        if (cuerpo) { x.setRequestHeader("Content-Type", "application/json"); x.send(JSON.stringify(cuerpo)) }
        else x.send()
    }
    function mirar() {
        cargando = true
        pedir("GET", "/red", null, function (codigo, d) {
            cargando = false
            if (codigo !== 200 || !d) { redes = []; return }
            conectado = d.conectado; nombre = d.nombre || ""; redes = d.redes || []; recordar = !!d.recordar
            ssid = d.ssid || nombre
            if (recordar) { elegida = ssid; Qt.callLater(function () { aviso = "" }) }
        })
    }
    function conectar(red, clave) {
        conectando = true; aviso = ""
        pedir("POST", "/", { clave: "wifi", valor: { red: red, clave: clave } }, function (codigo, d) {
            conectando = false
            if (codigo === 200 && d && d.ok) { elegida = ""; mirar() }
            else aviso = T.t("No he podido conectar con «") + red + T.t("». Revisa la clave y prueba otra vez.")
        })
    }
    Component.onCompleted: mirar()
    function onActivate() { mirar() }
    function onLeave() {}

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 44
        spacing: 16

        Text {
            text: T.t("Internet")
            color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 40; font.weight: Font.Bold; font.letterSpacing: -0.8
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: pagina.cargando ? T.t("Mirando la conexión…")
                : pagina.recordar ? T.t("Ya tienes internet con «") + pagina.ssid + T.t("». Escribe su clave una vez para que el equipo instalado la recuerde (o sigue y la pones después).")
                : pagina.conectado ? T.t("Ya tienes internet") + (pagina.nombre === "cable" ? T.t(" por cable.") : pagina.nombre ? T.t(" con «") + pagina.nombre + T.t("».") : ".")
                                     + T.t(" Puedes seguir.")
                : T.t("Conéctate para dejarlo todo listo al instalar. Sin internet también se instala: lo que falte lo hago después.")
            color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 17
        }

        // La esfera en verde cuando hay conexión: una señal clara, sin tecnicismos
        Rectangle {
            visible: pagina.conectado && !pagina.recordar && !pagina.cargando
            Layout.topMargin: 10
            implicitWidth: 72; implicitHeight: 72; radius: 36
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#C9DCF5" }
                GradientStop { position: 0.5; color: "#7FB0E8" }
                GradientStop { position: 1.0; color: "#2D6BD6" }
            }
            Text { anchors.centerIn: parent; text: "✓"; color: "#FFFFFF"; font.pixelSize: 34; font.weight: Font.Bold }
        }

        // Las redes wifi que se ven (las mejores primero)
        Flickable {
            visible: (!pagina.conectado || pagina.recordar) && !pagina.cargando
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentHeight: lista.implicitHeight
            ColumnLayout {
                id: lista
                width: parent.width
                spacing: 10
                Text {
                    visible: pagina.redes.length === 0
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: T.t("No veo ninguna red wifi. Puedes enchufar un cable o seguir sin internet.")
                    color: "#6A6A6A"; font.family: "Schibsted Grotesk"; font.pixelSize: 16
                }
                Repeater {
                    // con «recordar», solo su red; si no se ve en la lista (oculta…), todas
                    model: pagina.recordar && pagina.redes.some(function (r) { return r.red === pagina.ssid })
                           ? pagina.redes.filter(function (r) { return r.red === pagina.ssid }) : pagina.redes
                    delegate: Rectangle {
                        id: fila
                        required property var modelData
                        readonly property bool abierta: pagina.elegida === modelData.red
                        Layout.fillWidth: true
                        implicitHeight: abierta ? 128 : 56
                        radius: 14
                        color: abierta ? "#F5F5F5" : "#FFFFFF"
                        border.color: abierta ? "#000000" : "#E5E5E5"; border.width: abierta ? 2 : 1
                        Text {
                            x: 18; y: 17
                            text: fila.modelData.red
                            color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.Medium
                        }
                        Text {
                            anchors { right: parent.right; rightMargin: 18 }
                            y: 19
                            text: (fila.modelData.segura ? T.t("con clave · ") : T.t("abierta · "))
                                  + (fila.modelData.senal > 66 ? T.t("muy buena") : fila.modelData.senal > 33 ? T.t("buena") : T.t("débil"))
                            color: "#6A6A6A"; font.family: "Schibsted Grotesk"; font.pixelSize: 14
                        }
                        MouseArea {
                            anchors { left: parent.left; right: parent.right; top: parent.top }
                            height: 56
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                pagina.aviso = ""
                                if (!fila.modelData.segura) { pagina.conectar(fila.modelData.red, ""); return }
                                pagina.elegida = fila.abierta ? "" : fila.modelData.red
                                if (pagina.elegida) campo.forceActiveFocus()
                            }
                        }
                        RowLayout {
                            visible: fila.abierta
                            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 14 }
                            spacing: 10
                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: 46; radius: 12
                                color: "#FFFFFF"; border.color: "#BDBDBD"; border.width: 1
                                TextInput {
                                    id: campo
                                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14
                                    verticalAlignment: TextInput.AlignVCenter
                                    echoMode: verClave.ver ? TextInput.Normal : TextInput.Password
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 17
                                    onAccepted: if (text.length > 0) pagina.conectar(fila.modelData.red, text)
                                    Text {
                                        visible: campo.text.length === 0
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: T.t("Clave del wifi")
                                        color: "#9E9E9E"; font: campo.font
                                    }
                                }
                            }
                            Text {
                                id: verClave
                                property bool ver: false
                                text: ver ? T.t("Ocultar") : T.t("Ver")
                                color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 15
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: verClave.ver = !verClave.ver }
                            }
                            Rectangle {
                                implicitWidth: 128; implicitHeight: 46; radius: 23
                                color: pagina.conectando ? "#6A6A6A" : "#000000"
                                Text {
                                    anchors.centerIn: parent
                                    text: pagina.conectando ? T.t("Conectando…") : T.t("Conectar")
                                    color: "#FFFFFF"; font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.Medium
                                }
                                MouseArea {
                                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                    enabled: !pagina.conectando
                                    onClicked: if (campo.text.length > 0) pagina.conectar(fila.modelData.red, campo.text)
                                }
                            }
                        }
                    }
                }
            }
        }
        Text {
            visible: pagina.aviso !== ""
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: pagina.aviso
            color: "#B00020"; font.family: "Schibsted Grotesk"; font.pixelSize: 15
        }
        Text {
            visible: !pagina.conectado && !pagina.cargando
            text: T.t("Buscar otra vez")
            color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.underline: true
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: pagina.mirar() }
        }
        Item { Layout.fillHeight: true; visible: (pagina.conectado && !pagina.recordar) || pagina.cargando }
    }
}
