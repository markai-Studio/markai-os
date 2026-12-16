// SPDX-License-Identifier: GPL-3.0-or-later
// Una tarjeta de la conversación (interaccion.md §2.3).
// Clases: respuesta · hecho (+Deshacer) · pregunta (Sí/No) · lista · progreso · no_entendi (Buscar/Nota/Corregir) · aviso
//         · clave (contraseña del wifi: campo propio, oculto; lo escrito solo sale por la señal «clave»)
//         · yo (lo que pidió la persona) · pasos (lo que fue haciendo: líneas en mono con ✓/●, plegadas al terminar).
// Modos: «barra» (la caja de cristal de antes, letra grande) y, desde la maqueta del 14/11, «panel» y «agente»: texto
// limpio sin caja, la persona en una burbuja tenue, letra de lectura (15–17 px). La barra rápida, el panel y el modo
// agente usan el modo sin caja; la letra la decide quien la pone (propiedad «letra»).
// Solo se anima opacidad y posición (barato en Intel HD 3000/4000).
import QtQuick
import "Textos.js" as T

Item {
    id: t
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property string clase: "respuesta"
    property string texto: ""
    property var detalle: []
    property int maxFilas: 5             // filas de una lista (la de «configura» enseña todas: hasta 8)
    property var botones: []
    property var qr: []                 // JC 25/11: un código QR (filas de «0»/«1» que pone el núcleo, nunca una imagen)
    property real progreso: -1
    property bool respondida: false     // ya se pulsó un botón: se espera al núcleo («pasos»: ya terminó)
    property string red: ""             // clase «clave»: la red del wifi, o «ia:groq»… para la clave de una IA
    property string nota: ""            // nota corta en Sabbia («Esa contraseña no vale»)
    // JC 03/12 (2912g): la respuesta tardía de «instala Microsoft Teams» salió tras «instala Steam» y parecía de Steam.
    // El núcleo dice a qué pedido contesta cuando es uno de antes (pasó a fondo): «Sobre: instala Microsoft Teams»
    property string sobre: ""
    // Tercera revisión 28/11 (A1): el código de una orden delicada («R457») no se le da a la accesibilidad (AT-SPI: lo
    // podría leer cualquier programa de la sesión); se ve, pero no se expone
    readonly property bool privado: /\b[DFHJKMNPRTX][1-9][0-9]{2}\b/.test(texto)
    property real e: 1                  // escala del kit (1920×1080 = 1)
    property real f: 1                  // factor de duraciones (0,6 en «básico»)
    property int letra: 15              // letra de lectura en los modos sin caja (px)
    // «barra»: una hoja de cristal por tarjeta (lo de antes); «panel» y «agente»: sin caja, texto limpio
    property string modo: "barra"
    property bool escCierra: false      // en la barra rápida, Esc siempre la cierra (JC 24/11): no se queda en un botón
    readonly property bool plano: modo !== "barra"
    signal toque(string accion, int fila)
    signal clave(string texto)          // solo la tarjeta «clave»; el texto no se guarda en ningún otro sitio
    // JC 03/12 (2912h): «solo deja copiar un mensaje»: en el hilo, el clic derecho ofrece también «Copiar todo»
    // (la conversación entera, Tú/Markai); la arma Conversacion.qml, que es quien ve todas las tarjetas
    property bool conTodo: false
    signal copiarTodo()

    // Un clic en un botón que acaba de aparecer bajo el ratón no cuenta (evita confirmar sin querer).
    property double nacio: Date.now()
    onBotonesChanged: { nacio = Date.now(); deshacerVisible = true }
    onRespondidaChanged: if (!respondida) nacio = Date.now()

    // Para las pruebas automáticas: escribe en el campo de la contraseña y lo envía como si se pulsara Intro.
    function probarClave(texto) { if (cargaClave.item) { cargaClave.item.campo.text = texto; cargaClave.item.enviar() } }

    implicitHeight: caja.height
    height: implicitHeight

    readonly property string fuente: "Schibsted Grotesk"
    readonly property string mono: "JetBrains Mono"
    // Cristal oscuro, como la barra (06/11: las tarjetas blancas rompían la pieza): un solo sitio para los colores
    // 14/11: más transparente; detrás, KWin desenfoca el escritorio (zonas de cristal), así se lee igual
    readonly property color cFondo: tema.vidrio(0.72)       // rgba(24,26,32,0.72)
    readonly property color cBorde: tema.tinta(0.12)
    readonly property color cTexto: tema.texto
    // lo secundario: sin caja (panel, modo agente, barra) va sobre vidrio, así que más claro (≥ 4,5:1, JC 22/11)
    readonly property color cSuave: plano ? tema.secundario : tema.tenue
    readonly property color cLinea: tema.tinta(0.15)
    readonly property color cAcento: tema.acento         // Cielo
    readonly property color cBien: tema.bien           // el ✓ de los pasos (maqueta 14/11)
    readonly property color cCampo: tema.campo
    // tamaños: en los modos sin caja salen de «letra»; en «barra», los de antes
    readonly property real tTexto: px(plano ? letra : (clase === "respuesta" || clase === "alarma" ? 24 : 21) * e)
    readonly property real tPeque: plano ? px(letra - 4) : px(13 * e)
    function px(n) { return Math.max(13, Math.round(n)) }   // ninguna letra por debajo de 13 px (auditoría 22/11)
    readonly property real tBoton: plano ? Math.round(letra * 2.3) : 40 * e
    // Solo se etiqueta lo que pide algo o avisa (14/11: «MARKAI» encima de cada respuesta era ruido)
    readonly property var etiquetas: ({ respuesta: "", hecho: "", pregunta: T.t("¿LO HAGO?"), lista: "",
                                        progreso: T.t("EN MARCHA"), no_entendi: T.t("NO TE ENTENDÍ"), aviso: T.t("AVISO"), alarma: T.t("RECORDATORIO"),
                                        clave: red === "ia:correo" ? T.t("CONTRASEÑA DE TU CORREO")
                                               : red.startsWith("ia:") ? T.t("CLAVE DE TU IA") : T.t("CONTRASEÑA DEL WIFI") })
    readonly property var nombres: ({ si: T.t("Sí"), no: "No", deshacer: T.t("Deshacer"), buscar: T.t("Buscarlo"), nota: T.t("Guardar como nota"),
                                      corregir: T.t("Corregir"), parar: T.t("Parar"), abrir: T.t("Abrir"),
                                      hecho: T.t("Hecho"), posponer: T.t("En 10 min"), seguir: T.t("Seguir"),
                                      imprimir: T.t("Imprimir"), guardar: T.t("Guardar así"), fondo: T.t("Seguir de fondo") })

    // ── copiar (JC 03/12: «no puedo seleccionar ni copiar nada de lo que escribe») ──
    // Lo que escribe se selecciona con el ratón (Ctrl+C lo copia); clic derecho: «Copiar» (lo seleccionado o la tarjeta
    // entera); las órdenes de la terminal («$ …») llevan su botón «Copiar». Sin C++: el portapapeles de un TextEdit.
    // Con un código de una orden delicada («R457») a la vista no se copia la tarjeta (lo leería cualquier programa;
    // ver «privado»): sí sus órdenes.
    readonly property var ordenes: (detalle || []).map(d => String(d)).filter(d => d.indexOf("$ ") === 0)
    function textoEntero() {
        const partes = []
        const base = clase === "no_entendi" ? T.t("No entendí qué hacer con «") + texto + T.t("»") : texto
        if (base.trim().length) partes.push(base.trim())
        if (clase !== "pasos")
            for (const d of (detalle || [])) partes.push(String(d))
        return partes.join("\n")
    }
    function copiar(s) {
        if (!s || !s.length) return
        portapapeles.text = s
        portapapeles.selectAll()
        portapapeles.copy()
        portapapeles.text = ""
    }
    function copiarTarjeta() {
        if (privado) return
        copiar(textoYo.selectedText.length ? textoYo.selectedText : textoEntero())
    }
    function copiarOrdenes() { copiar(ordenes.map(o => o.slice(2)).join("\n")) }
    TextEdit { id: portapapeles; visible: false; textFormat: TextEdit.PlainText; Accessible.ignored: true }

    // «Deshacer» se ve 10 s; luego queda en el registro («Lo que hice»).
    property bool deshacerVisible: true
    Timer { running: t.clase === "hecho" && t.botones.indexOf("deshacer") >= 0; interval: 10000; onTriggered: t.deshacerVisible = false }

    // Entrada: sube 14 px y aparece (settle). Sin escalas.
    opacity: 0
    transform: Translate { id: sube; y: 14 * t.e }
    Component.onCompleted: entrada.start()
    ParallelAnimation {
        id: entrada
        NumberAnimation { target: t; property: "opacity"; to: 1; duration: 400 * t.f; easing.type: Easing.OutQuart }
        NumberAnimation { target: sube; property: "y"; to: 0; duration: 600 * t.f; easing.type: Easing.OutQuart }
    }

    // «yo»: lo que pidió la persona (JC 11/11: la conversación se seguía mal)
    readonly property bool esYo: clase === "yo"
    // Una tabla en Markdown (« | gasto | valor | ») se dibuja como tabla (JC 11/11: «salió feita dentro del texto»)
    readonly property bool conTabla: /^\s*\|.*\|\s*$/m.test(texto)
    // …y sin rejilla (14/11): cada fila, nombre a la izquierda y cifra a la derecha; el total, en negrita
    readonly property var filasTabla: {
        if (!conTabla) return []
        const filas = []
        for (const l of texto.split("\n")) {
            if (!/^\s*\|.*\|\s*$/.test(l) || /^\s*\|[\s:|-]+\|\s*$/.test(l)) continue
            filas.push(l.trim().replace(/^\||\|$/g, "").split("|").map(c => c.replace(/\*\*/g, "").trim()))
        }
        return filas
    }
    readonly property string textoSinTabla: conTabla ? texto.split("\n").filter(l => !/^\s*\|.*\|\s*$/.test(l)).join("\n").trim() : texto

    // Un poco de formato (negritas, viñetas, títulos) sin abrir la puerta a HTML ni a imágenes: primero se escapa
    // todo lo que escribió la IA y luego solo se ponen nuestras etiquetas. Con texto enriquecido de verdad, una
    // respuesta con <img src="http://…"> haría que el equipo descargara cosas solo con mirarla.
    function enriquecido(s) {
        const esc = (s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
        // una línea vacía entre párrafos es media línea, no una entera (fotos 14/11: quedaba mucho hueco)
        const lineas = esc.replace(/\n{3,}/g, "\n\n").split("\n").map(l => {
            if (!l.trim()) return '<font size="1">&nbsp;</font>'
            let m = /^\s{0,3}#{1,6}\s+(.*)$/.exec(l)
            if (m) return "<b>" + m[1] + "</b>"
            m = /^\s*[-*•]\s+(.*)$/.exec(l)
            if (m) return "&nbsp;&nbsp;•&nbsp;&nbsp;" + m[1]
            return l
        })
        return lineas.join("<br>").replace(/\*\*([^*<]+)\*\*/g, "<b>$1</b>")
    }

    // Cajita tenue (solo en los modos sin caja) para lo que espera una decisión: que no se pierda entre el texto
    readonly property bool destacada: plano && !respondida && (clase === "pregunta" || clase === "clave" || clase === "alarma")

    Rectangle {
        id: caja
        width: parent.width
        anchors.right: parent.right
        height: col.implicitHeight + 2 * pad
        radius: t.plano ? Math.round(t.letra * 0.9) : 20 * t.e
        color: t.plano ? (t.destacada ? tema.tinta(0.07) : "transparent") : (t.esYo ? "transparent" : t.cFondo)
        readonly property real pad: t.plano ? (t.destacada ? Math.round(t.letra * 0.9) : 0) : t.esYo ? 2 * t.e : 22 * t.e
        // sin sombra animada: un filo de luz muy suave basta sobre cualquier fondo
        border.color: t.clase === "alarma" && !t.respondida ? t.cAcento : t.cBorde
        border.width: t.plano ? (t.destacada ? 1 : 0) : (t.esYo ? 0 : 1)

        Column {
            id: col
            x: caja.pad; y: caja.pad
            width: caja.width - 2 * caja.pad
            spacing: t.plano ? Math.round(t.letra * 0.55) : 10 * t.e

            // JC 03/12: a qué pedido de antes contesta (solo si el núcleo lo dice: pasó a fondo al pedir otra cosa)
            Text {
                id: lineaSobre
                visible: t.sobre.length > 0 && !t.esYo
                width: parent.width
                text: T.t("Sobre: ") + t.sobre
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: t.cSuave
                font.family: t.fuente; font.pixelSize: t.tPeque; font.italic: true
            }

            // etiqueta en mono (kit: 13 px, 0,1 em, mayúsculas)
            Row {
                visible: !t.esYo && (t.clase === "hecho" || (t.etiquetas[t.clase] ?? "") !== "")
                spacing: 8 * t.e
                Rectangle {   // marca de «hecho»: círculo Cielo con ✓
                    visible: t.clase === "hecho"
                    width: (t.plano ? t.letra : 16 * t.e); height: width; radius: width / 2; color: t.cAcento
                    anchors.verticalCenter: parent.verticalCenter
                    Text { anchors.centerIn: parent; text: "✓"; color: tema.sobreAcento; font.pixelSize: parent.width * 0.7; font.family: t.fuente; font.weight: Font.Bold }
                }
                Rectangle {   // recordatorio: punto Cielo que late mientras suena (2 min, como el sonido)
                    id: puntoAlarma
                    property bool sonando: true
                    visible: t.clase === "alarma"
                    width: 10 * t.e; height: width; radius: width / 2; color: t.cAcento
                    anchors.verticalCenter: parent.verticalCenter
                    Timer { running: t.clase === "alarma"; interval: 120000; onTriggered: puntoAlarma.sonando = false }
                    SequentialAnimation on opacity {
                        running: t.clase === "alarma" && !t.respondida && puntoAlarma.sonando; loops: Animation.Infinite
                        NumberAnimation { to: 0.3; duration: 600; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 1; duration: 600; easing.type: Easing.InOutSine }
                    }
                }
                Rectangle {   // aviso: punto Sabbia (el color de error del kit)
                    visible: t.clase === "aviso"
                    width: 8 * t.e; height: width; radius: width / 2; color: tema.nota
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: t.etiquetas[t.clase] ?? ""
                    color: t.cSuave
                    font.family: t.mono; font.pixelSize: t.tPeque; font.weight: Font.Medium
                    font.letterSpacing: t.plano ? 1.1 : 1.3 * t.e
                }
            }

            // lo que pidió la persona, en los modos sin caja: burbuja tenue a la derecha (maqueta 14/11)
            Item {
                visible: t.plano && t.esYo
                width: parent.width
                height: burbuja.height
                TextMetrics { id: medidaYo; font: textoBurbuja.font; text: t.esYo ? t.texto : "" }
                Rectangle {
                    id: burbuja
                    readonly property real padH: Math.round(t.letra * 0.8)
                    readonly property real padV: Math.round(t.letra * 0.45)
                    anchors.right: parent.right
                    width: Math.min(parent.width * 0.85, medidaYo.advanceWidth + 2 * padH + 2)
                    height: textoBurbuja.implicitHeight + 2 * padV
                    radius: Math.round(t.letra * 0.8)
                    color: tema.tinta(0.08)
                    Text {
                        id: textoBurbuja
                        x: burbuja.padH; y: burbuja.padV
                        width: burbuja.width - 2 * burbuja.padH
                        text: t.texto
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        color: tema.secundario
                        font.family: t.fuente; font.pixelSize: t.px(t.letra)
                        lineHeight: 1.3
                    }
                }
            }

            // lo que escribe: se selecciona y se copia (JC 03/12). Solo lectura; el formato es el de siempre (lo escrito
            // por la IA se escapa antes y solo se ponen nuestras etiquetas: ni imágenes ni enlaces de fuera)
            TextEdit {
                id: textoYo
                Accessible.ignored: t.privado
                width: parent.width
                visible: (t.clase === "no_entendi" || t.textoSinTabla.length > 0) && !(t.plano && t.esYo) && t.clase !== "pasos"
                text: t.plano ? "<div style=\"line-height:145%\">"
                                + (t.clase === "no_entendi" ? t.enriquecido(T.t("No entendí qué hacer con «") + t.texto + T.t("»"))
                                                            : t.enriquecido(t.textoSinTabla)) + "</div>"
                      : t.clase === "no_entendi" ? T.t("No entendí qué hacer con «") + t.texto + T.t("»")
                      : t.esYo ? T.t("«") + t.texto + T.t("»") : t.textoSinTabla
                textFormat: t.plano ? TextEdit.RichText : TextEdit.PlainText
                horizontalAlignment: !t.plano && t.esYo ? TextEdit.AlignRight : TextEdit.AlignLeft
                color: t.esYo ? tema.secundario : t.cTexto
                wrapMode: TextEdit.Wrap
                font.family: t.fuente
                font.pixelSize: t.px(t.esYo ? 16 * t.e : t.tTexto)
                font.weight: t.plano || t.esYo ? Font.Normal : Font.Medium
                readOnly: true
                selectByMouse: !t.privado
                persistentSelection: false
                activeFocusOnPress: !t.privado   // Ctrl+C copia lo seleccionado (el foco vuelve al campo al escribir)
                selectionColor: tema.seleccion
                selectedTextColor: tema.fuerte
            }

            // los pasos: una línea en mono por paso (✓ hecho, ● ahora); al terminar, plegados en una sola línea
            Item {
                id: bloquePasos
                property bool abierto: false
                readonly property var lista: t.clase === "pasos" ? (t.detalle || []) : []
                readonly property bool plegado: t.respondida && lista.length > 2 && !abierto
                visible: t.clase === "pasos" && lista.length > 0
                width: parent.width
                height: colPasosT.implicitHeight
                Rectangle { width: 2; height: parent.height; color: tema.acentoA(0.35) }
                Column {
                    id: colPasosT
                    x: Math.round(t.letra * 0.8)
                    width: parent.width - x
                    spacing: Math.round(t.letra * 0.25)
                    Text {
                        visible: bloquePasos.plegado
                        width: parent.width
                        text: "<font color=\"" + t.cBien + T.t("\">✓</font>  Hice ") + bloquePasos.lista.length + T.t(" pasos  ▸")
                        textFormat: Text.StyledText
                        color: t.cSuave
                        font.family: t.mono; font.pixelSize: t.px(t.letra - 3)
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bloquePasos.abierto = true }
                    }
                    Repeater {
                        // mientras trabaja, los cuatro últimos; al terminar, todos (si se despliegan)
                        model: bloquePasos.plegado ? [] : t.respondida ? bloquePasos.lista : bloquePasos.lista.slice(-4)
                        Row {
                            id: lineaP
                            required property string modelData
                            required property int index
                            readonly property bool ahora: !t.respondida && index === Math.min(4, bloquePasos.lista.length) - 1
                            width: colPasosT.width
                            spacing: Math.round(t.letra * 0.45)
                            Text {
                                id: marcaP
                                text: lineaP.ahora ? "●" : "✓"
                                color: lineaP.ahora ? t.cAcento : t.cBien
                                font.family: t.mono; font.pixelSize: t.px(t.letra - 3)
                            }
                            Text {
                                width: parent.width - marcaP.width - parent.spacing
                                text: lineaP.modelData
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: lineaP.ahora ? tema.secundario : t.cSuave
                                font.family: t.mono; font.pixelSize: t.px(t.letra - 3)
                            }
                        }
                    }
                    Text {
                        visible: t.respondida && bloquePasos.abierto && bloquePasos.lista.length > 2
                        text: T.t("▴ Plegar")
                        color: t.cSuave
                        font.family: t.mono; font.pixelSize: t.px(t.letra - 4)
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bloquePasos.abierto = false }
                    }
                }
            }

            // la tabla, en filas limpias
            Column {
                width: parent.width
                visible: t.filasTabla.length > 0
                Repeater {
                    model: t.filasTabla
                    Item {
                        id: filaT
                        required property var modelData
                        required property int index
                        readonly property bool cabeza: index === 0
                        readonly property bool total: /^total/i.test(modelData[0] || "")
                        width: parent.width
                        height: t.plano ? Math.round(t.letra * (filaT.cabeza ? 1.9 : 2.3)) : (filaT.cabeza ? 30 : 36) * t.e
                        readonly property real letraFila: t.px(filaT.cabeza ? t.tPeque : t.plano ? t.letra : 18 * t.e)
                        Rectangle { visible: !filaT.cabeza; width: parent.width; height: 1; color: t.cLinea }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width * 0.6
                            text: filaT.modelData[0] || ""
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            color: filaT.cabeza ? t.cSuave : t.cTexto
                            font.family: filaT.cabeza ? t.mono : t.fuente
                            font.pixelSize: filaT.letraFila
                            font.letterSpacing: filaT.cabeza ? 1.2 : 0
                            font.capitalization: filaT.cabeza ? Font.AllUppercase : Font.MixedCase
                            font.weight: filaT.total ? Font.Bold : Font.Normal
                        }
                        Text {
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            width: parent.width * 0.38
                            horizontalAlignment: Text.AlignRight
                            text: filaT.modelData.slice(1).join("  ")
                            textFormat: Text.PlainText
                            elide: Text.ElideLeft
                            color: filaT.cabeza ? t.cSuave : t.cTexto
                            font.family: filaT.cabeza ? t.mono : t.fuente
                            font.pixelSize: filaT.letraFila
                            font.letterSpacing: filaT.cabeza ? 1.2 : 0
                            font.capitalization: filaT.cabeza ? Font.AllUppercase : Font.MixedCase
                            font.weight: filaT.total ? Font.Bold : Font.Medium
                            font.features: { "tnum": 1 }
                        }
                    }
                }
            }

            // nota corta en Sabbia (p. ej. contraseña equivocada)
            Row {
                visible: t.nota.length > 0
                spacing: 8 * t.e
                Rectangle { width: 8 * t.e; height: width; radius: width / 2; color: tema.nota; anchors.verticalCenter: parent.verticalCenter }
                Text { text: t.nota; textFormat: Text.PlainText; color: t.plano ? tema.notaTexto : tema.nota; font.family: t.fuente
                       font.pixelSize: t.px(t.plano ? t.letra : 16 * t.e); font.weight: Font.Medium }
            }

            // JC 25/11: un código QR (el de KDE Connect para el celular). Lo dibuja aquí, módulo a módulo, de las filas
            // que manda el núcleo: sin imágenes de fuera ni paquetes. Fondo blanco con su margen (lo pide la cámara).
            Canvas {
                id: lienzoQr
                readonly property int n: (t.qr || []).length
                readonly property int modulo: Math.max(4, Math.round(5 * t.e))
                visible: n > 0
                width: visible ? (n + 8) * modulo : 0
                height: width
                onPaint: {
                    const g = getContext("2d")
                    g.reset()
                    g.fillStyle = "#FFFFFF"
                    g.fillRect(0, 0, width, height)
                    g.fillStyle = "#000000"
                    for (let y = 0; y < n; y++) {
                        const fila = String(t.qr[y])
                        for (let x = 0; x < fila.length; x++)
                            if (fila[x] === "1") g.fillRect((x + 4) * modulo, (y + 4) * modulo, modulo, modulo)
                    }
                }
                onNChanged: requestPaint()
                Connections { target: t; function onQrChanged() { lienzoQr.requestPaint() } }
            }

            // detalle de una pregunta u otra tarjeta: lista compacta, sin acciones (p. ej. qué controladores instalará)
            Column {
                width: parent.width
                visible: t.clase !== "lista" && t.clase !== "pasos" && (t.detalle || []).length > 0
                spacing: 3 * t.e
                Repeater {
                    model: t.clase !== "lista" && t.clase !== "pasos" ? (t.detalle || []).slice(0, 8) : []
                    Row {
                        required property var modelData
                        width: parent.width
                        spacing: 8 * t.e
                        Text { text: "·"; color: t.cSuave; font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra : 15 * t.e); font.weight: Font.Bold }
                        Text {
                            visible: String(modelData).indexOf("$ ") !== 0
                            width: parent.width - 16 * t.e
                            text: modelData
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            color: tema.secundario
                            font.family: t.fuente
                            font.pixelSize: t.px(t.plano ? t.letra - 1 : 15 * t.e)
                        }
                        // JC 27/11 (terminal con permiso): la orden («$ …») se ve ENTERA, en letra de terminal, nunca
                        // cortada con «…»: la persona confirma exactamente lo que se ejecuta. JC 03/12: y se selecciona
                        TextEdit {
                            visible: String(modelData).indexOf("$ ") === 0
                            width: parent.width - 16 * t.e
                            text: visible ? modelData : ""
                            textFormat: TextEdit.PlainText
                            wrapMode: TextEdit.WrapAnywhere
                            readOnly: true
                            selectByMouse: true
                            persistentSelection: false
                            selectionColor: tema.seleccion
                            selectedTextColor: tema.fuerte
                            color: tema.fuerte
                            font.family: "monospace"
                            font.pixelSize: t.px(t.plano ? t.letra - 1 : 15 * t.e)
                        }
                    }
                }
            }

            // JC 03/12: «Copiar» en las tarjetas con una orden de la terminal (copia las órdenes, sin el «$ »)
            Rectangle {
                id: botonCopiar
                property bool copiado: false
                visible: t.ordenes.length > 0
                width: textoCopiar.implicitWidth + (t.plano ? Math.round(t.letra * 1.6) : 28 * t.e)
                height: t.plano ? Math.round(t.letra * 2) : 34 * t.e
                radius: height / 2
                color: zonaCopiar.containsMouse ? tema.tinta(0.1) : "transparent"
                border.color: activeFocus ? t.cAcento : tema.tinta(0.3); border.width: activeFocus ? 2 : 1
                function pulsar() { t.copiarOrdenes(); copiado = true; copiadoTimer.restart() }
                activeFocusOnTab: visible
                Keys.onReturnPressed: pulsar()
                Keys.onSpacePressed: pulsar()
                Accessible.role: Accessible.Button
                Accessible.name: T.t("Copiar la orden")
                Accessible.onPressAction: pulsar()
                Text {
                    id: textoCopiar
                    anchors.centerIn: parent
                    text: botonCopiar.copiado ? T.t("Copiado ✓") : T.t("Copiar")
                    color: t.cTexto
                    font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra - 1 : 15 * t.e); font.weight: Font.Medium
                }
                Timer { id: copiadoTimer; interval: 1500; onTriggered: botonCopiar.copiado = false }
                MouseArea {
                    id: zonaCopiar
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: botonCopiar.pulsar()
                }
            }

            // contraseña del wifi: campo propio (oculto, sin autocompletar). Tras enviarla se destruye el campo.
            Loader {
                id: cargaClave
                width: parent.width
                active: t.clase === "clave" && !t.respondida && t.visible   // la copia oculta del hilo no se queda el teclado
                visible: active
                sourceComponent: campoClave
                onLoaded: item.campo.forceActiveFocus()
            }
            Text {
                visible: t.clase === "clave" && t.respondida
                text: t.red.startsWith("ia:") ? T.t("Comprobando tu clave…") : T.t("Conectando a «") + t.red + T.t("»…")
                textFormat: Text.PlainText
                color: t.cSuave; font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra : 16 * t.e)
            }

            // lista: hasta 5 filas; pulsar una = abrirla
            Column {
                width: parent.width
                visible: t.clase === "lista"
                Repeater {
                    model: t.clase === "lista" ? (t.detalle || []).slice(0, t.maxFilas) : []
                    Item {
                        id: fila
                        required property var modelData
                        required property int index
                        width: parent.width; height: t.plano ? Math.round(t.letra * 2.5) : 40 * t.e
                        opacity: 0
                        Component.onCompleted: filaAnim.start()
                        SequentialAnimation {
                            id: filaAnim
                            PauseAnimation { duration: (120 + 120 * fila.index) * t.f }
                            NumberAnimation { target: fila; property: "opacity"; to: 1; duration: 300 * t.f; easing.type: Easing.OutQuart }
                        }
                        Rectangle { width: parent.width; height: 1; color: t.cLinea }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 30 * t.e
                            text: fila.modelData
                            textFormat: Text.PlainText
                            elide: Text.ElideMiddle
                            color: zonaFila.containsMouse ? tema.fuerte : tema.secundario
                            font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra : 17 * t.e)
                        }
                        Text {
                            visible: t.clase === "lista"
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            text: "→"; color: zonaFila.containsMouse ? tema.fuerte : t.cSuave
                            font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra : 17 * t.e)
                        }
                        MouseArea {
                            id: zonaFila
                            anchors.fill: parent
                            enabled: t.clase === "lista"
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: t.toque("abrir", fila.index)
                        }
                    }
                }
            }

            // progreso: línea fina blanca (el azul es solo de la esfera)
            Rectangle {
                visible: t.progreso >= 0
                width: parent.width; height: 4 * t.e; radius: height / 2
                color: t.cLinea
                Rectangle {
                    height: parent.height; radius: parent.radius; color: tema.fuerte
                    width: parent.width * Math.max(0, Math.min(1, t.progreso))
                    Behavior on width { NumberAnimation { duration: 450 * t.f; easing.type: Easing.OutQuart } }
                }
            }

            // botones en píldora: el primero, blanco; el resto, con contorno
            Flow {
                width: parent.width
                spacing: 8 * t.e
                visible: botonesVisibles.length > 0
                topPadding: 4 * t.e
                readonly property var botonesVisibles: (t.botones || []).filter(b => b !== "deshacer" || t.deshacerVisible)
                Repeater {
                    model: parent.botonesVisibles
                    Rectangle {
                        id: boton
                        required property string modelData
                        required property int index
                        readonly property bool principal: index === 0
                        // Teclado (auditoría 22/11): Tab llega a cada botón; Intro o Espacio lo pulsan; Esc dice «No» si
                        // la tarjeta lo ofrece. Un botón recién salido no cuenta (como con el ratón: 400 ms).
                        function pulsar() { if (!t.respondida && Date.now() - t.nacio > 400) t.toque(boton.modelData, -1) }
                        readonly property bool conNo: !t.respondida && (t.botones || []).indexOf("no") >= 0
                        activeFocusOnTab: !t.respondida
                        Keys.onReturnPressed: pulsar()
                        Keys.onEnterPressed: pulsar()
                        Keys.onSpacePressed: pulsar()
                        // Esc es del modo agente y del panel (salir): con el foco aquí y un «No», se queda aquí. En la
                        // barra rápida no: Esc la cierra, y cerrar con la pregunta sin contestar ya es «no lo hago».
                        Keys.onShortcutOverride: (ev) => { ev.accepted = ev.key === Qt.Key_Escape && boton.conNo && !t.escCierra }
                        Keys.onEscapePressed: (ev) => { if (boton.conNo && !t.escCierra && Date.now() - t.nacio > 400) t.toque("no", -1); else ev.accepted = false }
                        Accessible.role: Accessible.Button
                        Accessible.name: etiqueta.text
                        Accessible.description: t.etiquetas[t.clase] ?? ""
                        Accessible.onPressAction: pulsar()
                        height: t.tBoton
                        width: etiqueta.implicitWidth + (t.plano ? Math.round(t.letra * 2) : 36 * t.e)
                        radius: height / 2
                        color: principal ? (zona.pressed ? tema.llenoPulsado : tema.fuerte) : (zona.containsMouse ? tema.tinta(0.1) : "transparent")
                        // con el foco del teclado: un aro Cielo de 2 px (se ve sobre el blanco y sobre el vidrio)
                        border.color: activeFocus ? t.cAcento : principal ? tema.fuerte : tema.tinta(0.3)
                        border.width: activeFocus ? 2 : 1
                        opacity: t.respondida ? 0.4 : 1
                        scale: zona.pressed ? 0.96 : 1
                        Behavior on scale { NumberAnimation { duration: 120 * t.f } }
                        Text {
                            id: etiqueta
                            anchors.centerIn: parent
                            text: t.nombres[boton.modelData] ?? boton.modelData
                            color: boton.principal ? tema.sobreLleno : t.cTexto
                            font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra : 16 * t.e); font.weight: Font.Medium
                        }
                        MouseArea {
                            id: zona
                            anchors.fill: parent
                            enabled: !t.respondida
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: boton.pulsar()
                        }
                    }
                }
            }
        }
    }

    // Clic derecho en la tarjeta: «Copiar» donde se pulsó (solo el botón derecho: el izquierdo sigue a lo de debajo,
    // seleccionar, los botones y deslizar). Se va sola a los 4 s o al copiar.
    MouseArea {
        id: zonaDerecha
        anchors.fill: caja
        z: 10
        acceptedButtons: Qt.RightButton
        enabled: !t.privado || t.ordenes.length > 0
        onPressed: (ev) => {
            const ancho = menuCopiar.width + (menuTodo.visible ? menuTodo.width : 0)
            menuCopiar.x = Math.max(0, Math.min(ev.x, t.width - ancho))
            menuCopiar.y = Math.max(0, Math.min(ev.y, caja.height - menuCopiar.height))
            menuCopiar.abierto = true
            menuTimer.restart()
        }
    }
    Rectangle {
        id: menuCopiar
        property bool abierto: false
        z: 11
        visible: abierto
        width: textoMenu.implicitWidth + Math.round(t.letra * 1.6)
        height: Math.round(t.letra * 2.1)
        radius: Math.round(t.letra * 0.5)
        color: zonaMenu.containsMouse ? tema.vidrio(0.98) : tema.vidrio(0.94)
        border.color: tema.tinta(0.2); border.width: 1
        Accessible.role: Accessible.MenuItem
        Accessible.name: textoMenu.text
        Text {
            id: textoMenu
            anchors.centerIn: parent
            text: t.privado ? T.t("Copiar la orden") : textoYo.selectedText.length ? T.t("Copiar lo seleccionado") : T.t("Copiar")
            color: tema.fuerte
            font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra - 1 : 15 * t.e); font.weight: Font.Medium
        }
        Timer { id: menuTimer; interval: 4000; onTriggered: menuCopiar.abierto = false }
        MouseArea {
            id: zonaMenu
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: {
                if (t.privado) t.copiarOrdenes()
                else t.copiarTarjeta()
                menuCopiar.abierto = false
            }
        }
    }
    // al lado de «Copiar», en la misma fila (debajo lo taparía la tarjeta siguiente)
    Rectangle {
        id: menuTodo
        z: 11
        visible: menuCopiar.abierto && t.conTodo && !t.privado
        x: menuCopiar.x + menuCopiar.width - 1
        y: menuCopiar.y
        width: textoTodo.implicitWidth + Math.round(t.letra * 1.6)
        height: menuCopiar.height
        radius: menuCopiar.radius
        color: zonaTodo.containsMouse ? tema.vidrio(0.98) : tema.vidrio(0.94)
        border.color: tema.tinta(0.2); border.width: 1
        Accessible.role: Accessible.MenuItem
        Accessible.name: textoTodo.text
        Text {
            id: textoTodo
            anchors.centerIn: parent
            text: T.t("Copiar todo")
            color: tema.fuerte
            font: textoMenu.font
        }
        MouseArea {
            id: zonaTodo
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: {
                t.copiarTodo()
                menuCopiar.abierto = false
            }
        }
    }

    Component {
        id: campoClave
        Row {
            id: filaClave
            property alias campo: entrada
            spacing: 8 * t.e
            function enviar() {
                if (!entrada.text.length) return
                t.clave(entrada.text)
                entrada.text = ""          // el Loader destruye el campo justo después (respondida)
            }
            Rectangle {
                width: filaClave.parent.width - ojo.width - conectar.width - 2 * filaClave.spacing
                height: 44 * t.e; radius: height / 2
                color: t.cCampo; border.color: entrada.activeFocus ? t.cAcento : tema.tinta(0.2); border.width: 1
                TextInput {
                    id: entrada
                    x: 18 * t.e; width: parent.width - 36 * t.e
                    anchors.verticalCenter: parent.verticalCenter
                    echoMode: ojo.ver ? TextInput.Normal : TextInput.Password
                    passwordCharacter: "•"
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | Qt.ImhHiddenText
                    persistentSelection: false
                    selectByMouse: false
                    color: t.cTexto
                    font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra + 1 : 18 * t.e)
                    clip: true
                    Keys.onReturnPressed: filaClave.enviar()
                    Keys.onEnterPressed: filaClave.enviar()
                    Text {
                        anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                        visible: entrada.text.length === 0
                        text: T.t("Contraseña")
                        color: tema.tenue; font: entrada.font
                    }
                }
            }
            Rectangle {   // ojo: enseñar u ocultar lo escrito (dibujado, sin iconos de terceros)
                id: ojo
                property bool ver: false
                width: 44 * t.e; height: width; radius: width / 2
                color: zonaOjo.containsMouse ? tema.tinta(0.1) : "transparent"; border.color: tema.tinta(0.2); border.width: 1
                Rectangle { anchors.centerIn: parent; width: 20 * t.e; height: 12 * t.e; radius: height / 2; color: "transparent"; border.color: t.cTexto; border.width: 1.6 }
                Rectangle { anchors.centerIn: parent; width: 5 * t.e; height: width; radius: width / 2; color: t.cTexto }
                Rectangle { visible: !ojo.ver; anchors.centerIn: parent; width: 24 * t.e; height: 1.8; rotation: -35; color: t.cTexto }
                MouseArea { id: zonaOjo; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: { ojo.ver = !ojo.ver; entrada.forceActiveFocus() } }
            }
            Rectangle {
                id: conectar
                width: etiquetaConectar.implicitWidth + 36 * t.e; height: 44 * t.e; radius: height / 2
                color: zonaConectar.pressed ? tema.llenoPulsado : tema.fuerte
                opacity: entrada.text.length ? 1 : 0.4
                Text { id: etiquetaConectar; anchors.centerIn: parent; text: T.t("Conectar"); color: tema.sobreLleno
                       font.family: t.fuente; font.pixelSize: t.px(t.plano ? t.letra : 16 * t.e); font.weight: Font.Medium }
                MouseArea { id: zonaConectar; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: filaClave.enviar() }
            }
        }
    }
}
