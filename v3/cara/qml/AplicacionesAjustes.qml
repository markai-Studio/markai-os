// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · «Aplicaciones» (JC 03/12: «estas cosas requieren varios caminos»: desinstalar hablando, con el clic
// derecho y en Preferencias). La abre Preferencias (markai-aplicaciones.desktop → v3/sistema/aplicaciones → núcleo →
// Cara.qml) y el «Desinstalar…» del dock (con esa app marcada). Lista las apps que puso la persona (núcleo:
// aplicaciones.py; lo de serie no sale), cada una con su icono, su nombre y «Desinstalar».
//
// Seguridad: el botón solo manda {tipo:"apps.quitar", app:id} al núcleo, que hace lo mismo que «desinstala X» dicho:
// los frenos (lo que puso Markai, un «sí»; lo demás, el botón en la barra) y el brazo. Aquí nunca se quita nada.
// Al acabar, el núcleo manda la lista nueva y la fila desaparece.
//
// Gasto (optimizar-efectos): una lista sencilla, iconos del tema a 32 px, cero animaciones y cero shaders; la ventana
// solo existe mientras está abierta (Cara.qml la descarga al cerrarla). Colores: los de Tema.qml.
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: w
    // lo que manda el núcleo: { lista: [{ id, nombre, icono, quitar, marcada }, …] }
    property var datos: ({ lista: [] })
    property var pedidas: ({})   // las que ya se pidió quitar (el botón espera la respuesta del núcleo)
    signal cerrada()

    Tema { id: tema }
    function px(n) { return Math.max(13, Math.round(n)) }
    readonly property var filas: datos && datos.lista ? datos.lista : []
    onDatosChanged: {
        pedidas = ({})   // lista nueva: lo que siga ahí se puede volver a pedir
        for (let i = 0; i < filas.length; i++) if (filas[i].marcada) { lista.positionViewAtIndex(i, ListView.Center); break }
    }

    title: T.t("Aplicaciones")
    width: 620
    height: 520
    minimumWidth: 480
    minimumHeight: 360
    color: tema.tinte
    visible: false
    transientParent: null   // ventana propia, no hija de la barra (como ProtectoresAjustes.qml)

    function mostrar() {
        visible = true
        raise()
        requestActivate()
        raiz.forceActiveFocus()
    }
    function quitar(id) {
        const p = Object.assign({}, pedidas); p[id] = true; pedidas = p
        puente.enviar({ tipo: "apps.quitar", app: id })
    }
    onClosing: w.cerrada()

    Item {
        id: raiz
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: w.close()

        Column {
            id: cabeza
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 24 }
            spacing: 6
            Text {
                text: T.t("Aplicaciones")
                color: tema.fuerte
                font.pixelSize: w.px(22)
                font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading
                Accessible.name: text
            }
            Text {   // «Desinstalar…» del dock en una que vino con Markai: el núcleo lo explica aquí
                width: parent.width
                visible: text !== ""
                text: w.datos && w.datos.aviso ? String(w.datos.aviso) : ""
                textFormat: Text.PlainText
                color: tema.fuerte
                font.pixelSize: w.px(14)
                wrapMode: Text.WordWrap
            }
            Text {
                width: parent.width
                text: T.t("Las que instalaste. Markai te pregunta antes de desinstalar; también puedes decírselo: «desinstala…».")
                color: tema.secundario
                font.pixelSize: w.px(14)
                wrapMode: Text.WordWrap
            }
        }

        Text {   // sin nada instalado
            visible: w.filas.length === 0
            anchors { left: parent.left; right: parent.right; top: cabeza.bottom; margins: 24; topMargin: 40 }
            text: T.t("Aún no has instalado ninguna aplicación. Pídeselo a Markai: «instala GIMP».")
            color: tema.secundario
            font.pixelSize: w.px(15)
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
        }

        ListView {
            id: lista
            anchors { left: parent.left; right: parent.right; top: cabeza.bottom; bottom: parent.bottom
                      leftMargin: 16; rightMargin: 16; topMargin: 16; bottomMargin: 16 }
            clip: true
            spacing: 4
            model: w.filas
            boundsBehavior: Flickable.StopAtBounds
            delegate: Rectangle {
                id: fila
                required property var modelData
                readonly property bool pedida: w.pedidas[modelData.id] === true
                width: lista.width
                height: 60
                radius: 10
                color: modelData.marcada ? tema.seleccion : (zona.containsMouse ? tema.vidrio(0.45) : "transparent")
                border.width: modelData.marcada ? 1 : 0
                border.color: tema.acento
                MouseArea { id: zona; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                Image {
                    id: icono
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    width: 32; height: 32
                    sourceSize: Qt.size(48, 48)
                    source: "image://icono/" + (fila.modelData.icono || "application-x-executable")
                    asynchronous: false
                }
                Column {
                    anchors { left: icono.right; leftMargin: 14; right: boton.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    Text {
                        width: parent.width
                        text: fila.modelData.nombre
                        textFormat: Text.PlainText
                        color: tema.fuerte
                        font.pixelSize: w.px(15)
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width
                        visible: !fila.modelData.quitar
                        text: T.t("Instalada solo en tu cuenta: Markai aún no la desinstala.")
                        color: tema.secundario
                        font.pixelSize: w.px(13)
                        elide: Text.ElideRight
                    }
                }
                Rectangle {
                    id: boton
                    visible: fila.modelData.quitar === true
                    anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    width: textoBoton.implicitWidth + 32; height: 36; radius: 18
                    color: fila.pedida ? "transparent" : (toque.pressed ? tema.llenoPulsado : tema.lleno)
                    border.width: fila.pedida || activeFocus ? (activeFocus ? 2 : 1) : 0
                    border.color: activeFocus ? tema.acento : tema.filo
                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: T.t("Desinstalar ") + fila.modelData.nombre
                    Accessible.onPressAction: boton.lanzar()
                    function lanzar() { if (!fila.pedida) w.quitar(fila.modelData.id) }
                    Keys.onReturnPressed: lanzar()
                    Keys.onSpacePressed: lanzar()
                    Text {
                        id: textoBoton
                        anchors.centerIn: parent
                        text: fila.pedida ? T.t("Mira la barra…") : T.t("Desinstalar")
                        color: fila.pedida ? tema.secundario : tema.sobreLleno
                        font.pixelSize: w.px(14)
                        font.weight: Font.DemiBold
                    }
                    MouseArea {
                        id: toque
                        anchors.fill: parent
                        cursorShape: fila.pedida ? Qt.ArrowCursor : Qt.PointingHandCursor
                        onClicked: boton.lanzar()
                    }
                }
            }
        }
    }
}
