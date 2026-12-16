// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · página «Tu IA» del instalador (v3; JC, 01/11: IA gratis también para quien no tiene llave, nada que
   cobre sin verse, sin OpenRouter). Tres caminos: gratis con la cuenta de la persona (Groq; Gemini como segunda
   opción, con el aviso honesto de que en gratis entrena con lo que dices), su propia llave de pago (con tope al
   mes) o más tarde. La página abre la web del proveedor en el navegador de la prueba, la persona crea la llave y la
   pega (o pulsa «Pegar» y se lee del portapapeles). eleccion-instalador.py la comprueba con una petición que no
   gasta y la guarda aparte (nunca en el registro); al entrar por primera vez pasa al llavero de la persona. */
import QtQuick 2.15
import QtQuick.Layouts 1.15
import "Textos.js" as T

Rectangle {
    id: pagina
    color: "#FFFFFF"
    property string modo: "luego"        // gratis | propia | luego
    property string gratis: "groq"       // groq | gemini
    property string propia: "claude"     // claude | openai | otro
    property string estado: ""           // "" | comprobando | bien | mal | sin_red | sin_modelos
    property string correo: ""

    function pedir(metodo, ruta, cuerpo, alAcabar) {
        var x = new XMLHttpRequest()
        x.onreadystatechange = function () {
            if (x.readyState !== XMLHttpRequest.DONE) return
            var datos = null
            try { datos = JSON.parse(x.responseText) } catch (e) { datos = null }
            if (alAcabar) alAcabar(x.status, datos)
        }
        x.open(metodo, "http://127.0.0.1:8771" + ruta)
        if (cuerpo) { x.setRequestHeader("Content-Type", "application/json"); x.send(JSON.stringify(cuerpo)) }
        else x.send()
    }
    function elegir(m) {
        modo = m; estado = ""
        if (m === "luego") pedir("POST", "/", { clave: "ia", valor: { modo: "luego" } })
    }
    function abrir(proveedor) { pedir("POST", "/", { clave: "abrir", valor: proveedor }) }
    // «Pegar»: primero el portapapeles normal; si no llega (el instalador va aparte de la sesión), el de Plasma
    function pegar(campo) {
        campo.text = ""
        campo.paste()
        if (campo.text.trim().length > 0) return
        pedir("GET", "/portapapeles", null, function (codigo, d) { if (codigo === 200 && d && d.llave) campo.text = d.llave })
    }
    function comprobar(llave) {
        if (llave.trim().length === 0) return
        estado = "comprobando"
        var valor = modo === "gratis" ? { modo: "gratis", proveedor: gratis, llave: llave.trim() }
                  : { modo: "propia", proveedor: propia, llave: llave.trim(), url: url.text.trim(), tope_mes: tope.text.trim() }
        pedir("POST", "/", { clave: "ia", valor: valor }, function (codigo, d) {
            if (codigo !== 200 || !d) { estado = "mal"; return }
            estado = d.sin_modelos ? "sin_modelos" : d.valida === true ? "bien" : d.valida === false ? "mal" : "sin_red"
        })
    }
    function guardarCorreo() { pedir("POST", "/", { clave: "correo", valor: correoCampo.text.trim() }) }
    Component.onCompleted: elegir("luego")
    function onActivate() {}
    function onLeave() { if (correoCampo.text.trim().length > 0) guardarCorreo() }

    component Texto: Text {
        color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 16
        wrapMode: Text.Wrap; Layout.fillWidth: true
    }
    component Boton: Rectangle {
        id: boton
        property string texto
        property bool claro: false
        signal pulsado()
        implicitWidth: rotulo.implicitWidth + 40; implicitHeight: 44; radius: 22
        color: claro ? "#FFFFFF" : (zona.pressed ? "#333333" : "#000000")
        border.color: "#000000"; border.width: claro ? 1.5 : 0
        Text {
            id: rotulo
            anchors.centerIn: parent; text: boton.texto
            color: boton.claro ? "#000000" : "#FFFFFF"
            font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.Medium
        }
        MouseArea { id: zona; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: boton.pulsado() }
    }
    component Campo: Rectangle {
        id: caja
        property alias campo: entrada
        property string pista
        property bool secreto: false
        Layout.fillWidth: true
        implicitHeight: 46; radius: 12
        color: "#FFFFFF"; border.color: entrada.activeFocus ? "#000000" : "#BDBDBD"; border.width: 1
        TextInput {
            id: entrada
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14
            verticalAlignment: TextInput.AlignVCenter; clip: true
            echoMode: caja.secreto ? TextInput.Password : TextInput.Normal
            font.family: "Schibsted Grotesk"; font.pixelSize: 16
            Text { visible: entrada.text.length === 0; anchors.verticalCenter: parent.verticalCenter; text: caja.pista; color: "#9E9E9E"; font: entrada.font }
        }
    }
    component Opcion: Rectangle {
        id: opcion
        property string id_
        property string titulo
        property string texto
        readonly property bool marcada: pagina.modo === id_
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        implicitHeight: Math.max(96, col.implicitHeight + 32)
        radius: 16
        color: marcada ? "#F5F5F5" : "#FFFFFF"
        border.color: marcada ? "#000000" : "#E5E5E5"; border.width: marcada ? 2 : 1
        Rectangle {
            id: marca
            x: 18; y: 18; width: 22; height: 22; radius: 11
            color: opcion.marcada ? "#000000" : "#FFFFFF"; border.color: "#000000"; border.width: 1.5
            Text { anchors.centerIn: parent; visible: opcion.marcada; text: "✓"; color: "#FFFFFF"; font.pixelSize: 13; font.weight: Font.Bold }
        }
        Column {
            id: col
            anchors { left: marca.right; leftMargin: 14; right: parent.right; rightMargin: 18; top: parent.top; topMargin: 16 }
            spacing: 4
            Text { text: opcion.titulo; color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.Bold }
            Text { text: opcion.texto; width: parent.width; wrapMode: Text.Wrap; color: "#333333"; font.family: "Schibsted Grotesk"; font.pixelSize: 14 }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: pagina.elegir(opcion.id_) }
    }
    component Chip: Rectangle {
        id: chip
        property string texto
        property bool marcado
        signal pulsado()
        implicitWidth: t.implicitWidth + 32; implicitHeight: 38; radius: 19
        color: marcado ? "#000000" : "#FFFFFF"; border.color: "#000000"; border.width: 1
        Text { id: t; anchors.centerIn: parent; text: chip.texto; color: chip.marcado ? "#FFFFFF" : "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 15 }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: chip.pulsado() }
    }

    Flickable {
        anchors.fill: parent
        anchors.margins: 44
        contentHeight: columna.implicitHeight
        clip: true

        ColumnLayout {
            id: columna
            width: parent.width
            spacing: 14

            Text {
                text: T.t("Tu IA")
                color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 40; font.weight: Font.Bold; font.letterSpacing: -0.8
            }
            Texto { text: T.t("Lo básico lo hago en este computador, también sin internet.") }
            Texto { text: T.t("Con tu cuenta gratis de una IA en la nube contesto mucho más rápido y entiendo más.") }
            Texto { text: T.t("Tu llave se guarda en tu llavero y nunca veo tus contraseñas. Lo que pidas a la IA en la nube pasa por ese servicio.") }

            RowLayout {
                Layout.fillWidth: true; Layout.topMargin: 6
                spacing: 12
                Opcion { id_: "gratis"; titulo: T.t("Gratis con mi cuenta"); texto: T.t("Te guío para sacar tu llave gratis en dos minutos. Recomendado.") }
                Opcion { id_: "propia"; titulo: T.t("Tengo mi propia llave"); texto: T.t("Claude, OpenAI u otra. Pones tú un tope de gasto al mes.") }
                Opcion { id_: "luego"; titulo: T.t("Más tarde"); texto: T.t("Funciono en este computador. Me lo pides cuando quieras.") }
            }

            // ---- Gratis con mi cuenta ----
            ColumnLayout {
                visible: pagina.modo === "gratis"
                Layout.fillWidth: true; Layout.topMargin: 6
                spacing: 10
                RowLayout {
                    spacing: 10
                    Chip { texto: "Groq"; marcado: pagina.gratis === "groq"; onPulsado: { pagina.gratis = "groq"; pagina.estado = "" } }
                    Chip { texto: "Gemini (Google)"; marcado: pagina.gratis === "gemini"; onPulsado: { pagina.gratis = "gemini"; pagina.estado = "" } }
                }
                Texto {
                    text: pagina.gratis === "groq"
                          ? T.t("Groq no guarda lo que le dices. Entras con tu cuenta de Google o tu correo.")
                          : T.t("Ojo: con Gemini gratis, Google usa lo que le dices para mejorar sus productos y puede leerlo una persona. Por eso lo tuyo (correo, archivos) no se lo mando.")
                    color: pagina.gratis === "gemini" ? "#8A4B00" : "#333333"
                }
                Texto { text: T.t("1. Abre la página y entra con tu cuenta.   2. Pulsa «Crear llave» y cópiala.   3. Vuelve aquí y pulsa «Pegar».") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    Boton { texto: T.t("Abrir la página"); claro: true; onPulsado: pagina.abrir(pagina.gratis) }
                    Campo { id: llaveGratis; pista: T.t("Tu llave"); secreto: true }
                    Boton { texto: T.t("Pegar"); claro: true; onPulsado: pagina.pegar(llaveGratis.campo) }
                    Boton { texto: T.t("Comprobar"); onPulsado: pagina.comprobar(llaveGratis.campo.text) }
                }
            }

            // ---- Tengo mi propia llave ----
            ColumnLayout {
                visible: pagina.modo === "propia"
                Layout.fillWidth: true; Layout.topMargin: 6
                spacing: 10
                RowLayout {
                    spacing: 10
                    Chip { texto: "Claude"; marcado: pagina.propia === "claude"; onPulsado: { pagina.propia = "claude"; pagina.estado = "" } }
                    Chip { texto: "OpenAI"; marcado: pagina.propia === "openai"; onPulsado: { pagina.propia = "openai"; pagina.estado = "" } }
                    Chip { texto: T.t("Otra"); marcado: pagina.propia === "otro"; onPulsado: { pagina.propia = "otro"; pagina.estado = "" } }
                    Text {
                        visible: pagina.propia !== "otro"
                        text: T.t("Abrir su página"); color: "#000000"; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.underline: true
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: pagina.abrir(pagina.propia) }
                    }
                }
                Campo { id: urlCaja; visible: pagina.propia === "otro"; pista: T.t("Dirección (https://…/v1), compatible con OpenAI") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    Campo { id: llavePropia; pista: T.t("Tu llave"); secreto: true }
                    Boton { texto: T.t("Pegar"); claro: true; onPulsado: pagina.pegar(llavePropia.campo) }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    Texto { text: T.t("Tope de gasto al mes (dólares). Al llegar, paro y te aviso:"); Layout.fillWidth: false }
                    Campo { id: topeCaja; Layout.fillWidth: false; implicitWidth: 110; pista: "5" }
                    Item { Layout.fillWidth: true }
                    Boton { texto: T.t("Comprobar"); onPulsado: pagina.comprobar(llavePropia.campo.text) }
                }
            }
            // Atajos con nombre para comprobar(): la dirección y el tope de la llave propia
            QtObject { id: url; property string text: urlCaja.campo.text }
            QtObject { id: tope; property string text: topeCaja.campo.text }

            Text {
                visible: pagina.estado !== "" && pagina.modo !== "luego"
                Layout.fillWidth: true; wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.Medium
                color: pagina.estado === "bien" ? "#1B6E2E" : pagina.estado === "comprobando" ? "#333333" : "#B00020"
                text: pagina.estado === "comprobando" ? T.t("Comprobando la llave…")
                    : pagina.estado === "bien" ? T.t("✓ La llave funciona. La guardo en tu llavero la primera vez que entres.")
                    : pagina.estado === "mal" ? T.t("Esa llave no funciona. Cópiala otra vez entera y vuelve a probar.")
                    : pagina.estado === "sin_red" ? T.t("Sin internet no puedo comprobarla. La guardo igualmente y la pruebo al arrancar.")
                    : T.t("Sin internet no puedo preparar esta llave. Después me la das y la pongo yo.")
            }

            // ---- El correo (opcional): para enlazar después tu correo y tu calendario ----
            Rectangle { Layout.fillWidth: true; Layout.topMargin: 10; implicitHeight: 1; color: "#E5E5E5" }
            Texto { text: T.t("Tu correo (si quieres). Más adelante te ayudo a enlazar tu correo y tu calendario; entrarás tú en su página.") }
            Campo { id: correoCaja; pista: T.t("nombre@ejemplo.com"); Layout.maximumWidth: 460 }
            QtObject { id: correoCampo; property string text: correoCaja.campo.text }
        }
    }
}
