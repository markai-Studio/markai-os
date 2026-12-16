// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · «Protector de pantalla» (JC 02/12: «no encuentro dónde cambiar el protector»). La abre Preferencias
// (markai-protector.desktop → v3/sistema/protector → núcleo → Cara.qml): una ventana pequeña con los cuatro
// protectores, uno al lado del otro, para elegir con un clic. Elegir manda {tipo:"protector.elige"} al núcleo, que lo
// guarda con reposo.elegir: exactamente lo mismo que decir «pon el protector Corona». «Probar» lo enseña a pantalla
// completa un momento (una tecla o el ratón lo quitan).
//
// Gasto (optimizar-efectos): solo imágenes fijas (protectores/*.jpg, leídas a 320×180 y en segundo plano), cero
// animaciones, cero shaders; la ventana solo existe mientras está abierta (Cara.qml la descarga al cerrarla).
// Colores: los de Tema.qml (claro u oscuro en vivo). Las miniaturas son arte (negro de los protectores), no tema.
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: w
    // lo que manda el núcleo: { cual: "Onde", lista: [{ cual: "Onde", como: "agua oscura con la esfera" }, …] }
    property var datos: ({ cual: "Onde", lista: [] })
    signal cerrada()

    Tema { id: tema }
    function px(n) { return Math.max(13, Math.round(n)) }

    title: T.t("Protector de pantalla")
    width: 760
    height: 430
    minimumWidth: 640
    minimumHeight: 400
    color: tema.tinte
    visible: false
    // revisión VM 02/12: ventana propia, no hija de la barra. Hija de la barra (escondida) no se enseñaba hasta que la
    // barra salía (al hablarle): pulsar en Preferencias «no hacía nada». Igual que Reposo.qml y Bienvenida.qml.
    transientParent: null

    function mostrar() {
        visible = true
        raise()
        requestActivate()
        raiz.forceActiveFocus()
    }
    onClosing: w.cerrada()

    Item {
        id: raiz
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: w.close()

        Column {
            anchors { fill: parent; margins: 24 }
            spacing: 6
            Text {
                text: T.t("Protector de pantalla")
                color: tema.fuerte
                font.pixelSize: w.px(22)
                font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading
                Accessible.name: text
            }
            Text {
                width: parent.width
                text: T.t("Elige el que sale cuando no tocas nada. Una tecla o el ratón lo quitan.")
                color: tema.secundario
                font.pixelSize: w.px(14)
                wrapMode: Text.WordWrap
            }
        }

        Row {
            id: fila
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 96 }
            spacing: 14
            Repeater {
                model: w.datos.lista || []
                delegate: Item {
                    id: tarjeta
                    required property var modelData
                    readonly property bool elegido: modelData.cual === w.datos.cual
                    readonly property real ancho: Math.max(120, Math.floor((raiz.width - 48 - 3 * fila.spacing) / 4))
                    width: ancho
                    height: ancho * 9 / 16 + 74
                    activeFocusOnTab: true
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: modelData.cual + ", " + modelData.como
                    Accessible.checked: elegido
                    Accessible.onPressAction: tarjeta.elegir()
                    function elegir() { puente.enviar({ tipo: "protector.elige", cual: modelData.cual }) }
                    Keys.onReturnPressed: elegir()
                    Keys.onEnterPressed: elegir()
                    Keys.onSpacePressed: elegir()

                    Rectangle {   // el marco: el azul de Markai si es el elegido; el foco de teclado, más fino
                        anchors.fill: parent
                        radius: 12
                        color: tarjeta.elegido ? tema.seleccion : (toque.containsMouse ? tema.vidrio(0.45) : "transparent")
                        border.width: tarjeta.elegido ? 2 : (tarjeta.activeFocus ? 2 : 1)
                        border.color: tarjeta.elegido || tarjeta.activeFocus ? tema.acento : tema.filo
                    }
                    Rectangle {   // la miniatura (16:9), con las esquinas redondeadas del marco
                        id: marco
                        x: 8; y: 8
                        width: tarjeta.width - 16
                        height: width * 9 / 16
                        radius: 8
                        color: "#05070D"
                        clip: true
                        Image {   // Onde, Corona y Risonanza tienen su imagen fija; Esfera, no: se dibuja abajo
                            anchors.fill: parent
                            source: modelData.cual === "Esfera" ? "" : "protectores/" + modelData.cual.toLowerCase() + ".jpg"
                            sourceSize.width: 320
                            sourceSize.height: 180
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            cache: false
                            visible: status === Image.Ready
                        }
                        Rectangle {   // la esfera de Markai sobre negro (el protector «Esfera»): sin imagen, sin gasto
                            visible: modelData.cual === "Esfera"
                            anchors.centerIn: parent
                            width: parent.height * 0.5; height: width; radius: width / 2
                            gradient: Gradient {
                                GradientStop { position: 0; color: "#8EC2F2" }
                                GradientStop { position: 1; color: "#2F5FB8" }
                            }
                        }
                    }
                    Text {
                        x: 12; y: marco.y + marco.height + 6
                        width: tarjeta.width - 24
                        text: (tarjeta.elegido ? "✓ " : "") + modelData.cual
                        color: tema.fuerte
                        font.pixelSize: w.px(15)
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                    Text {
                        x: 12; y: marco.y + marco.height + 28
                        width: tarjeta.width - 24
                        text: modelData.como
                        color: tema.secundario
                        font.pixelSize: w.px(13)
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                    }
                    MouseArea {
                        id: toque
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { tarjeta.forceActiveFocus(); tarjeta.elegir() }
                    }
                }
            }
        }

        Row {
            anchors { right: parent.right; bottom: parent.bottom; margins: 24 }
            spacing: 10
            Rectangle {
                id: probar
                width: 150; height: 40; radius: 20
                color: probarToque.pressed ? tema.llenoPulsado : tema.lleno
                border.width: activeFocus ? 2 : 0
                border.color: tema.acento
                activeFocusOnTab: true
                Accessible.role: Accessible.Button
                Accessible.name: T.t("Probar el protector elegido a pantalla completa")
                Accessible.onPressAction: probar.lanzar()
                function lanzar() { puente.enviar({ tipo: "protector.prueba" }) }
                Keys.onReturnPressed: lanzar()
                Keys.onSpacePressed: lanzar()
                Text {
                    anchors.centerIn: parent
                    text: T.t("Probar")
                    color: tema.sobreLleno
                    font.pixelSize: w.px(15)
                    font.weight: Font.DemiBold
                }
                MouseArea {
                    id: probarToque
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: probar.lanzar()
                }
            }
        }
    }
}
