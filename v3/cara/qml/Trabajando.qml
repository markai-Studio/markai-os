// SPDX-License-Identifier: GPL-3.0-or-later
// «Trabajando»: tres puntos que se encienden uno tras otro y una frase corta (JC 03/12, 2912g: tras «instala Microsoft
// Teams» seguía buscando en la web y nada lo decía; creyó que se había parado). Lo usan la barra, su hoja, el panel y
// el modo agente mientras haya un pedido en marcha (delante o de fondo), hasta que acaba.
// Gasto: un reloj de 3 pasos por segundo cambia la opacidad de un punto (sin sombreadores ni animaciones continuas);
// oculto (o con la ventana cerrada) no corre. También en «ligero»: es lo único que se mueve ahí.
import QtQuick
import "Textos.js" as T

Row {
    id: r
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property bool activo: false
    property string texto: ""
    property color color: tema.acentoTexto
    property real punto: 6               // diámetro de cada punto (px)
    property int letra: 14
    property string fuente: "Schibsted Grotesk"
    property real anchoTexto: -1         // > 0: el texto se recorta con «…» a ese ancho
    property int fase: 0
    visible: activo
    spacing: Math.round(punto * 0.8)
    Accessible.role: Accessible.StaticText
    Accessible.name: texto.length ? texto : T.t("Trabajando")
    Timer {
        interval: 330
        repeat: true
        running: r.activo && r.visible
        onTriggered: r.fase = (r.fase + 1) % 3
        onRunningChanged: if (!running) r.fase = 0
    }
    Row {
        anchors.verticalCenter: parent.verticalCenter
        spacing: Math.round(r.punto * 0.6)
        Repeater {
            model: 3
            Rectangle {
                required property int index
                width: r.punto; height: width; radius: width / 2
                color: r.color
                opacity: index === r.fase ? 1 : 0.3
                Behavior on opacity { enabled: !puente.ligero; NumberAnimation { duration: 240 } }
            }
        }
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        visible: r.texto.length > 0
        width: r.anchoTexto > 0 ? r.anchoTexto : implicitWidth
        text: r.texto
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: r.color
        font.family: r.fuente; font.pixelSize: Math.max(13, r.letra)
    }
}
