// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el modo agente (JC 14/11; maqueta 14/11, pantalla 3, aprobada): el botón de arriba a la izquierda
// abre toda la pantalla para trabajar con el agente, a dos zonas:
//   · cabecera fina: esfera mini, «Modo agente», con qué IA, «+ Nueva» y «Volver al escritorio».
//   · izquierda: la conversación en una columna ancha (letra 17 px), el campo abajo y las preguntas fijas encima.
//   · derecha: la esfera viva, «Haciendo ahora» (sus pasos) y «Lo que creó» (si el núcleo cuenta archivos).
// Es la misma conversación que la barra y el panel. Salir: Esc, un clic en lo vacío o «Volver al escritorio»; lo que
// esté haciendo sigue aunque salgas.
// Gasto: oculto = sin superficie y sin delegados. Abierto, la esfera solo se mueve fuera del reposo; el velo es plano
// (JC 14/11: «un poquito menos, que se alcance a visualizar más»: velo más claro que antes).
// Vidrio (JC 23/11: «se ve como muy puesto encima, no se ve la transparencia»; referencia «Glassy Sidebar»): tres
// piezas de vidrio que flotan sobre el escritorio (la cabecera, la conversación y la columna de la esfera), cada una
// con el escritorio desenfocado detrás (KWin, solo detrás de las piezas: puente.cristal), esquinas redondeadas, un filo
// de luz de 1 px más claro arriba y una sombra suave. Entre ellas, el escritorio se ve tal cual, solo un poco más
// oscuro. Todo plano y fijo (rectángulos con degradado): 0 % de CPU quieto.
import QtQuick
import QtQuick.Window
import QtQuick.Shapes
import "Textos.js" as T

Window {
    id: a
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property var cara            // la ventana de la barra (Cara.qml): su estado, sus funciones
    property var conversacion    // el mismo ListModel de tarjetas
    property var pasosM          // los pasos de lo que está haciendo (los tres últimos; se mantiene por compatibilidad)
    readonly property real f: cara ? cara.f : 1
    readonly property string fuente: "Schibsted Grotesk"
    readonly property string mono: "JetBrains Mono"
    // en Wayland manda la capa (toda la pantalla); sin ella (pruebas), el tamaño de la pantalla
    width: Screen.width > 0 ? Screen.width : 1366
    height: Screen.height > 0 ? Screen.height : 768
    color: "transparent"
    visible: false
    flags: Qt.FramelessWindowHint
    title: T.t("Markai · modo agente")
    objectName: "agente"

    // medidas de la maqueta (pensadas a 1366 × 768). «tam»: el tamaño de todo (JC 22/11; Cara.qml: 0,85–1,15; 0,9 de
    // serie en pantallas grandes de pocos puntos, como el Asus de 15,6" a 1366 × 768)
    readonly property real tam: cara && cara.tam > 0 ? cara.tam : 1
    readonly property real s: Math.max(0.9, Math.min(1.45, width / 1366)) * tam
    readonly property real e: Math.min(1, 0.9 * s)              // escala del kit para las tarjetas
    readonly property int letra: px(Math.max(16, Math.min(19, 16 + (height - 768) * 2 / 312)) * tam)   // 16 a 768, 18 a 1080 (JC 20/11)
    // ninguna letra por debajo de 13 px (auditoría 22/11: había de 11)
    function px(n) { return Math.max(13, Math.round(n)) }
    // Las piezas de vidrio (JC 24/11: el mismo vidrio de todo Markai, Vidrio.qml): 66 % de oscuro en total detrás de lo
    // que se lee, contando el velo que hay debajo (≥ 4,5:1 aun con una ventana blanca detrás: el blanco y #F2F4F7 desde
    // el 57–60 %, el gris claro #D5DBE3 desde el 66 %). Antes 66 % más la sombra, que caía debajo de la pieza (≈75 %).
    // El velo, fuera de las piezas, sin desenfoque (ahí no hay nada que leer): 24 % (antes 34 %), «como unas gafas».
    readonly property real velo: puente.ligero ? 0.85 : 0.24
    readonly property int margen: Math.round(14 * s)     // de las piezas al borde de la pantalla
    readonly property int hueco: Math.round(12 * s)      // entre piezas
    readonly property int radio: Math.round(18 * s)
    readonly property int anchoLado: Math.round(width * Math.min(0.32, 0.26 * tam))
    readonly property int anchoChat: Math.round(Math.min(width * 0.56, (width - anchoLado) - 64 * s))

    property real ap: 0          // 0 → 1 al entrar
    NumberAnimation { id: entra; target: a; property: "ap"; to: 1; duration: 420 * a.f; easing.type: Easing.OutQuart }
    NumberAnimation { id: sale; target: a; property: "ap"; to: 0; duration: 280 * a.f; easing.type: Easing.InCubic
                      onFinished: puente.agenteRetirado() }

    function abrir() {
        sale.stop()
        entra.restart()
        campoA.forceActiveFocus()
        conv.anclar()
        cristales()
    }
    // El desenfoque de KWin solo detrás de las tres piezas (antes, la pantalla entera): se lee igual y KWin desenfoca
    // menos superficie. Sin desenfoque («ligero»), nada (las piezas ya son casi opacas).
    function cristales() {
        if (puente.ligero || typeof puente.cristal !== "function" || !visible) return
        const z = []
        for (const it of [cabecera, zonaChat, lado])
            z.push({ x: it.x, y: it.y, w: it.width, h: it.height, r: a.radio })
        puente.cristal(a, z)
    }
    onWidthChanged: Qt.callLater(cristales)
    onSChanged: Qt.callLater(cristales)   // «hazlo todo más pequeño» con el modo agente abierto
    onHeightChanged: Qt.callLater(cristales)
    function salir() {
        if (!sale.running) { entra.stop(); sale.restart() }
    }
    function enviar() {
        if (!cara || !campoA.text.trim().length) return
        cara.pedirDesdeAgente(campoA.text)
        campoA.text = ""
    }

    readonly property string est: cara ? cara.estado : "reposo"
    readonly property string fraseEstado: !cara ? ""
        : cara.escuchando || cara.micPedido ? T.t("Te escucho…")
        : cara.pasandoATexto ? T.t("Te entendí; un momento…")
        : est === "pienso" ? T.t("Pensando…")
        : est === "trabajo" ? T.t("Trabajando…")
        : est === "hablo" ? T.t("Hablando…")
        : est === "permiso" ? T.t("Necesito que me digas sí o no")
        : cara.trabajosFondo.length ? cara.textoTrabajando   // JC 03/12: lo de fondo también se dice
        : ""

    // lo que va entendiendo al dictar, y «Corregir»: al campo
    Connections {
        target: a.cara ?? null
        function onAlCampo(texto) {
            if (!a.visible) return
            campoA.text = texto
            campoA.cursorPosition = campoA.text.length
        }
    }

    Shortcut { sequence: "Esc"; onActivated: a.salir() }

    Item {
        id: escena
        anchors.fill: parent
        opacity: a.ap

        // el velo: plano y translúcido (vidrio: KWin desenfoca detrás); una luz azul muy suave arriba a la izquierda.
        // En «ligero» (sin desenfoque), casi opaco: un translúcido sin desenfoque deja el escritorio nítido y no se lee
        Rectangle { anchors.fill: parent; color: tema.velo(a.velo) }
        Shape {
            anchors.fill: parent
            visible: !puente.ligero
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: a.width * 0.22; centerY: a.height * 0.3
                    centerRadius: Math.max(a.width, a.height) * 0.5
                    focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: "#1F285096" }   // más tenue: no aclara lo que se lee
                    GradientStop { position: 1; color: "#00000000" }
                }
                startX: 0; startY: 0
                PathLine { x: a.width; y: 0 }
                PathLine { x: a.width; y: a.height }
                PathLine { x: 0; y: a.height }
                PathLine { x: 0; y: 0 }
            }
        }

        // un clic en lo vacío = al escritorio (va debajo de todo lo demás)
        MouseArea { anchors.fill: parent; onClicked: a.salir() }

        // ── cabecera fina ──
        Vidrio { x: cabecera.x; y: cabecera.y; width: cabecera.width; height: cabecera.height
                 desenfoque: !puente.ligero; lectura: true; debajo: a.velo; radio: a.radio; escala: a.s }
        Item {
            id: cabecera
            x: a.margen; y: a.margen
            width: parent.width - 2 * a.margen
            height: Math.round(56 * a.s)
            MouseArea { anchors.fill: parent }   // la cabecera no es «vacío»
            MarkaiEsfera {
                id: esferaMini
                width: Math.round(24 * a.s); height: width
                x: Math.round(20 * a.s)
                anchors.verticalCenter: parent.verticalCenter
                respira: false
                satelites: false
                ligero: puente.ligero
                estado: "riposo"   // la viva es la grande de la derecha; esta solo firma
            }
            Text {
                id: titulo
                anchors { left: esferaMini.right; leftMargin: Math.round(12 * a.s); verticalCenter: parent.verticalCenter }
                text: T.t("Modo agente")
                color: tema.texto
                font.family: a.fuente; font.pixelSize: a.letra; font.weight: Font.DemiBold
            }
            Text {
                anchors { left: titulo.right; leftMargin: Math.round(8 * a.s); verticalCenter: parent.verticalCenter }
                visible: text.length > 0
                text: a.cara && a.cara.nombreIA.length ? T.t("· con ") + a.cara.nombreIA : ""
                color: tema.secundario
                font.family: a.fuente; font.pixelSize: a.px(a.letra - 3)
            }
            Row {
                anchors { right: parent.right; rightMargin: Math.round(12 * a.s); verticalCenter: parent.verticalCenter }
                spacing: Math.round(10 * a.s)
                Repeater {
                    model: [{ t: T.t("+ Nueva"), h: "nueva" }, { t: T.t("Volver al escritorio"), h: "salir" }]
                    Rectangle {
                        required property var modelData
                        width: et.implicitWidth + Math.round(26 * a.s); height: Math.round(32 * a.s); radius: height / 2
                        color: zb.containsMouse ? tema.tinta(0.12) : tema.tinta(0.04)
                        border.color: tema.tinta(0.16); border.width: 1
                        Text { id: et; anchors.centerIn: parent; text: modelData.t; color: tema.secundario
                               font.family: a.fuente; font.pixelSize: a.px(a.letra - 3); font.weight: Font.Medium }
                        MouseArea { id: zb; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: modelData.h === "nueva" ? a.cara.nueva() : a.salir() }
                    }
                }
            }
        }

        // ── izquierda: la conversación en una columna ancha y el campo ──
        Vidrio { x: zonaChat.x; y: zonaChat.y; width: zonaChat.width; height: zonaChat.height
                 desenfoque: !puente.ligero; lectura: true; debajo: a.velo; radio: a.radio; escala: a.s }
        Item {
            id: zonaChat
            x: a.margen; y: cabecera.y + cabecera.height + a.hueco
            width: a.width - a.anchoLado - a.margen - Math.round(a.hueco / 2)
            height: a.height - y - a.margen

            Conversacion {
                id: conv
                width: a.anchoChat
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; bottom: campoCaja.top
                          topMargin: Math.round(24 * a.s)
                          bottomMargin: Math.round(16 * a.s) + (trabajandoA.visible ? trabajandoA.height + Math.round(10 * a.s) : 0) }
                cara: a.cara
                modelo: a.visible ? a.conversacion : null   // oculto, sin delegados
                modo: "agente"
                letra: a.letra
                e: a.e; f: a.f
                // un clic en la conversación no es «fuera»
                MouseArea { z: -1; anchors.fill: parent; onClicked: campoA.forceActiveFocus() }
                Text {
                    anchors.centerIn: parent
                    width: parent.width
                    visible: !a.conversacion || a.conversacion.count === 0
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: T.t("Cuéntame qué quieres hacer. Te enseño cada paso y te pregunto antes de lo importante.")
                    color: tema.secundario
                    font.family: a.fuente; font.pixelSize: a.letra
                }
            }

            // JC 03/12 (2912g): mientras trabaja (delante o de fondo), justo encima del campo y hasta que acaba
            Trabajando {
                id: trabajandoA
                activo: !!a.cara && a.cara.ocupada
                x: campoCaja.x + Math.round(22 * a.s)
                y: campoCaja.y - height - Math.round(12 * a.s)
                punto: Math.round(6 * a.s)
                letra: a.px(a.letra - 3)
                fuente: a.fuente
                color: tema.acentoTexto
                texto: a.cara ? a.cara.textoTrabajando : ""
                anchoTexto: Math.max(0, campoCaja.width - Math.round(44 * a.s) - 5 * punto)
            }

            // el campo: escribir o hablar (lo dictado se ve aquí mientras hablas)
            Rectangle {
                id: campoCaja
                width: a.anchoChat; height: Math.round(52 * a.s); radius: height / 2
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height - height - Math.round(26 * a.s)
                color: tema.tinta(0.07)   // sobre la pieza de vidrio, un velo blanco muy tenue
                border.color: campoA.activeFocus ? tema.acentoA(0.3) : tema.tinta(0.16); border.width: 1
                MouseArea { anchors.fill: parent; onClicked: campoA.forceActiveFocus() }   // no cuenta como «vacío»
                TextInput {
                    id: campoA
                    activeFocusOnTab: true   // Tab lleva a los botones de lo que espera respuesta (Sí/No…) y vuelve
                    x: Math.round(22 * a.s)
                    width: parent.width - x - mic.width - Math.round(24 * a.s) - (rayitosA.visible ? rayitosA.width + Math.round(10 * a.s) : 0)
                    anchors.verticalCenter: parent.verticalCenter
                    color: a.cara && a.cara.escuchando ? tema.tinta(0.85) : tema.fuerte
                    selectionColor: tema.seleccion
                    font.family: a.fuente; font.pixelSize: a.letra
                    clip: true
                    selectByMouse: true
                    cursorDelegate: Rectangle { width: 2; color: tema.fuerte; visible: campoA.activeFocus }
                    Keys.onReturnPressed: a.enviar()
                    Keys.onEnterPressed: a.enviar()
                    Text {
                        anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                        visible: campoA.text.length === 0
                        elide: Text.ElideRight
                        text: !a.cara ? "" : a.cara.avisoDictado.length ? a.cara.avisoDictado : a.cara.esperaClave ? T.t("Pega la clave arriba, o pídeme otra cosa")
                              : a.cara.escuchando || a.cara.micPedido ? T.t("Te escucho… al callar lo mando")
                              : T.t("Habla o escribe: cuéntame qué quieres hacer")
                        color: tema.secundario; font: campoA.font   // ≥ 4,5:1 sobre el vidrio (64 % con blanco detrás)
                    }
                }
                // JC 03/12 (2912g): en el modo agente las rayas de la voz no se movían al hablar (no estaban: solo la
                // barra y el panel las tenían). Las mismas siete, movidas por los voz.nivel del oído (~7 por segundo):
                // sin reloj propio, no gastan nada si no hay voz y sin escuchar ni se dibujan.
                Row {
                    id: rayitosA
                    visible: !!a.cara && (a.cara.escuchando || a.cara.micPedido)
                    spacing: Math.round(3 * a.s)
                    anchors { right: mic.left; rightMargin: Math.round(10 * a.s); verticalCenter: parent.verticalCenter }
                    readonly property var dibujo: [0.45, 0.8, 0.6, 1.0, 0.7, 0.9, 0.5]
                    readonly property real fuerza: !a.cara || a.cara.nivelVoz < 0.04 ? 0 : Math.min(1, a.cara.nivelVoz * 1.8)
                    Repeater {
                        model: rayitosA.visible ? 7 : 0
                        Rectangle {
                            required property int index
                            width: Math.max(2, Math.round(3 * a.s)); radius: width / 2
                            height: Math.round((3 + 19 * rayitosA.fuerza * rayitosA.dibujo[(index * 3 + a.cara.pasoVoz) % 7]) * a.s)
                            anchors.verticalCenter: parent.verticalCenter
                            color: tema.fuerte
                            opacity: rayitosA.fuerza > 0 ? 0.95 : 0.5
                            Behavior on height { NumberAnimation { duration: puente.ligero ? 66 : 110 } }
                        }
                    }
                }
                Rectangle {
                    id: mic
                    width: Math.round(38 * a.s); height: width; radius: width / 2
                    anchors { right: parent.right; rightMargin: Math.round(7 * a.s); verticalCenter: parent.verticalCenter }
                    readonly property bool lleno: !!a.cara && (a.cara.escuchando || a.cara.micPedido)
                    opacity: a.cara && a.cara.hayOido ? 1 : 0.6
                    color: lleno ? tema.fuerte : (zm.containsMouse ? tema.tinta(0.15) : "transparent")
                    border.color: tema.tinta(0.6); border.width: 1.2
                    Item {   // micrófono dibujado (como en la barra)
                        visible: !mic.lleno
                        width: 14 * a.s; height: 20 * a.s
                        anchors.centerIn: parent
                        Rectangle { x: 3.5 * a.s; width: 7 * a.s; height: 12 * a.s; radius: width / 2; color: "transparent"; border.color: tema.fuerte; border.width: 1.5 }
                        Item {
                            y: 7 * a.s; width: parent.width; height: 7 * a.s; clip: true
                            Rectangle { y: -7 * a.s; width: parent.width; height: 14 * a.s; radius: width / 2; color: "transparent"; border.color: tema.fuerte; border.width: 1.5 }
                        }
                        Rectangle { x: (parent.width - width) / 2; y: 14 * a.s; width: 1.5; height: 4 * a.s; color: tema.fuerte }
                        Rectangle { x: (parent.width - width) / 2; y: 18 * a.s; width: 7 * a.s; height: 1.5; radius: 1; color: tema.fuerte }
                    }
                    Rectangle { visible: mic.lleno; anchors.centerIn: parent; width: 12 * a.s; height: width; radius: 3; color: tema.sobreLleno }
                    MouseArea { id: zm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: { a.cara.microfono(); campoA.forceActiveFocus() } }
                }
            }
        }

        // ── derecha: la esfera viva, lo que está haciendo y lo que creó ──
        Vidrio { x: lado.x; y: lado.y; width: lado.width; height: lado.height
                 desenfoque: !puente.ligero; lectura: true; debajo: a.velo; radio: a.radio; escala: a.s }
        Item {
            id: lado
            x: zonaChat.x + zonaChat.width + a.hueco; y: zonaChat.y
            width: a.width - x - a.margen; height: zonaChat.height
            MouseArea { anchors.fill: parent }   // la columna no es «vacío»

            // la esfera: sin satélites (la maqueta quitó los gestos que se sentían falsos). Va FUERA de la lista que se
            // desliza: esa lista recorta (clip) y su resplandor, que se dibuja fuera de la esfera (hasta 1,9 radios),
            // quedaba cortado en un cuadrado: «como un JPG mal pegado» (JC 22/11, Asus). Su luz puede salirse de la
            // pieza de vidrio: nada la recorta.
            // JC 23/11: «antes la esfera era bonita; lo que yo decía de quitar era el recuadro». Vuelve a su tamaño de
            // antes del 22/11 (la columna de entonces, el 26 % del ancho, sin el «tamaño de todo»: 221 px a 1366 × 768;
            // el 22/11 quedó en 199) y otra vez sobre un fondo oscuro (la pieza al 66 %, como el velo de antes), que es
            // lo que hacía brillar su resplandor.
            MarkaiEsfera {
                id: esfera
                readonly property real sBase: Math.max(0.9, Math.min(1.45, a.width / 1366))
                readonly property real tam: Math.round(Math.min((Math.round(a.width * 0.26) - 48 * sBase) * 0.72,
                                                                a.height * 0.3, 240 * sBase, lado.width - 24 * a.s))
                width: tam; height: tam
                x: Math.round((parent.width - width) / 2); y: Math.round(24 * a.s)
                ligero: puente.ligero
                satelites: false
                respira: false   // quieta en reposo: a pantalla completa, cada cuadro es caro (desenfoque de KWin)
                nivelOido: a.cara && a.cara.escuchando ? a.cara.nivelVoz : 0
                nivelVoz: a.cara && a.cara.estado === "hablo" ? a.cara.nivelVoz : 0
                estado: a.cara ? a.cara.estadoEsfera : "riposo"
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                            onClicked: { a.cara.microfono(); campoA.forceActiveFocus() } }
            }

            Flickable {
                id: ladoLista
                x: Math.round(24 * a.s); y: esfera.y + esfera.height + Math.round(16 * a.s)
                width: parent.width - 2 * x; height: Math.max(0, parent.height - y - Math.round(20 * a.s))
                contentWidth: width; contentHeight: colLado.height
                clip: true
                interactive: contentHeight > height
                boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: colLado
                    width: ladoLista.width
                    spacing: Math.round(16 * a.s)

                    Text {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        visible: text.length > 0
                        text: a.fraseEstado
                        color: tema.secundario
                        font.family: a.fuente; font.pixelSize: a.px(a.letra - 2)
                    }

                    // De fondo: lo que sigue trabajando mientras se pide otra cosa (núcleo: {"tipo":"trabajo"})
                    Text {
                        visible: !!a.cara && a.cara.trabajosFondo.length > 0
                        text: T.t("DE FONDO")
                        color: tema.secundario
                        font.family: a.mono; font.pixelSize: a.px(a.letra - 6); font.letterSpacing: 1.3
                    }
                    Repeater {
                        model: a.cara ? a.cara.trabajosFondo : []
                        Column {
                            required property var modelData
                            width: parent.width
                            spacing: 2
                            Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                                   text: "● " + modelData.titulo; color: tema.secundario
                                   font.family: a.fuente; font.pixelSize: a.px(a.letra - 3) }
                            Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                                   visible: modelData.paso.length > 0; text: modelData.paso; color: tema.secundario
                                   font.family: a.mono; font.pixelSize: a.px(a.letra - 6) }
                        }
                    }

                    // Haciendo ahora: todos los pasos del turno (✓ hecho, ● ahora)
                    Text {
                        text: T.t("HACIENDO AHORA")
                        color: tema.secundario
                        font.family: a.mono; font.pixelSize: a.px(a.letra - 6); font.letterSpacing: 1.3
                    }
                    Text {
                        visible: !a.cara || a.cara.pasosTurno.length === 0
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: a.est === "pienso" || a.est === "trabajo" ? T.t("Pensando cómo hacerlo…") : T.t("Nada por ahora.")
                        color: tema.secundario
                        font.family: a.fuente; font.pixelSize: a.px(a.letra - 3)
                    }
                    Item {
                        visible: !!a.cara && a.cara.pasosTurno.length > 0
                        width: parent.width
                        height: colHaciendo.height
                        Rectangle { width: 2; height: parent.height; color: tema.acentoA(0.35) }
                        Column {
                            id: colHaciendo
                            x: Math.round(12 * a.s)
                            width: parent.width - x
                            spacing: Math.round(7 * a.s)
                            Repeater {
                                model: a.cara ? a.cara.pasosTurno : []
                                Row {
                                    id: lineaH
                                    required property string modelData
                                    required property int index
                                    readonly property bool ahora: !!a.cara && a.cara.trabajando && index === a.cara.pasosTurno.length - 1
                                    width: colHaciendo.width
                                    spacing: Math.round(8 * a.s)
                                    Text {
                                        id: marcaH
                                        text: lineaH.ahora ? "●" : "✓"
                                        color: lineaH.ahora ? tema.acento : tema.bien
                                        font.family: a.mono; font.pixelSize: a.px(a.letra - 4)
                                        // lo de ahora, en una píldora con filo fino (como lo elegido en la referencia de JC);
                                        // va dentro de la marca para que la fila no la reparta como otra pieza
                                        Rectangle {
                                            z: -1
                                            visible: lineaH.ahora
                                            x: -Math.round(6 * a.s); y: -Math.round(4 * a.s)
                                            width: lineaH.width + Math.round(6 * a.s) - 1; height: lineaH.height + Math.round(8 * a.s)
                                            radius: Math.min(height / 2, Math.round(12 * a.s))
                                            color: tema.acentoA(0.08); border.color: tema.acentoA(0.35); border.width: 1
                                        }
                                    }
                                    Text {
                                        width: parent.width - marcaH.width - parent.spacing
                                        text: lineaH.modelData
                                        textFormat: Text.PlainText
                                        wrapMode: Text.Wrap
                                        maximumLineCount: 2
                                        elide: Text.ElideRight
                                        color: lineaH.ahora ? tema.texto : tema.secundario
                                        font.family: a.mono; font.pixelSize: a.px(a.letra - 4)
                                    }
                                }
                            }
                        }
                    }

                    // Lo que creó: un clic abre la carpeta donde está (nunca ejecuta el archivo)
                    Text {
                        visible: !!a.cara && a.cara.creados.length > 0
                        topPadding: Math.round(6 * a.s)
                        text: T.t("LO QUE CREÓ")
                        color: tema.secundario
                        font.family: a.mono; font.pixelSize: a.px(a.letra - 6); font.letterSpacing: 1.3
                    }
                    Repeater {
                        model: a.cara ? a.cara.creados : []
                        Item {
                            id: archivo
                            required property var modelData
                            width: colLado.width
                            height: Math.round(30 * a.s)
                            Rectangle {
                                id: hojaIcono
                                width: Math.round(16 * a.s); height: Math.round(20 * a.s); radius: 3
                                anchors.verticalCenter: parent.verticalCenter
                                gradient: Gradient {
                                    GradientStop { position: 0; color: "#F5C46B" }
                                    GradientStop { position: 1; color: "#D9962F" }
                                }
                            }
                            Text {
                                anchors { left: hojaIcono.right; leftMargin: Math.round(10 * a.s); right: parent.right
                                          verticalCenter: parent.verticalCenter }
                                text: archivo.modelData.nombre
                                textFormat: Text.PlainText
                                elide: Text.ElideMiddle
                                color: zonaArchivo.containsMouse ? tema.fuerte : tema.secundario
                                font.family: a.fuente; font.pixelSize: a.px(a.letra - 2)
                            }
                            MouseArea {
                                id: zonaArchivo
                                anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    const ruta = String(archivo.modelData.ruta)
                                    const carpeta = ruta.substring(0, ruta.lastIndexOf("/"))
                                    if (carpeta.startsWith("/")) {
                                        Qt.openUrlExternally("file://" + carpeta.split("/").map(encodeURIComponent).join("/"))
                                        a.salir()   // si no, el modo agente (capa de arriba) tapa la carpeta recién abierta
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
