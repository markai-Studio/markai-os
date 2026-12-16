// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · la bienvenida y la guía (JC 26/11: «como Windows, pero más bonita»).
//   · la bienvenida: la primera vez que la persona entra, a pantalla completa, 5 pasos que se pasan con un clic y se
//     pueden saltar: 1 «Hola, soy Markai» (cómo llamarme) · 2 «Qué puedo hacer» (temas con frases que se tocan) ·
//     3 sin internet, con internet y con tu Claude · 4 tu seguridad · 5 conecta tu celular y tus equipos.
//   · la guía: solo los temas del paso 2 («guía», «¿qué puedes hacer?», «ayúdame», «Guía» en el inicio).
// La abre el núcleo ({"tipo": "guia", "abre": "bienvenida" | "guia", …}: v3/nucleo/bienvenida.py, textos en es.json);
// al abrirse y al cerrarse se lo dice ({"tipo": "bienvenida", "accion": "abierta" | "cerrada", "modo"}): así se apunta
// una sola vez y la lista de «configura» del primer arranque espera a que se cierre.
// Tocar una frase la manda como un pedido normal (cara.enviarTexto): pasa por los frenos como cualquier otro, y lo que
// contesta (también un «¿lo hago?» con sus botones, o el QR del celular) se ve aquí mismo, debajo.
//
// Movimiento (skill animacion-continua): un protagonista, la esfera de Markai. Nace de la esfera del dock (sube a su
// sitio y el vidrio crece alrededor), es grande en el saludo y se encoge a la cabecera en los pasos siguientes; el
// título se borra y se reescribe con su cursor; un hilo de 1 px va uniendo los pasos; al cerrar, la esfera vuelve al
// dock. Nada aparece de la nada ni hay cortes: solo opacidad, posición y escala de capas, con salida rápida y frenada
// suave (OutQuart), sin rebotes.
// Gasto (Asus, Intel HD 4000): sin sombreadores a pantalla completa ni desenfoques en QML (el desenfoque es el de KWin,
// solo detrás del vidrio). El único sombreador es el de la esfera (≤ 96 px). La esfera respira mientras la persona
// está con ella; tras 45 s sin tocar nada se queda quieta (cero cuadros). En «ligero»: sin desenfoque, la esfera sin
// sombreador, sin escribir letra a letra y duraciones × 0,6. Oculta, no existe (Cara.qml la carga solo mientras se ve).
// Accesible: Tab entre frases y botones (con su borde de foco), Intro o Espacio los pulsan, Esc la cierra, ← y → pasan
// de paso. Textos ≥ 4,5:1 sobre el vidrio (los mismos colores que el panel).
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: b
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property var cara                 // Cara.qml
    property var conversacion         // el ListModel de tarjetas (la misma conversación de la barra y el panel)
    property bool capa: false         // BienvenidaCapa.qml: capa de Plasma por encima de todo
    signal cerrada()

    visible: false
    transientParent: null
    color: "transparent"
    flags: Qt.FramelessWindowHint
    title: T.t("Markai · bienvenida")
    objectName: "bienvenida"
    width: Screen.width > 0 ? Screen.width : 1366
    height: Screen.height > 0 ? Screen.height : 768

    // ── medidas (como el modo agente: pensadas a 1366 × 768; «tam», el tamaño de todo) ──
    readonly property real tam: cara && cara.tam > 0 ? cara.tam : 1
    readonly property real s: Math.max(0.9, Math.min(1.45, width / 1366)) * tam
    function px(n) { return Math.max(13, Math.round(n)) }   // ninguna letra por debajo de 13 px
    readonly property int letra: px(Math.max(15, Math.min(18, 15 + (height - 768) * 3 / 312)) * tam)
    readonly property real f: puente.ligero ? 0.6 : 1
    readonly property bool ligero: puente.ligero
    readonly property string fuente: "Schibsted Grotesk"
    readonly property real velo: ligero ? 0.86 : 0.34
    readonly property int margen: Math.round(24 * s)
    readonly property int pad: Math.round(28 * s)
    readonly property int hueco: Math.round(12 * s)
    readonly property int radio: Math.round(22 * s)
    readonly property int anchoPanel: Math.round(Math.min(width - 2 * margen, 1000 * s))
    readonly property int anchoUtil: anchoPanel - 2 * pad
    // colores (los del panel: ≥ 4,5:1 sobre el vidrio de lectura)
    readonly property color cTitulo: tema.texto
    readonly property color cTexto: tema.secundario
    readonly property color cCielo: tema.acentoTexto
    readonly property color cAcento: tema.acento
    readonly property color cLinea: tema.tinta(0.15)

    // ── estado ──
    property string modo: "bienvenida"          // «bienvenida» (5 pasos) o «guia» (los temas)
    property var datos: ({})
    property int paso: 0
    readonly property bool guia: modo === "guia"
    readonly property int pagina: guia ? 1 : paso      // la que se ve
    readonly property var pasos: datos.pasos || []
    readonly property bool grande: !guia && paso === 0  // la esfera grande, en el centro (el saludo)
    property int pedidosAqui: 0                 // frases tocadas desde que se abrió: entonces se ve lo que contesta
    property string nota: ""                    // «Lo abrí detrás de esta guía…» (cuando abre una ventana)
    property bool saliendo: false
    property string fondoPrueba: ""             // solo pruebas (las fotos sin pantalla): el escritorio de detrás
    property bool quieta: false                 // 45 s sin tocar nada: la esfera deja de respirar (cero cuadros)
    readonly property bool hayRespuesta: (pedidosAqui > 0 || (cara && cara.pendientes > 0)) && (guia || paso === 1 || paso === 4)

    property real ap: 0
    NumberAnimation { id: entra; target: b; property: "ap"; to: 1; duration: 900 * b.f; easing.type: Easing.OutQuart }
    NumberAnimation { id: sale; target: b; property: "ap"; to: 0; duration: 420 * b.f; easing.type: Easing.InCubic
                      onFinished: b.retirada() }

    function mostrar(m, d) {
        modo = m === "guia" ? "guia" : "bienvenida"
        datos = d || ({})
        paso = 0
        pedidosAqui = 0
        nota = ""
        saliendo = false
        ponerTitulo(tituloDe(pagina))
        sale.stop()   // pedida otra vez mientras se recogía: se queda
        if (!visible) {
            if (capa) visible = true
            else showFullScreen()
        }
        if (ap < 1) entra.restart()
        requestActivate()
        Qt.callLater(enfocar)
        Qt.callLater(cristal)
        actividad()
        puente.enviar({ tipo: "bienvenida", accion: "abierta", modo: modo })
        puente.log("guia " + JSON.stringify({ modo: modo, paso: paso }))
    }
    function salir() {
        if (saliendo) return
        saliendo = true
        entra.stop()
        sale.restart()
        if (typeof puente.cristal === "function") puente.cristal(b, [])
    }
    function retirada() {
        visible = false
        puente.enviar({ tipo: "bienvenida", accion: "cerrada", modo: modo })
        puente.log("guia cerrada")
        cerrada()
    }
    function irA(n) {
        if (guia || saliendo) return
        n = Math.max(0, Math.min(pasos.length > 0 ? pasos.length - 1 : 4, n))
        if (n === paso) return
        paso = n
        nota = ""
        ponerTitulo(tituloDe(pagina))
        actividad()
        Qt.callLater(enfocar)
        puente.log("guia " + JSON.stringify({ modo: modo, paso: paso }))
    }
    function siguiente() { if (guia || paso >= 4) salir(); else irA(paso + 1) }
    function atras() { irA(paso - 1) }
    function tituloDe(n) {
        const p = pasos[n]
        return p ? p.titulo : ""
    }
    function enfocar() { if (botonPrincipal.visible) botonPrincipal.forceActiveFocus() }
    // Una frase de ejemplo: un pedido normal, como si se escribiera en la barra (pasa por los frenos)
    function tocarFrase(texto) {
        if (!cara || !texto) return
        pedidosAqui++
        nota = ""
        actividad()
        cara.enviarTexto(texto, "", true)
        puente.log("guia frase " + texto)
    }
    // el agente abrió una ventana (YouTube, Archivos): en la guía, se cierra para que se vea; en la bienvenida, se avisa
    // Revisión 26/11: una ventana del sistema que pide contraseña (nucleo.VENTANA_DEL_SISTEMA: la cartera de KDE) quedaría
    // tapada por la capa y sin teclado (BienvenidaCapa.qml): la bienvenida se cierra también
    function abrioVentana(app) {
        if (guia || app === "ventana-del-sistema") salir()
        else nota = T.t("Lo abrí detrás de esta bienvenida: lo verás al terminar.")
    }
    function actividad() { quieta = false; reposo.restart() }
    // solo pruebas: dónde está cada cosa (la esfera tiene que estar en su sitio, dentro del vidrio)
    function medida() {
        const e = esfera.mapToItem(null, 0, 0), q = panel.mapToItem(null, 0, 0), h = sitio.mapToItem(null, 0, 0)
        return { esfera: [Math.round(e.x), Math.round(e.y), Math.round(esfera.width)], sitio: [Math.round(h.x), Math.round(h.y), Math.round(sitio.lado)],
                 panel: [Math.round(q.x), Math.round(q.y), Math.round(panel.width), Math.round(panel.height)], ap: ap, alto: height,
                 cabe: panel.height < height - 2 * margen }
    }
    // en qué nivel está (paso 3). Las listas llegan de C++ (QVariantList): sin findIndex, a mano
    function indiceNivel() {
        const lista = datos.niveles || []
        for (let i = 0; i < lista.length; i++) if (lista[i].id === datos.nivel) return i
        return 0
    }
    Timer { id: reposo; interval: 45000; onTriggered: b.quieta = true }

    // el desenfoque de KWin, solo detrás del vidrio (y cuando el vidrio ya no cambia de alto)
    function cristal() {
        if (ligero || typeof puente.cristal !== "function" || !visible || saliendo) return
        puente.cristal(b, [{ x: panel.x, y: panel.y, w: panel.width, h: panel.height, r: b.radio }])
    }
    Timer { id: cristalLuego; interval: 160; onTriggered: b.cristal() }
    onWidthChanged: cristalLuego.restart()
    onHeightChanged: cristalLuego.restart()

    // ── el título que se borra y se reescribe (con su cursor) ──
    property string tituloVisto: ""
    property string tituloNuevo: ""
    property bool escribiendo: false
    function ponerTitulo(t) {
        tituloNuevo = t
        if (ligero) { maquina.stop(); tituloVisto = t; escribiendo = false; return }   // sin letra a letra
        escribiendo = true
        maquina.restart()
    }
    Timer {
        id: maquina
        interval: 16
        repeat: true
        onTriggered: {
            const v = b.tituloVisto, n = b.tituloNuevo
            if (!n.startsWith(v)) { b.tituloVisto = v.slice(0, Math.max(0, v.length - 2)); return }   // borra
            if (v.length < n.length) { b.tituloVisto = n.slice(0, v.length + 1); interval = 24; return }   // escribe
            interval = 16
            stop()
            b.escribiendo = false
        }
    }

    Shortcut { sequence: "Esc"; onActivated: b.salir() }
    Shortcut { sequence: "Right"; enabled: !b.guia; onActivated: b.siguiente() }
    Shortcut { sequence: "Left"; enabled: !b.guia; onActivated: b.atras() }

    Item {
        id: escena
        anchors.fill: parent
        Keys.onPressed: b.actividad()

        // solo pruebas: un fondo de escritorio detrás, para las fotos sin pantalla (prueba.foto con «fondo»)
        Loader {
            anchors.fill: parent
            active: puente.prueba && b.fondoPrueba.length > 0
            sourceComponent: Image { source: b.fondoPrueba; fillMode: Image.PreserveAspectCrop; asynchronous: false }
        }
        // el velo: plano (KWin desenfoca solo detrás del vidrio). En «ligero», casi opaco.
        Rectangle { anchors.fill: parent; color: tema.velo(b.velo); opacity: b.ap }
        // un clic en lo vacío no cierra (es una bienvenida: se sale con «Saltar», «Empezar», ✕ o Esc)
        MouseArea { anchors.fill: parent; onPressed: b.actividad() }

        // ── el vidrio ──
        Item {
            id: panel
            width: b.anchoPanel
            height: Math.min(b.height - 2 * b.margen, cuerpo.y + cuerpo.height + b.hueco + pie.height + b.pad)
            Behavior on height { NumberAnimation { duration: 520 * b.f; easing.type: Easing.OutQuart } }
            onHeightChanged: cristalLuego.restart()
            x: Math.round((b.width - width) / 2)
            y: Math.round((b.height - height) / 2)
            opacity: Math.max(0, (b.ap - 0.25) / 0.75)
            scale: 0.96 + 0.04 * b.ap
            transformOrigin: Item.Bottom

            Vidrio { anchors.fill: parent; desenfoque: !b.ligero; lectura: true; debajo: b.velo; radio: b.radio; escala: b.s }
            MouseArea { anchors.fill: parent; onPressed: b.actividad() }

            // el hueco de la esfera (la esfera vive fuera del panel: viaja desde el dock)
            Item {
                id: sitio
                property real lado: Math.round((b.grande ? 96 : 40) * b.s)
                width: lado; height: lado
                x: b.grande ? (panel.width - lado) / 2 : b.pad
                y: b.pad
                Behavior on x { NumberAnimation { duration: 650 * b.f; easing.type: Easing.OutQuart } }
                Behavior on lado { NumberAnimation { duration: 650 * b.f; easing.type: Easing.OutQuart } }
            }

            // el título: grande y centrado bajo la esfera en el saludo; luego se encoge junto a ella
            Item {
                id: cabeza
                x: b.grande ? (panel.width - titulo.implicitWidth * titulo.scale) / 2 : sitio.x + Math.round(40 * b.s) + Math.round(14 * b.s)
                y: b.grande ? sitio.y + Math.round(96 * b.s) + Math.round(18 * b.s) : sitio.y + (Math.round(40 * b.s) - titulo.height) / 2
                Behavior on x { enabled: !b.escribiendo || !b.grande; NumberAnimation { duration: 650 * b.f; easing.type: Easing.OutQuart } }
                Behavior on y { NumberAnimation { duration: 650 * b.f; easing.type: Easing.OutQuart } }
                width: titulo.implicitWidth; height: titulo.height
                Text {
                    id: titulo
                    text: b.tituloVisto
                    textFormat: Text.PlainText
                    color: b.cTitulo
                    font.family: b.fuente; font.pixelSize: b.px(27 * b.s); font.weight: Font.DemiBold
                    transformOrigin: Item.Left
                    scale: b.grande ? 1.25 : 1
                    Behavior on scale { NumberAnimation { duration: 650 * b.f; easing.type: Easing.OutQuart } }
                    Accessible.role: Accessible.Heading
                    Accessible.name: b.tituloNuevo
                }
                Rectangle {   // el cursor que escribe (solo mientras escribe: sin parpadeo, sin cuadros de más)
                    visible: b.escribiendo
                    x: titulo.implicitWidth * titulo.scale + 3
                    width: 2; height: titulo.height * 0.8 * titulo.scale
                    y: (titulo.height - height) / 2
                    color: b.cAcento
                }
            }
            // ✕ arriba a la derecha (también se sale con Esc)
            Boton {
                id: botonCerrar
                anchors { right: parent.right; rightMargin: Math.round(16 * b.s); top: parent.top; topMargin: Math.round(16 * b.s) }
                texto: "✕"; nombre: T.t("Cerrar"); s: b.s; letra: b.letra; redondo: true
                onPulsado: b.salir()
            }

            Text {
                id: sub
                x: b.pad
                width: b.anchoUtil
                y: b.grande ? cabeza.y + titulo.height * 1.25 + Math.round(10 * b.s) : sitio.y + Math.round(40 * b.s) + Math.round(14 * b.s)
                Behavior on y { NumberAnimation { duration: 650 * b.f; easing.type: Easing.OutQuart } }
                horizontalAlignment: b.grande ? Text.AlignHCenter : Text.AlignLeft
                wrapMode: Text.Wrap
                text: (b.pasos[b.pagina] || {}).sub || ""
                textFormat: Text.PlainText
                color: b.cTexto
                font.family: b.fuente; font.pixelSize: b.px(b.letra)
            }

            // ── el cuerpo: la página del paso y, debajo, lo que contesta Markai ──
            Item {
                id: cuerpo
                x: b.pad
                y: sub.y + sub.height + Math.round(18 * b.s)
                width: b.anchoUtil
                height: paginas.height + (respuesta.visible ? respuesta.height + b.hueco : 0)
                        + (avisoNota.visible ? avisoNota.height + b.hueco : 0)

                Item {
                    id: paginas
                    width: parent.width
                    height: [p0, p1, p2, p3, p4][b.pagina].implicitHeight
                    Behavior on height { NumberAnimation { duration: 450 * b.f; easing.type: Easing.OutQuart } }

                    // 1 · cómo llamarme
                    Pagina {
                        id: p0; activa: b.pagina === 0 && b.visible; s: b.s; f: b.f
                        Column {
                            width: parent.width
                            spacing: Math.round(14 * b.s)
                            topPadding: Math.round(6 * b.s)
                            Repeater {
                                model: [{ ic: "esfera", t: (b.datos.llamar || {}).esfera },
                                        { ic: "tecla", t: (b.datos.llamar || {}).tecla },
                                        { ic: "palabra", t: b.datos.palabra ? (b.datos.llamar || {}).palabra_si : (b.datos.llamar || {}).palabra_no }]
                                Fila {
                                    required property var modelData
                                    required property int index
                                    icono: modelData.ic; texto: modelData.t || ""; orden: index; activa: p0.activa
                                    s: b.s; f: b.f; letra: b.letra
                                    x: Math.round((b.anchoUtil - width) / 2)
                                    width: Math.min(b.anchoUtil, Math.round(560 * b.s))
                                }
                            }
                            Text {
                                width: Math.min(b.anchoUtil, Math.round(560 * b.s))
                                x: Math.round((b.anchoUtil - width) / 2)
                                topPadding: Math.round(4 * b.s)
                                wrapMode: Text.Wrap
                                text: (b.datos.llamar || {}).guia || ""
                                color: b.cTexto
                                font.family: b.fuente; font.pixelSize: b.px(b.letra - 2)
                            }
                        }
                    }

                    // 2 · qué puedo hacer (y la guía): temas con frases que se tocan
                    Pagina {
                        id: p1; activa: b.pagina === 1 && b.visible; s: b.s; f: b.f
                        Grid {
                            id: rejilla
                            width: parent.width
                            columns: b.anchoUtil >= 640 * b.s ? 4 : 2
                            spacing: Math.round(10 * b.s)
                            readonly property real anchoCelda: (width - spacing * (columns - 1)) / columns
                            Repeater {
                                model: b.datos.temas || []
                                TemaPaso {
                                    required property var modelData
                                    required property int index
                                    width: rejilla.anchoCelda
                                    titulo: modelData.titulo || ""
                                    frases: modelData.frases || []
                                    orden: index; activa: p1.activa
                                    s: b.s; f: b.f; letra: b.letra
                                    onTocada: (frase) => b.tocarFrase(frase)
                                }
                            }
                        }
                    }

                    // 3 · sin internet, con internet y con tu Claude
                    Pagina {
                        id: p2; activa: b.pagina === 2 && b.visible; s: b.s; f: b.f
                        Column {
                            width: parent.width
                            spacing: Math.round(14 * b.s)
                            Item {
                                width: parent.width
                                height: filaNiveles.y + filaNiveles.height
                                // el hilo de 1 px que une los tres niveles por arriba, con un punto encima de cada uno;
                                // el tramo hasta el nivel de ahora se enciende en cielo
                                readonly property real yHilo: Math.round(6 * b.s)
                                Rectangle { x: filaNiveles.anchoN / 2; width: parent.width - filaNiveles.anchoN; y: parent.yHilo; height: 1; color: b.cLinea }
                                Rectangle {
                                    x: filaNiveles.anchoN / 2; y: parent.yHilo; height: 1; color: b.cAcento
                                    width: p2.activa ? (filaNiveles.anchoN + filaNiveles.spacing) * filaNiveles.actual : 0
                                    Behavior on width { NumberAnimation { duration: 900 * b.f; easing.type: Easing.OutQuart } }
                                }
                                Repeater {
                                    model: 3
                                    Rectangle {
                                        required property int index
                                        readonly property bool encendido: p2.activa && index <= filaNiveles.actual
                                        width: Math.round((index === filaNiveles.actual ? 10 : 7) * b.s); height: width; radius: width / 2
                                        x: index * (filaNiveles.anchoN + filaNiveles.spacing) + filaNiveles.anchoN / 2 - width / 2
                                        y: Math.round(6 * b.s) - height / 2 + 0.5
                                        color: encendido ? b.cAcento : tema.apagado
                                        Behavior on color { ColorAnimation { duration: 300 * b.f } }
                                    }
                                }
                                Row {
                                    id: filaNiveles
                                    y: Math.round(20 * b.s)
                                    spacing: Math.round(12 * b.s)
                                    readonly property real anchoN: (parent.width - 2 * spacing) / 3
                                    readonly property int actual: b.indiceNivel()
                                    Repeater {
                                        model: b.datos.niveles || []
                                        Nivel {
                                            required property var modelData
                                            required property int index
                                            width: filaNiveles.anchoN
                                            dato: modelData; orden: index; activa: p2.activa
                                            aqui: modelData.id === b.datos.nivel
                                            aquiTexto: b.datos.nivel_aqui || ""
                                            s: b.s; f: b.f; letra: b.letra
                                        }
                                    }
                                }
                            }
                            Text {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: b.datos.nivel_pista || ""
                                color: b.cTexto
                                font.family: b.fuente; font.pixelSize: b.px(b.letra - 1)
                            }
                        }
                    }

                    // 4 · tu seguridad
                    Pagina {
                        id: p3; activa: b.pagina === 3 && b.visible; s: b.s; f: b.f
                        Column {
                            width: parent.width
                            spacing: Math.round(12 * b.s)
                            Repeater {
                                model: b.datos.seguridad || []
                                Fila {
                                    required property var modelData
                                    required property int index
                                    width: parent.width
                                    icono: modelData.id; encabezado: modelData.titulo || ""; texto: modelData.texto || ""
                                    orden: index; activa: p3.activa; caja: true
                                    s: b.s; f: b.f; letra: b.letra
                                }
                            }
                            Text {
                                width: parent.width
                                wrapMode: Text.Wrap
                                topPadding: Math.round(2 * b.s)
                                text: b.datos.seguridad_pie || ""
                                color: b.cTexto
                                font.family: b.fuente; font.pixelSize: b.px(b.letra - 1)
                            }
                        }
                    }

                    // 5 · conecta tu celular y tus equipos (el QR sale abajo, en lo que contesta)
                    Pagina {
                        id: p4; activa: b.pagina === 4 && b.visible; s: b.s; f: b.f
                        Row {
                            id: filaConectar
                            width: parent.width
                            spacing: Math.round(12 * b.s)
                            Repeater {
                                model: b.datos.conectar || []
                                Rectangle {
                                    id: tarjetaC
                                    required property var modelData
                                    required property int index
                                    width: (filaConectar.width - filaConectar.spacing) / 2
                                    height: colC.height + 2 * Math.round(16 * b.s)
                                    radius: Math.round(14 * b.s)
                                    color: tema.tinta(0.05); border.color: tema.tinta(0.12); border.width: 1
                                    opacity: p4.activa ? 1 : 0
                                    Behavior on opacity { SequentialAnimation {
                                        PauseAnimation { duration: (p4.activa ? 120 + 90 * tarjetaC.index : 0) * b.f }
                                        NumberAnimation { duration: 380 * b.f; easing.type: Easing.OutQuart } } }
                                    Column {
                                        id: colC
                                        x: Math.round(16 * b.s); y: Math.round(16 * b.s)
                                        width: parent.width - 2 * x
                                        spacing: Math.round(8 * b.s)
                                        Text { width: parent.width; text: tarjetaC.modelData.titulo || ""; color: b.cTitulo; wrapMode: Text.Wrap
                                               font.family: b.fuente; font.pixelSize: b.px(b.letra + 1); font.weight: Font.DemiBold }
                                        // dos líneas siempre: las dos tarjetas miden lo mismo y sus botones quedan a la par
                                        Text { width: parent.width; text: tarjetaC.modelData.texto || ""; color: b.cTexto; wrapMode: Text.Wrap
                                               height: Math.ceil(fontInfo.pixelSize * 1.45) * 2; maximumLineCount: 2; elide: Text.ElideRight
                                               font.family: b.fuente; font.pixelSize: b.px(b.letra - 1) }
                                        Item { width: 1; height: Math.round(4 * b.s) }
                                        Boton {
                                            texto: tarjetaC.modelData.boton || ""; s: b.s; letra: b.letra; acento: true
                                            onPulsado: b.tocarFrase(tarjetaC.modelData.frase)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // lo que contesta Markai a la frase tocada (la misma conversación de la barra: con sus «sí / no» y el QR)
                Rectangle {
                    id: respuesta
                    visible: b.hayRespuesta
                    y: paginas.height + b.hueco
                    width: parent.width
                    // lo que quepa en la pantalla debajo de la página (si contesta largo, se desliza dentro)
                    readonly property real cabe: b.height - 2 * b.margen - (cuerpo.y + paginas.height + 2 * b.hueco + pie.height + b.pad)
                                                 - (avisoNota.visible ? avisoNota.height + b.hueco : 0) - 2 * Math.round(12 * b.s)
                    height: Math.min(conv.alturaNatural, Math.max(Math.round(90 * b.s), cabe)) + 2 * Math.round(12 * b.s)
                    radius: Math.round(14 * b.s)
                    color: tema.tinta(0.05); border.color: tema.acentoA(0.12); border.width: 1
                    Conversacion {
                        id: conv
                        x: Math.round(14 * b.s); y: Math.round(12 * b.s)
                        width: parent.width - 2 * x
                        height: parent.height - 2 * y
                        cara: b.cara
                        modelo: b.visible ? b.conversacion : null
                        modo: "panel"
                        letra: b.px(b.letra - 1)
                        e: Math.min(1, 0.9 * b.s); f: b.f
                        desde: b.cara ? b.cara.desde : 0
                        alFondo: false
                    }
                }
                Text {
                    id: avisoNota
                    visible: b.nota.length > 0
                    y: paginas.height + b.hueco + (respuesta.visible ? respuesta.height + b.hueco : 0)
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: b.nota
                    color: b.cCielo
                    font.family: b.fuente; font.pixelSize: b.px(b.letra - 1)
                }
            }

            // ── el pie: saltar · el hilo de los pasos · atrás / siguiente ──
            Item {
                id: pie
                x: b.pad
                width: b.anchoUtil
                height: Math.round(44 * b.s)
                y: panel.height - b.pad - height
                Boton {
                    id: botonSaltar
                    anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                    texto: b.guia ? T.t("Ver la bienvenida") : T.t("Saltar"); s: b.s; letra: b.letra; plano: true
                    nombre: b.guia ? T.t("Ver la bienvenida") : T.t("Saltar la bienvenida")
                    onPulsado: b.guia ? b.mostrar("bienvenida", b.datos) : b.salir()
                }
                // el hilo: cinco puntos unidos por una línea de 1 px que se va llenando
                Item {
                    id: hilo
                    visible: !b.guia
                    anchors.centerIn: parent
                    width: Math.round(150 * b.s); height: Math.round(12 * b.s)
                    Accessible.role: Accessible.ProgressBar
                    Accessible.name: T.t("Paso ") + (b.paso + 1) + T.t(" de 5")
                    Rectangle { x: 5; width: parent.width - 10; y: parent.height / 2; height: 1; color: b.cLinea }
                    Rectangle {
                        x: 5; y: parent.height / 2; height: 1; color: b.cAcento
                        width: (parent.width - 10) * b.paso / 4
                        Behavior on width { NumberAnimation { duration: 600 * b.f; easing.type: Easing.OutQuart } }
                    }
                    Repeater {
                        model: 5
                        Rectangle {
                            required property int index
                            readonly property bool hecho: index <= b.paso
                            width: Math.round((index === b.paso ? 10 : 6) * b.s); height: width; radius: width / 2
                            Behavior on width { NumberAnimation { duration: 400 * b.f; easing.type: Easing.OutQuart } }
                            x: 5 + (hilo.width - 10) * index / 4 - width / 2
                            y: (hilo.height - height) / 2
                            color: hecho ? b.cAcento : tema.apagado
                            MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor
                                        onClicked: b.irA(index) }
                        }
                    }
                }
                Row {
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    spacing: Math.round(8 * b.s)
                    Boton {
                        visible: !b.guia && b.paso > 0
                        texto: T.t("Atrás"); s: b.s; letra: b.letra
                        onPulsado: b.atras()
                    }
                    Boton {
                        id: botonPrincipal
                        principal: true
                        texto: b.guia ? T.t("Cerrar") : b.paso >= 4 ? T.t("Empezar") : T.t("Siguiente  →")
                        nombre: b.guia ? T.t("Cerrar la guía") : b.paso >= 4 ? T.t("Empezar a usar Markai") : T.t("Siguiente paso")
                        s: b.s; letra: b.letra
                        onPulsado: b.siguiente()
                    }
                }
            }
        }

        // ── la esfera: nace de la del dock, sube a su sitio y vuelve al dock al cerrar ──
        MarkaiEsfera {
            id: esfera
            readonly property real dockLado: b.cara ? b.cara.dockBase : 48
            readonly property real dockX: (b.width - dockLado) / 2
            readonly property real dockY: b.height - (b.cara ? b.cara.dockCentro : 40) - dockLado / 2
            width: dockLado + (sitio.lado - dockLado) * b.ap
            height: width
            x: dockX + (panel.x + sitio.x - dockX) * b.ap
            y: dockY + (panel.y + sitio.y - dockY) * b.ap
            ligero: b.ligero
            satelites: false
            respira: !b.quieta && !b.ligero
            alcance: 1.6
            estado: b.cara ? b.cara.estadoEsfera : "riposo"
            nivelVoz: b.cara && b.cara.estado === "hablo" ? b.cara.nivelVoz : 0
            nivelOido: b.cara && b.cara.escuchando ? b.cara.nivelVoz : 0
        }
    }

    // ── piezas ──
    // (los componentes de aquí abajo no ven los id de arriba: reciben sus medidas y avisan con señales, como en el
    // inicio. Los colores son los mismos de arriba: ≥ 4,5:1 sobre el vidrio de lectura)

    // una página: se ve la del paso; al cambiar, la nueva entra desde arriba (sube un poco y aparece), la otra se apaga
    component Pagina: Item {
        id: pg
        property bool activa: false
        property real s: 1
        property real f: 1
        width: parent ? parent.width : 0
        implicitHeight: childrenRect.height
        visible: opacity > 0.01
        opacity: activa ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: (pg.activa ? 420 : 180) * pg.f; easing.type: Easing.OutQuart } }
        transform: Translate {
            y: pg.activa ? 0 : Math.round(10 * pg.s)
            Behavior on y { NumberAnimation { duration: 480 * pg.f; easing.type: Easing.OutQuart } }
        }
    }

    // una fila con su dibujo (cómo llamarme y la seguridad); nace tras las anteriores
    component Fila: Item {
        id: fi
        Tema { id: tema }
        property string icono: ""
        property string encabezado: ""
        property string texto: ""
        property int orden: 0
        property bool activa: false
        property bool caja: false
        property real s: 1
        property real f: 1
        property int letra: 15
        function px(n) { return Math.max(13, Math.round(n)) }
        height: Math.max(dibujo.height, colFila.height) + (caja ? 2 * Math.round(12 * s) : 0)
        opacity: activa ? 1 : 0
        Behavior on opacity { SequentialAnimation {
            PauseAnimation { duration: (fi.activa ? 100 + 80 * fi.orden : 0) * fi.f }
            NumberAnimation { duration: 380 * fi.f; easing.type: Easing.OutQuart } } }
        Rectangle { anchors.fill: parent; visible: fi.caja; radius: Math.round(14 * fi.s); color: tema.tinta(0.05); border.color: tema.tinta(0.12); border.width: 1 }
        Dibujo {
            id: dibujo
            cual: fi.icono; s: fi.s
            x: fi.caja ? Math.round(14 * fi.s) : 0
            anchors.verticalCenter: parent.verticalCenter
        }
        Column {
            id: colFila
            x: dibujo.x + dibujo.width + Math.round(16 * fi.s)
            width: fi.width - x - (fi.caja ? Math.round(14 * fi.s) : 0)
            anchors.verticalCenter: parent.verticalCenter
            spacing: Math.round(3 * fi.s)
            Text { visible: fi.encabezado.length > 0; width: parent.width; text: fi.encabezado; wrapMode: Text.Wrap; color: tema.texto
                   font.family: "Schibsted Grotesk"; font.pixelSize: fi.px(fi.letra + 1); font.weight: Font.DemiBold }
            Text { width: parent.width; text: fi.texto; wrapMode: Text.Wrap; textFormat: Text.PlainText
                   color: fi.encabezado.length > 0 ? tema.secundario : tema.texto
                   font.family: "Schibsted Grotesk"; font.pixelSize: fi.px(fi.encabezado.length > 0 ? fi.letra - 1 : fi.letra + 1) }
        }
    }

    // los dibujos de línea (sin iconos de terceros): esfera, tecla, palabra, pregunto, boton, nunca
    component Dibujo: Item {
        id: di
        Tema { id: tema }
        property string cual: ""
        property real s: 1
        readonly property real l: Math.round(36 * s)
        readonly property color tinta: tema.acentoTexto
        width: l; height: l
        Rectangle {   // contorno redondo de la palabra, el «te pregunto» y el «nunca»
            anchors.fill: parent; radius: width / 2
            visible: ["palabra", "pregunto", "nunca"].indexOf(di.cual) >= 0
            color: "transparent"; border.color: di.tinta; border.width: 1.5
        }
        Rectangle {   // la esfera: un círculo con la luz del cielo
            visible: di.cual === "esfera"
            anchors.centerIn: parent; width: di.l * 0.8; height: width; radius: width / 2
            gradient: Gradient {
                GradientStop { position: 0; color: "#C4DCF5" }
                GradientStop { position: 1; color: "#3E6FB8" }
            }
        }
        Item {   // la tecla de Windows: una tecla con cuatro ventanitas
            visible: di.cual === "tecla"
            anchors.fill: parent
            Rectangle { anchors.fill: parent; radius: Math.round(8 * di.s); color: "transparent"; border.color: di.tinta; border.width: 1.5 }
            Grid {
                anchors.centerIn: parent
                columns: 2; spacing: Math.round(2 * di.s)
                Repeater { model: 4; Rectangle { width: Math.round(6 * di.s); height: width; radius: 1; color: di.tinta } }
            }
        }
        Row {   // decir «Markai»: tres rayitas de voz
            visible: di.cual === "palabra"
            anchors.centerIn: parent
            spacing: Math.round(3 * di.s)
            Repeater {
                model: [0.4, 0.75, 0.5]
                Rectangle { required property real modelData; width: 2; radius: 1; height: di.l * modelData
                            anchors.verticalCenter: parent.verticalCenter; color: di.tinta }
            }
        }
        Text {   // te pregunto antes
            visible: di.cual === "pregunto"
            anchors.centerIn: parent
            text: "?"; color: di.tinta
            font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(di.l * 0.5)); font.weight: Font.DemiBold
        }
        Item {   // solo con el botón: un botón con su punto
            visible: di.cual === "boton"
            anchors.fill: parent
            Rectangle { anchors.centerIn: parent; width: parent.width; height: parent.height * 0.56; radius: height / 2
                        color: "transparent"; border.color: di.tinta; border.width: 1.5 }
            Rectangle { anchors.centerIn: parent; width: parent.width * 0.2; height: width; radius: width / 2; color: di.tinta }
        }
        Rectangle {   // nunca: la raya que cruza el círculo
            visible: di.cual === "nunca"
            anchors.centerIn: parent
            width: di.l * 0.72; height: 1.5; rotation: -45; color: di.tinta
        }
    }

    // un tema del paso 2: su nombre y 2–3 frases que se tocan (los temas nacen uno tras otro)
    component TemaPaso: Rectangle {
        id: te
        Tema { id: tema }
        property string titulo: ""
        property var frases: []
        property int orden: 0
        property bool activa: false
        property real s: 1
        property real f: 1
        property int letra: 15
        signal tocada(string frase)
        function px(n) { return Math.max(13, Math.round(n)) }
        height: colT.height + 2 * Math.round(12 * s)
        radius: Math.round(14 * s)
        color: tema.tinta(0.05); border.color: tema.tinta(0.12); border.width: 1
        opacity: activa ? 1 : 0
        Behavior on opacity { SequentialAnimation {
            PauseAnimation { duration: (te.activa ? 80 + 45 * te.orden : 0) * te.f }
            NumberAnimation { duration: 360 * te.f; easing.type: Easing.OutQuart } } }
        Column {
            id: colT
            x: Math.round(12 * te.s); y: Math.round(12 * te.s)
            width: parent.width - 2 * x
            spacing: Math.round(6 * te.s)
            Text { width: parent.width; text: te.titulo; elide: Text.ElideRight; color: tema.texto
                   font.family: "Schibsted Grotesk"; font.pixelSize: te.px(te.letra); font.weight: Font.DemiBold }
            Repeater {
                model: te.frases
                Frase { required property string modelData; texto: modelData; width: colT.width; s: te.s; letra: te.letra
                        onTocada: te.tocada(modelData) }
            }
        }
    }

    // una frase de ejemplo: al tocarla (o Intro / Espacio con el foco), Markai la hace
    component Frase: Rectangle {
        id: fr
        Tema { id: tema }
        property string texto: ""
        property real s: 1
        property int letra: 15
        signal tocada()
        height: et.height + 2 * Math.round(6 * s)
        radius: Math.round(9 * s)
        color: zona.containsMouse || activeFocus ? tema.acentoA(0.12) : tema.tinta(0.04)
        border.color: activeFocus ? tema.acento : "transparent"; border.width: activeFocus ? 2 : 0
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: T.t("Probar: ") + texto
        Accessible.onPressAction: tocada()
        Keys.onReturnPressed: tocada()
        Keys.onEnterPressed: tocada()
        Keys.onSpacePressed: tocada()
        scale: zona.pressed ? 0.97 : 1
        Behavior on scale { NumberAnimation { duration: 120 } }
        Text {
            id: et
            x: Math.round(9 * fr.s); y: Math.round(6 * fr.s)
            width: parent.width - 2 * x
            wrapMode: Text.Wrap
            text: T.t("«") + fr.texto + T.t("»")
            textFormat: Text.PlainText
            color: tema.acentoTexto
            font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(fr.letra - 1))
        }
        MouseArea { id: zona; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: fr.tocada() }
    }

    // un nivel del paso 3 (el de ahora, marcado: «Estás aquí»); nacen de izquierda a derecha por el hilo
    component Nivel: Rectangle {
        id: ni
        Tema { id: tema }
        property var dato: ({})
        property string aquiTexto: ""
        property int orden: 0
        property bool activa: false
        property bool aqui: false
        property real s: 1
        property real f: 1
        property int letra: 15
        function px(n) { return Math.max(13, Math.round(n)) }
        height: colN.height + 2 * Math.round(16 * s)
        radius: Math.round(14 * s)
        color: aqui ? tema.acentoA(0.08) : tema.tinta(0.05)
        border.color: aqui ? tema.acento : tema.tinta(0.12); border.width: aqui ? 1.5 : 1
        opacity: activa ? 1 : 0
        Behavior on opacity { SequentialAnimation {
            PauseAnimation { duration: (ni.activa ? 150 + 220 * ni.orden : 0) * ni.f }
            NumberAnimation { duration: 420 * ni.f; easing.type: Easing.OutQuart } } }
        Column {
            id: colN
            x: Math.round(16 * ni.s); y: Math.round(16 * ni.s)
            width: parent.width - 2 * x
            spacing: Math.round(6 * ni.s)
            Item {
                width: parent.width; height: Math.max(tN.height, pastilla.height)
                Text { id: tN; text: ni.dato.titulo || ""; color: tema.secundario; anchors.verticalCenter: parent.verticalCenter
                       width: parent.width - (pastilla.visible ? pastilla.width + 6 : 0); elide: Text.ElideRight
                       font.family: "Schibsted Grotesk"; font.pixelSize: ni.px(ni.letra - 1) }
                Rectangle {
                    id: pastilla
                    visible: ni.aqui
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    width: tA.implicitWidth + Math.round(14 * ni.s); height: tA.implicitHeight + Math.round(4 * ni.s); radius: height / 2
                    color: tema.acentoA(0.15)
                    Text { id: tA; anchors.centerIn: parent; text: ni.aquiTexto; color: tema.acentoTexto
                           font.family: "Schibsted Grotesk"; font.pixelSize: ni.px(ni.letra - 3); font.weight: Font.Medium }
                }
            }
            Text { width: parent.width; text: ni.dato.lema || ""; wrapMode: Text.Wrap; color: tema.texto
                   font.family: "Schibsted Grotesk"; font.pixelSize: ni.px(ni.letra + 5); font.weight: Font.DemiBold }
            Text { width: parent.width; text: ni.dato.texto || ""; wrapMode: Text.Wrap; color: tema.secundario
                   font.family: "Schibsted Grotesk"; font.pixelSize: ni.px(ni.letra - 1) }
        }
    }

    // un botón: principal (blanco), con acento (cielo), plano (solo texto) o normal (contorno); con el teclado
    component Boton: Rectangle {
        id: bo
        Tema { id: tema }
        property string texto: ""
        property string nombre: texto
        property bool principal: false
        property bool acento: false
        property bool plano: false
        property bool redondo: false
        property real s: 1
        property int letra: 15
        signal pulsado()
        width: redondo ? height : tb.implicitWidth + Math.round(30 * s)
        height: Math.round(38 * s)
        radius: height / 2
        color: principal ? (zb.pressed ? tema.llenoPulsado : tema.fuerte)
             : zb.containsMouse || activeFocus ? (acento ? tema.acentoA(0.15) : tema.tinta(0.12)) : "transparent"
        border.color: activeFocus ? tema.acento : principal ? tema.fuerte : plano ? "transparent" : acento ? tema.acentoA(0.5) : tema.tinta(0.2)
        border.width: activeFocus ? 2 : 1
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: nombre
        Accessible.onPressAction: pulsado()
        Keys.onReturnPressed: pulsado()
        Keys.onEnterPressed: pulsado()
        Keys.onSpacePressed: pulsado()
        scale: zb.pressed ? 0.96 : 1
        Behavior on scale { NumberAnimation { duration: 120 } }
        Text {
            id: tb
            anchors.centerIn: parent
            text: bo.texto
            color: bo.principal ? tema.sobreLleno : bo.acento ? tema.acentoTexto : bo.plano ? tema.secundario : tema.secundario
            font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(bo.letra - 1))
            font.weight: bo.principal ? Font.DemiBold : Font.Medium
        }
        MouseArea { id: zb; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bo.pulsado() }
    }
}
