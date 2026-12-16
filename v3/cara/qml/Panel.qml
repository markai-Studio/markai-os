// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el panel lateral (maqueta 14/11, pantalla 2, aprobada por JC): la conversación entera a la derecha,
// de arriba abajo, sin tapar el trabajo. Reserva su sitio (zona exclusiva de layer-shell: las ventanas maximizadas
// se encogen), así el «Enviar» del correo siempre se ve. Es la misma conversación que la barra y el modo agente.
// Entrar: «Seguir en el panel →» de la barra, D-Bus Panel() o «markai-cara --panel». Salir: ✕, Esc o Panel() otra vez.
// Gasto: oculto = sin superficie. Abierto y quieto no pide fotogramas (la esfera mini solo se mueve fuera del reposo);
// el desenfoque de KWin es fijo (no se anima). Al entrar, solo se desliza el contenido (posición y opacidad).
// Vidrio (JC 20/11: «el negro sólido se ve viejo, como puesto ahí»): tinte oscuro translúcido (≈66 % arriba, 76 %
// abajo) sobre el escritorio desenfocado, un brillo muy suave arriba y un filo de luz a la izquierda. Todo plano y
// fijo: tres rectángulos con degradado, sin sombreadores ni animaciones (0 % de CPU quieto). Detrás del panel solo
// queda el fondo de pantalla (reserva su sitio): KWin desenfoca una vez y no repite mientras nada cambie. Sin
// desenfoque (efectos ligeros o KWin sin él), el mismo vidrio más opaco (≈90 %), para que se lea.
// JC 23/11 («se ve como muy puesto encima, no se ve la transparencia»; referencia «Glassy Sidebar»): el panel es una
// pieza de vidrio que flota: separada de los bordes, esquinas redondeadas, filo de luz de 1 px más claro arriba,
// sombra suave y el desenfoque de KWin solo detrás de la pieza (redondeado, puente.cristal). Las placas de lectura
// siguen detrás de lo escrito (≥ 4,5:1), ahora dentro de la pieza.
// JC 24/11: el mismo vidrio que el modo agente, la barra, el dock y la barra de arriba (Vidrio.qml), algo más claro.
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: p
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property var cara                    // Cara.qml: su estado y sus funciones
    property var conversacion            // el ListModel de tarjetas (el mismo de la barra)
    readonly property real anchoPantalla: Screen.width > 0 ? Screen.width : 1366
    // JC 20/11 («todo se ve muy grande»): 360 px a 1366 de ancho (antes 400: un 29 % de la pantalla) y 460 a 1920, en
    // medio a proporción; letra según el alto lógico: 14 px a 768, 16 a 1080
    // JC 22/11: «tam», el tamaño de todo (Cara.qml; 0,9 de serie en pantallas grandes de pocos puntos)
    readonly property real tam: cara && cara.tam > 0 ? cara.tam : 1
    readonly property int ancho: Math.round(Math.max(300, Math.min(560, (360 + (anchoPantalla - 1366) * 0.18) * tam)))
    readonly property int letra: px(Math.max(14, Math.min(17, 14 + ((Screen.height > 0 ? Screen.height : 768) - 768) * 2 / 312)) * tam)
    function px(n) { return Math.max(13, Math.round(n)) }   // ninguna letra por debajo de 13 px (auditoría 22/11)
    readonly property real s: ancho / 400            // medidas de la maqueta (pensadas a 1366; ya llevan «tam»)
    readonly property real e: Math.min(1, 0.85 * s)  // escala del kit para las tarjetas (botones, campos)
    readonly property real f: cara ? cara.f : 1
    readonly property string fuente: "Schibsted Grotesk"
    // en Wayland manda la capa (anclada arriba, abajo y a la derecha); sin ella (pruebas), el alto de la pantalla
    width: ancho
    height: Screen.height > 0 ? Screen.height : 768
    color: "transparent"
    visible: false
    flags: Qt.FramelessWindowHint
    title: T.t("Markai · panel")
    objectName: "panel"

    property real ap: 0
    NumberAnimation { id: entra; target: p; property: "ap"; to: 1; duration: 320 * p.f; easing.type: Easing.OutQuart }
    NumberAnimation { id: sale; target: p; property: "ap"; to: 0; duration: 220 * p.f; easing.type: Easing.InCubic
                      onFinished: puente.panelRetirado() }

    function abrir() {
        sale.stop()
        if (ap < 1) entra.restart()
        conv.anclar()
        enfocar()
        cristal()
    }
    // El desenfoque solo detrás de la pieza (redondeado). El programa lo pone en toda la ventana al mostrarla; esto lo
    // ajusta a la pieza (si el programa no sabe, se queda como estaba).
    function cristal() {
        if (!vidrio || typeof puente.cristal !== "function" || !visible) return
        puente.cristal(p, [{ x: fondo.x, y: fondo.y, w: fondo.width, h: fondo.height, r: radio }])
    }
    onHeightChanged: Qt.callLater(cristal)
    onWidthChanged: Qt.callLater(cristal)
    function salir() { if (!sale.running) { entra.stop(); sale.restart() } }
    // Llamada desde C++ cuando, con el panel abierto, se pide la barra (atajo, «Markai», el inicio): el foco aquí
    function enfocar() {
        p.requestActivate()
        campoP.forceActiveFocus()
    }

    readonly property string est: cara ? cara.estado : "reposo"
    readonly property string fraseEstado: !cara ? ""
        : cara.escuchando || cara.micPedido ? T.t("escuchando")
        : cara.pasandoATexto ? T.t("un momento…")
        : est === "pienso" ? T.t("pensando…")
        : est === "trabajo" ? T.t("trabajando…")
        : est === "hablo" ? T.t("hablando")
        : est === "permiso" ? T.t("espera tu respuesta")
        : !puente.conectado ? T.t("arrancando…")
        : cara.dictandoEn.length ? T.t("dictando")
        : cara.trabajosFondo.length ? (cara.trabajosFondo.length === 1 ? T.t("1 trabajo de fondo") : cara.trabajosFondo.length + T.t(" trabajos de fondo"))
        : ""

    // lo que va entendiendo al dictar, y «Corregir»: al campo
    Connections {
        target: p.cara ?? null
        function onAlCampo(texto) {
            if (!p.visible) return
            campoP.text = texto
            campoP.cursorPosition = campoP.text.length
        }
    }

    Shortcut { sequence: "Esc"; onActivated: puente.panel(false) }

    function enviar() {
        if (!cara || !campoP.text.trim().length) return
        cara.pedirDesdePanel(campoP.text)
        campoP.text = ""
    }

    // ── el vidrio: fijo (no se desliza con el contenido: así el desenfoque y el tinte coinciden), solo aparece ──
    // Si el programa de la cara es anterior al 20/11 no dice si hay desenfoque: entonces se supone que sí salvo en
    // «ligero» (el programa lo pide a KWin desde el 14/11). Antes salía opaco (88 %) en ese caso.
    readonly property bool vidrio: typeof puente.desenfoque === "boolean" ? puente.desenfoque : !puente.ligero
    readonly property int margen: Math.round(10 * s)
    readonly property int radio: Math.round(20 * s)
    // JC 24/11: el vidrio de Markai, uno para todo (Vidrio.qml: tinte, cuerpo 54 %, lectura 66 %, filo, brillo y sombra
    // solo por fuera). Antes la sombra caía debajo del vidrio y lo oscurecía (≈64 % de verdad, 75 % detrás del texto).
    Vidrio {
        id: fondo
        x: p.margen; y: p.margen
        width: parent.width - 2 * p.margen; height: parent.height - 2 * p.margen
        opacity: p.ap
        desenfoque: p.vidrio
        radio: p.radio
        escala: p.s
        // las placas de lectura: detrás de lo que se lee (cabecera, hilo escrito y campo) el vidrio llega al 66 %
        // (≥ 4,5:1 aun con una ventana blanca detrás); encima de lo vacío se ve el escritorio (54 %). Van detrás del
        // tinte (z -1): el total es el mismo y no tapan el filo ni el brillo.
        Rectangle {   // cabecera; se apaga hacia abajo (redondeada arriba, como la pieza)
            z: -1
            radius: p.radio
            width: parent.width; height: cabecera.height + Math.round(16 * p.s)
            gradient: Gradient {
                GradientStop { position: 0; color: fondo.placa }
                GradientStop { position: 0.7; color: fondo.placa }
                GradientStop { position: 1; color: "transparent" }
            }
        }
        Rectangle {   // el hilo escrito y el campo, desde abajo; arriba se apaga
            id: placaHilo
            z: -1
            readonly property real borde: Math.round(40 * p.s)
            readonly property real lleno: (p.conversacion && p.conversacion.count > 0 ? Math.min(conv.height, conv.alturaNatural)
                                           : vacio.contentHeight + Math.round(conv.height / 2)) + fondo.height - conv.y - conv.height
            radius: p.radio   // redondeada abajo, como la pieza (arriba se apaga: no se ve)
            width: parent.width
            height: Math.min(fondo.height - cabecera.height, lleno + borde)
            y: fondo.height - height
            gradient: Gradient {
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: Math.min(0.5, placaHilo.borde / Math.max(1, placaHilo.height)); color: fondo.placa }
                GradientStop { position: 1; color: fondo.placa }
            }
        }
    }

    Item {
        id: hoja
        width: fondo.width; height: fondo.height
        x: fondo.x + Math.round((1 - p.ap) * 40 * p.s); y: fondo.y
        opacity: p.ap

        // ── cabecera: esfera mini, nombre, estado, «+ Nueva», «⤢» (modo agente) y «✕» ──
        Item {
            id: cabecera
            width: parent.width
            height: Math.round(52 * p.s)
            MarkaiEsfera {
                id: esfera
                width: Math.round(26 * p.s); height: width
                x: Math.round(16 * p.s)
                anchors.verticalCenter: parent.verticalCenter
                respira: false
                satelites: false
                ligero: puente.ligero
                nivelOido: p.cara && p.cara.escuchando ? p.cara.nivelVoz : 0
                nivelVoz: p.cara && p.cara.estado === "hablo" ? p.cara.nivelVoz : 0
                estado: p.cara ? p.cara.estadoEsfera : "riposo"
            }
            Text {
                id: nombre
                anchors { left: esfera.right; leftMargin: Math.round(10 * p.s); verticalCenter: parent.verticalCenter }
                text: "Markai"
                color: tema.texto
                font.family: p.fuente; font.pixelSize: p.letra + 1; font.weight: Font.DemiBold
            }
            // JC 03/12: mientras trabaja (delante o de fondo), tres puntos junto a lo que dice, hasta que acaba
            Trabajando {
                id: trabajandoP
                activo: !!p.cara && p.cara.ocupada
                anchors { left: nombre.right; leftMargin: Math.round(8 * p.s); verticalCenter: parent.verticalCenter }
                punto: Math.round(5 * p.s)
            }
            Text {
                anchors { left: trabajandoP.visible ? trabajandoP.right : nombre.right; leftMargin: Math.round(8 * p.s)
                          right: botones.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                text: p.fraseEstado
                elide: Text.ElideRight
                color: tema.secundario
                font.family: p.fuente; font.pixelSize: p.px(p.letra - 2)
            }
            Row {
                id: botones
                anchors { right: parent.right; rightMargin: Math.round(12 * p.s); verticalCenter: parent.verticalCenter }
                spacing: Math.round(6 * p.s)
                Repeater {
                    model: [{ t: T.t("+ Nueva"), h: "nueva", d: T.t("Conversación nueva") },
                            { t: "⤢", h: "agente", d: T.t("Modo agente (pantalla completa)") },
                            { t: "✕", h: "cerrar", d: T.t("Cerrar el panel") }]
                    Rectangle {
                        required property var modelData
                        width: Math.max(height, eb.implicitWidth + Math.round(18 * p.s)); height: Math.round(28 * p.s)
                        radius: height / 2
                        color: zb.containsMouse ? tema.tinta(0.12) : "transparent"
                        border.color: tema.tinta(0.14); border.width: 1
                        Text { id: eb; anchors.centerIn: parent; text: modelData.t; color: tema.secundario
                               font.family: p.fuente; font.pixelSize: p.px(p.letra - 2) }
                        MouseArea {
                            id: zb; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: modelData.h === "nueva" ? p.cara.nueva()
                                     : modelData.h === "agente" ? puente.agente(true)   // el panel vuelve al salir
                                     : puente.panel(false)
                        }
                    }
                }
            }
            Rectangle { anchors.bottom: parent.bottom; x: p.radio / 2; width: parent.width - p.radio; height: 1; color: tema.tinta(0.07) }
        }

        // ── la conversación (sin cajas para la IA; la persona en burbuja tenue; preguntas fijas abajo) ──
        Conversacion {
            id: conv
            anchors { top: cabecera.bottom; bottom: pie.top; left: parent.left; right: parent.right
                      topMargin: Math.round(14 * p.s); leftMargin: Math.round(20 * p.s); rightMargin: Math.round(20 * p.s)
                      bottomMargin: Math.round(8 * p.s) }
            cara: p.cara
            modelo: p.visible ? p.conversacion : null   // oculto, sin delegados: no gasta memoria
            modo: "panel"
            letra: p.letra
            e: p.e; f: p.f
            // vacía: unas palabras para empezar
            Text {
                id: vacio
                anchors.centerIn: parent
                width: parent.width
                visible: !p.conversacion || p.conversacion.count === 0
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: T.t("Pídeme algo. Mientras trabajas, aquí sigue la conversación.")
                color: tema.secundario
                font.family: p.fuente; font.pixelSize: p.letra
            }
        }

        // ── el campo: escribir o hablar (lo dictado se ve aquí mientras hablas) ──
        Rectangle {
            id: pie
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                      leftMargin: Math.round(16 * p.s); rightMargin: Math.round(16 * p.s); bottomMargin: Math.round(14 * p.s) }
            height: Math.round(46 * p.s)
            radius: height / 2
            color: tema.tinta(0.08)
            border.color: p.cara && (p.cara.escuchando || p.cara.micPedido) ? tema.acentoA(0.7)
                        : campoP.activeFocus ? tema.acentoA(0.3) : tema.tinta(0.16)
            border.width: p.cara && (p.cara.escuchando || p.cara.micPedido) ? 1.5 : 1
            MouseArea { anchors.fill: parent; onClicked: campoP.forceActiveFocus() }
            TextInput {
                id: campoP
                activeFocusOnTab: true   // Tab lleva a los botones de lo que espera respuesta (Sí/No…) y vuelve
                x: Math.round(16 * p.s)
                width: parent.width - x - mic.width - Math.round(16 * p.s) - (rayitos.visible ? rayitos.width + Math.round(8 * p.s) : 0)
                anchors.verticalCenter: parent.verticalCenter
                color: p.cara && p.cara.escuchando ? tema.tinta(0.85) : tema.fuerte
                selectionColor: tema.seleccion
                font.family: p.fuente; font.pixelSize: p.letra
                clip: true
                selectByMouse: true
                cursorDelegate: Rectangle { width: 2; color: tema.fuerte; visible: campoP.activeFocus }
                Keys.onReturnPressed: p.enviar()
                Keys.onEnterPressed: p.enviar()
                Text {
                    anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                    visible: campoP.text.length === 0
                    elide: Text.ElideRight
                    text: !p.cara ? "" : p.cara.avisoCampo.length ? p.cara.avisoCampo : p.cara.avisoDictado.length ? p.cara.avisoDictado : p.cara.esperaClave ? T.t("Pega la clave arriba, o pídeme otra cosa")
                          : p.cara.pasandoATexto ? T.t("Te entendí; un momento…")
                          : p.cara.escuchando || p.cara.micPedido ? T.t("Te escucho… al callar lo mando") : T.t("Pídeme algo")
                    color: tema.secundario; font: campoP.font   // ≥ 4,5:1 sobre la placa (66 %), también con una ventana blanca detrás
                }
            }
            // JC 22/11 (Asus): con el panel abierto y escuchando no se movía nada (la barrita de las ondas vive en la
            // barra, que se esconde con el panel; aquí solo estaba la esfera de 26 px): parecía sordo. Las mismas siete
            // rayas que la barra, movidas por los voz.nivel del oído que ya llegan (~7 por segundo): sin reloj propio,
            // no gasta nada si no hay voz y en reposo ni se dibujan.
            Row {
                id: rayitos
                visible: !!p.cara && (p.cara.escuchando || p.cara.micPedido)
                spacing: Math.round(3 * p.s)
                anchors { right: mic.left; rightMargin: Math.round(8 * p.s); verticalCenter: parent.verticalCenter }
                readonly property var dibujo: [0.45, 0.8, 0.6, 1.0, 0.7, 0.9, 0.5]
                readonly property real fuerza: !p.cara || p.cara.nivelVoz < 0.04 ? 0 : Math.min(1, p.cara.nivelVoz * 1.8)
                Repeater {
                    model: rayitos.visible ? 7 : 0
                    Rectangle {
                        required property int index
                        width: Math.max(2, Math.round(3 * p.s)); radius: width / 2
                        height: Math.round((3 + 17 * rayitos.fuerza * rayitos.dibujo[(index * 3 + p.cara.pasoVoz) % 7]) * p.s)
                        anchors.verticalCenter: parent.verticalCenter
                        color: tema.fuerte
                        opacity: rayitos.fuerza > 0 ? 0.95 : 0.5
                        Behavior on height { NumberAnimation { duration: puente.ligero ? 66 : 110 } }
                    }
                }
            }
            Rectangle {
                id: mic
                width: Math.round(32 * p.s); height: width; radius: width / 2
                anchors { right: parent.right; rightMargin: Math.round(7 * p.s); verticalCenter: parent.verticalCenter }
                readonly property bool lleno: !!p.cara && (p.cara.escuchando || p.cara.micPedido)
                opacity: p.cara && p.cara.hayOido ? 1 : 0.6
                color: lleno ? tema.fuerte : (zm.containsMouse ? tema.tinta(0.15) : "transparent")
                border.color: tema.tinta(0.4); border.width: 1
                Item {   // micrófono dibujado (como en la barra)
                    visible: !mic.lleno
                    width: 12 * p.s; height: 17 * p.s
                    anchors.centerIn: parent
                    Rectangle { x: 3 * p.s; width: 6 * p.s; height: 10 * p.s; radius: width / 2; color: "transparent"; border.color: tema.secundario; border.width: 1.4 }
                    Item {
                        y: 6 * p.s; width: parent.width; height: 6 * p.s; clip: true
                        Rectangle { y: -6 * p.s; width: parent.width; height: 12 * p.s; radius: width / 2; color: "transparent"; border.color: tema.secundario; border.width: 1.4 }
                    }
                    Rectangle { x: (parent.width - width) / 2; y: 12 * p.s; width: 1.4; height: 3 * p.s; color: tema.secundario }
                    Rectangle { x: (parent.width - width) / 2; y: 15 * p.s; width: 6 * p.s; height: 1.4; radius: 1; color: tema.secundario }
                }
                // mientras escucha: tocar = mandar ya lo dicho (como en la barra)
                Rectangle { visible: mic.lleno; anchors.centerIn: parent; width: 10 * p.s; height: width; radius: 2; color: tema.sobreLleno }
                MouseArea { id: zm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: { p.cara.microfono(); campoP.forceActiveFocus() } }
            }
        }
    }
}
