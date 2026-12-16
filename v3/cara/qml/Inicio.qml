// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el inicio (maqueta 14/11, pantalla 4, aprobada por JC): el botón de aplicaciones del dock abre un
// menú compacto encima del dock, no una cuadrícula a pantalla completa (para quien no sabe, el inicio es más fácil).
//   · arriba, un buscador que también le pregunta a Markai (Intro sin aplicación que coincida = pedido al agente);
//   · «Más usadas» (JC 20/11: «solo uso la Consola y siempre tengo que ir a "todas"»): las 6 que más abre, contadas
//     por el núcleo (v3/nucleo/apps_uso.py: inicio, dock y agente; lo de hace semanas pesa menos). Sin historial, unas
//     de serie (Internet, Archivos, Consola…). «Todas →» despliega la cuadrícula completa dentro del mismo menú;
//   · «Fijas»: las del dock y las de siempre (Archivos, Internet, Textos, Hojas, Calculadora…) que no estén ya arriba;
//   · «Tu equipo»: Preferencias, Conectar cuentas (le pide «configura» a Markai) e Instalar programas;
//   · al pie, la persona y Bloquear / Reiniciar / Apagar, siempre a la vista.
// Un clic fuera o Esc lo cierra. Oculto = sin superficie. Abierto: nada se mueve salvo la entrada (opacidad y
// posición); el desenfoque de KWin solo detrás del menú (no de toda la pantalla).
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: w
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property var cara
    readonly property real f: cara ? cara.f : 1
    readonly property string fuente: "Schibsted Grotesk"
    width: Screen.width > 0 ? Screen.width : 1366
    height: Screen.height > 0 ? Screen.height : 768
    color: "transparent"
    visible: false
    flags: Qt.FramelessWindowHint
    title: T.t("Markai · inicio")
    objectName: "apps"

    // medidas (maqueta a 1366 × 768): ~46 % del ancho, sin pasar de 700 px
    // JC 22/11: «tam», el tamaño de todo (Cara.qml; 0,9 de serie en pantallas grandes de pocos puntos)
    readonly property real tam: cara && cara.tam > 0 ? cara.tam : 1
    function px(n) { return Math.max(13, Math.round(n)) }   // ninguna letra por debajo de 13 px (auditoría 22/11)
    readonly property real s: Math.max(0.9, Math.min(1.3, width / 1366)) * tam
    readonly property int letra: px(Math.max(14, Math.min(17, 14 + (height - 768) * 2 / 312)) * tam)   // 14 px a 768, 16 a 1080 (JC 20/11)
    readonly property int ancho: Math.round(Math.max(560, Math.min(width * 0.46, 700)) * tam)
    readonly property int pad: Math.round(18 * s)
    readonly property int anchoUtil: ancho - 2 * pad
    // lo que ocupa el dock abajo (las mismas cuentas que v3/dock/qml/Dock.qml): el menú sale justo encima
    readonly property real iconoDock: Math.round(Math.max(36, Math.min(60, 40 + (height - 768) * 8 / 312)) * tam)
    readonly property int altoDock: iconoDock + 2 * Math.round(iconoDock * 0.18) + Math.round(iconoDock * 0.12)

    property var todas: []
    property var fijas: []
    property var usadas: []                  // las que se ven en «Más usadas» (como mucho 6)
    property var idsUsadas: []               // lo que manda el núcleo (apps.uso): lanzadores, de más a menos usado
    // JC 03/12 («varios caminos»): los lanzadores de las apps que puso la persona (núcleo: apps.quitables). Solo esas
    // ofrecen «Desinstalar…» con el clic derecho; lo de serie, no
    property var quitables: []
    function quitable(app) { return !!app && quitables.indexOf(idDe(app)) >= 0 }
    // el núcleo hace lo mismo que con «desinstala X» dicho (frenos y brazo): se cierra el inicio y la pregunta sale en la barra
    function desinstalar(app) {
        if (!quitable(app) || !puente.conectado) return
        salir()
        puente.enviar({ tipo: "apps.quitar", app: idDe(app) })
    }
    property string rutaAjustes: ""
    property string rutaTienda: ""
    property string persona: ""
    property bool verTodas: false
    property string confirmar: ""            // «reiniciar», «apagar» o «salir» cuando no está el diálogo de Plasma
    // Lupa 30/11: tocar a la persona enseña «Cerrar sesión» y «Cambiar de usuario» (este, solo con más de una cuenta).
    // Un programa de la cara anterior no sabe suspender ni lo demás: entonces no se enseñan.
    property bool verCuenta: false
    readonly property bool masOpciones: typeof programas.cuentas === "function"
    readonly property int cuentas: masOpciones ? programas.cuentas() : 1
    property string filtro: ""
    readonly property bool buscando: filtro.length > 0
    readonly property var vistas: {
        const q = normal(filtro)
        if (!q) return todas
        const empiezan = [], contienen = []
        for (const a of todas) {
            const n = normal(a.nombre)
            if (n.startsWith(q) || n.split(" ").some(p => p.startsWith(q))) empiezan.push(a)
            else if (n.includes(q) || normal(a.claves).includes(q)) contienen.push(a)
        }
        return empiezan.concat(contienen)
    }
    // se filtra al parar de escribir: una tecla no rehace la cuadrícula
    Timer { id: filtrar; interval: 120; onTriggered: { w.filtro = buscador.text.trim(); rejilla.positionViewAtBeginning() } }
    function normal(t) { return (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").trim() }

    // Las fijas: las del dock y las de siempre, con nombres sencillos (los mismos del dock); una por nombre
    // JC 26/11: la guía de Markai, la primera de las fijas (siempre a mano; su lanzador: v3/sistema/markai-guia.desktop)
    readonly property var preferidas: [
        ["markai-guia", T.t("Guía")], ["org.kde.dolphin", T.t("Archivos")], ["firefox", "Internet"], ["firefox-esr", "Internet"], ["org.mozilla.firefox", "Internet"],
        ["thunderbird", T.t("Correo")], ["org.mozilla.Thunderbird", T.t("Correo")], ["libreoffice-writer", T.t("Textos")],
        ["libreoffice-calc", T.t("Hojas")], ["org.kde.okular", T.t("Documentos")], ["org.kde.kate", T.t("Notas")],
        ["org.kde.kcalc", T.t("Calculadora")], ["kcalc", T.t("Calculadora")], ["org.gnome.Calculator", T.t("Calculadora")],
        ["systemsettings", T.t("Preferencias")]]
    // Sin historial todavía: estas, en este orden (JC usa la Consola; para el resto, lo de todos los días)
    readonly property var deSerie: ["firefox", "org.mozilla.firefox", "firefox-esr", "org.kde.dolphin", "org.kde.konsole",
        "libreoffice-writer", "thunderbird", "org.mozilla.Thunderbird", "org.kde.kcalc", "kcalc", "org.kde.okular", "systemsettings"]
    // nombres sencillos para las más usadas (los mismos de las fijas, más la consola)
    readonly property var sencillos: ({ "org.kde.dolphin": T.t("Archivos"), "firefox": "Internet", "firefox-esr": "Internet",
        "org.mozilla.firefox": "Internet", "thunderbird": T.t("Correo"), "org.mozilla.Thunderbird": T.t("Correo"),
        "libreoffice-writer": T.t("Textos"), "libreoffice-calc": T.t("Hojas"), "org.kde.okular": T.t("Documentos"), "org.kde.kate": T.t("Notas"),
        "org.kde.kcalc": T.t("Calculadora"), "kcalc": T.t("Calculadora"), "org.gnome.Calculator": T.t("Calculadora"),
        "systemsettings": T.t("Preferencias"), "org.kde.konsole": T.t("Consola") })
    function idDe(app) { return String(app.ruta || "").split("/").pop().replace(/\.desktop$/, "") }
    function calcFijas() {
        const por = {}
        for (const app of todas) por[idDe(app)] = app
        const r = [], vistos = {}
        for (const par of preferidas) {
            const app = por[par[0]]
            if (!app || vistos[par[1]]) continue
            vistos[par[1]] = true
            r.push({ nombre: par[1], icono: app.icono, ruta: app.ruta })
        }
        fijas = r
        calcUsadas()
        rutaAjustes = por["systemsettings"] ? por["systemsettings"].ruta : ""
        rutaTienda = por["org.kde.discover"] ? por["org.kde.discover"].ruta : ""
    }

    // Las más usadas: primero lo que dice el núcleo (saltando lo desinstalado); si faltan, se completa con las de serie.
    // Las fijas que ya salen arriba no se repiten: entre las dos filas, el menú mide lo mismo que antes.
    function calcUsadas() {
        const por = {}
        for (const app of todas) por[idDe(app)] = app
        const r = [], vistos = {}, nombres = {}
        const poner = (id) => {
            const app = por[id]
            const nombre = app ? (sencillos[id] || app.nombre) : ""
            if (!app || vistos[id] || nombres[nombre] || r.length >= 6) return
            vistos[id] = true; nombres[nombre] = true
            r.push({ nombre: nombre, icono: app.icono, ruta: app.ruta })
        }
        for (const id of idsUsadas) poner(String(id))
        for (const id of deSerie) poner(id)
        usadas = r
        fijasVisibles = fijas.filter(a => !r.some(u => u.ruta === a.ruta || u.nombre === a.nombre)).slice(0, 6)
    }
    property var fijasVisibles: []
    Connections {
        target: puente
        function onMensaje(m) {
            if (m.tipo === "apps.quitables" && m.apps && m.apps.length >= 0) {
                const q = []
                for (let i = 0; i < Math.min(500, m.apps.length); i++) q.push(String(m.apps[i]))
                w.quitables = q
                return
            }
            if (m.tipo !== "apps.uso" || !m.apps || !(m.apps.length >= 0)) return
            const ids = []   // copia a mano: la lista llega de C++ (QVariantList), no siempre es un Array de JS
            for (let i = 0; i < Math.min(12, m.apps.length); i++) ids.push(String(m.apps[i]))
            w.idsUsadas = ids
            if (w.todas.length) w.calcUsadas()
        }
        function onConectadoChanged() { if (puente.conectado) puente.enviar({ tipo: "apps.uso.pide" }) }
    }
    Component.onCompleted: if (puente.conectado) { puente.enviar({ tipo: "apps.uso.pide" }); puente.enviar({ tipo: "apps.quitables.pide" }) }   // listas antes de abrir el menú por primera vez

    property real ap: 0
    NumberAnimation { id: entra; target: w; property: "ap"; to: 1; duration: 320 * w.f; easing.type: Easing.OutQuart }
    NumberAnimation { id: sale; target: w; property: "ap"; to: 0; duration: 220 * w.f; easing.type: Easing.InCubic
                      onFinished: { w.limpiar(); puente.appsRetirada() } }

    function abrir() {
        todas = programas.lista()   // se lee cada vez: lo recién instalado sale
        calcFijas()
        if (puente.conectado) puente.enviar({ tipo: "apps.uso.pide" })   // por si cambió desde fuera (el agente abrió algo): llega en ms
        if (puente.conectado) puente.enviar({ tipo: "apps.quitables.pide" })   // JC 03/12: las que se pueden desinstalar
        persona = programas.persona()
        limpiar()
        sale.stop()
        entra.restart()
        buscador.forceActiveFocus()
        Qt.callLater(cristal)
    }
    function limpiar() {
        filtrar.stop()
        buscador.text = ""
        filtro = ""
        verTodas = false
        confirmar = ""
        verCuenta = false
    }
    function salir() { if (!sale.running) { entra.stop(); sale.restart() } }
    // JC 30/11 («arrastrar desde Aplicaciones al dock o al escritorio no deja»): el inicio es una capa que tapa toda la
    // pantalla, así que el arrastre nunca llegaba al dock ni al escritorio de debajo: lo recibía el propio inicio.
    // Mientras dura, deja pasar el ratón (main.cpp, dejaPasar) y se aclara; si se soltó en otro sitio, se cierra.
    property bool arrastrando: false
    function arrastra(si, hecho) {
        arrastrando = si
        if (typeof puente.dejaPasar === "function") puente.dejaPasar(w, si)
        else flags = si ? (Qt.FramelessWindowHint | Qt.WindowTransparentForInput) : Qt.FramelessWindowHint
        if (!si && hecho) salir()
    }
    function lanzar(app) {
        if (!app) return
        if (idDe(app) === "markai-guia") {   // la guía la abre la propia cara (el núcleo manda sus textos), sin otro programa
            salir()
            if (puente.conectado) puente.enviar({ tipo: "guia.abre" })
            return
        }
        programas.abrir(app.ruta)
        if (puente.conectado) puente.enviar({ tipo: "apps.usada", app: app.ruta })   // un punto más en las más usadas
        salir()
    }
    // a Markai: se cierra el menú y la respuesta sale en la barra (o en el panel, si está abierto)
    function pedir(texto) {
        texto = (texto || "").trim()
        if (!texto.length || !cara) return
        puente.apps(false)
        cara.enviarTexto(texto, "", true)   // lo buscado nunca es una contraseña pendiente
        cara.mostrarPor("inicio")   // la persona: la barra es suya (teclado incluido)
    }
    function intro() {
        filtrar.stop()
        filtro = buscador.text.trim()
        if (!filtro.length) return          // Intro por reflejo con el buscador vacío no hace nada
        if (vistas.length) lanzar(vistas[0])
        else pedir(filtro)
    }
    function sistema(accion) {
        // bloquear, suspender (se vuelve a la pantalla de bloqueo) y cambiar de usuario no pierden nada: sin preguntar
        if (accion === "bloquear" || accion === "suspender" || accion === "cambiar") {
            salir(); programas.sistema(accion); return
        }
        // Reiniciar, apagar y cerrar sesión: el diálogo de Plasma (pregunta y deja guardar). Si no está, aquí.
        if (programas.hayDialogo()) { salir(); programas.sistema(accion) }
        else confirmar = accion
    }
    // el desenfoque, solo detrás del menú
    function cristal() {
        if (!visible) return
        // donde se queda al terminar de entrar (no donde va a mitad de la animación)
        puente.cristal(w, [{ x: hoja.x, y: hoja.yFinal, w: hoja.width, h: hoja.height, r: hoja.radius }])
    }

    Shortcut {
        sequence: "Esc"
        onActivated: {
            if (w.confirmar.length) w.confirmar = ""
            else if (buscador.text.length) { buscador.text = ""; filtrar.stop(); w.filtro = "" }
            else if (w.verTodas) w.verTodas = false
            else w.salir()
        }
    }

    Item {
        anchors.fill: parent
        opacity: w.ap * (w.arrastrando ? 0.35 : 1)
        // un clic fuera del menú = al escritorio
        MouseArea { anchors.fill: parent; onClicked: w.salir() }

        Rectangle {
            id: hoja
            width: w.ancho
            height: col.height + 2 * w.pad
            x: Math.round((w.width - width) / 2)
            readonly property real yFinal: w.height - w.altoDock - Math.round(12 * w.s) - height
            y: yFinal + Math.round((1 - w.ap) * 16 * w.s)
            radius: Math.round(18 * w.s)
            // el tinte del vidrio de Markai (Tema.qml: azul noche en oscuro, blanco frío en claro) al 88 % (97 % sin
            // desenfoque): más denso que el 66 % de Vidrio.qml porque aquí hay texto pequeño y gris (lupa 4, punto 12)
            color: tema.vidrio(puente.ligero ? 0.97 : 0.88)
            border.color: tema.filo; border.width: 1
            onHeightChanged: Qt.callLater(w.cristal)
            MouseArea { anchors.fill: parent }   // dentro del menú no es «fuera»

            Column {
                id: col
                x: w.pad; y: w.pad
                width: w.anchoUtil
                spacing: Math.round(14 * w.s)

                // ── buscador ──
                Rectangle {
                    width: parent.width; height: Math.round(42 * w.s); radius: height / 2
                    color: tema.tinta(0.06); border.color: buscador.activeFocus ? tema.acentoA(0.3) : tema.tinta(0.16); border.width: 1
                    MouseArea { anchors.fill: parent; onClicked: buscador.forceActiveFocus() }
                    Item {   // lupa dibujada
                        x: Math.round(16 * w.s); width: Math.round(18 * w.s); height: width; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { width: Math.round(12 * w.s); height: width; radius: width / 2; color: "transparent"; border.color: tema.tenue; border.width: 1.5 }
                        Rectangle { x: Math.round(10 * w.s); y: Math.round(10 * w.s); width: Math.round(6 * w.s); height: 1.6; rotation: 45; transformOrigin: Item.Left; color: tema.tenue }
                    }
                    TextInput {
                        id: buscador
                        x: Math.round(44 * w.s); width: parent.width - x - Math.round(16 * w.s)
                        anchors.verticalCenter: parent.verticalCenter
                        color: tema.fuerte; font.family: w.fuente; font.pixelSize: w.letra
                        clip: true; selectByMouse: true
                        cursorDelegate: Rectangle { width: 2; color: tema.fuerte; visible: buscador.activeFocus }
                        onTextChanged: filtrar.restart()
                        Keys.onReturnPressed: w.intro()
                        Keys.onEnterPressed: w.intro()
                        Keys.onDownPressed: if (rejilla.visible) rejilla.forceActiveFocus()
                        Text {
                            anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                            visible: buscador.text.length === 0
                            elide: Text.ElideRight
                            text: T.t("Busca una aplicación, un archivo o pregúntale a Markai")
                            color: tema.tenue; font: buscador.font
                        }
                    }
                }

                // ── al buscar: preguntárselo a Markai ──
                Rectangle {
                    visible: w.buscando
                    width: parent.width; height: Math.round(36 * w.s); radius: Math.round(10 * w.s)
                    color: zonaPreguntar.containsMouse || w.vistas.length === 0 ? tema.acentoA(0.08) : "transparent"
                    Text {
                        x: Math.round(12 * w.s); width: parent.width - 2 * x
                        anchors.verticalCenter: parent.verticalCenter
                        text: T.t("Pregúntale a Markai: «") + w.filtro + T.t("»") + (w.vistas.length === 0 ? "   ↵" : "")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        color: tema.acento; font.family: w.fuente; font.pixelSize: w.px(w.letra - 1)
                    }
                    MouseArea { id: zonaPreguntar; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: w.pedir(w.filtro) }
                }

                // ── fijas y tu equipo (sin buscar) ──
                Column {
                    visible: !w.buscando && !w.verTodas
                    width: parent.width
                    spacing: Math.round(12 * w.s)

                    Item {
                        width: parent.width; height: Math.round(22 * w.s)
                        Text { anchors.verticalCenter: parent.verticalCenter; text: T.t("Más usadas"); color: tema.texto
                               font.family: w.fuente; font.pixelSize: w.px(w.letra - 1); font.weight: Font.Medium }
                        Text {
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            text: T.t("Todas  →")
                            color: zonaTodas.containsMouse ? tema.fuerte : tema.tenue
                            font.family: w.fuente; font.pixelSize: w.px(w.letra - 2)
                            MouseArea { id: zonaTodas; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor; onClicked: { w.verTodas = true; rejilla.positionViewAtBeginning() } }
                        }
                    }
                    Grid {
                        columns: 6
                        width: parent.width
                        Repeater {
                            model: w.usadas
                            Celda { required property var modelData; app: modelData; width: w.anchoUtil / 6
                                    s: w.s; letra: w.letra; onElegida: w.lanzar(app)
                                    quitable: w.quitable(modelData); onDesinstalar: w.desinstalar(app)
                                    onArrastrando: (si, hecho) => w.arrastra(si, hecho) }
                        }
                    }
                    Text {
                        visible: w.usadas.length === 0
                        text: T.t("Todavía no encuentro tus aplicaciones.")
                        color: tema.tenue; font.family: w.fuente; font.pixelSize: w.px(w.letra - 1)
                    }

                    Text { visible: w.fijasVisibles.length > 0; text: T.t("Fijas"); color: tema.texto
                           font.family: w.fuente; font.pixelSize: w.px(w.letra - 1); font.weight: Font.Medium }
                    Grid {
                        visible: w.fijasVisibles.length > 0
                        columns: 6
                        width: parent.width
                        Repeater {
                            model: w.fijasVisibles
                            Celda { required property var modelData; app: modelData; width: w.anchoUtil / 6
                                    s: w.s; letra: w.letra; onElegida: w.lanzar(app)
                                    quitable: w.quitable(modelData); onDesinstalar: w.desinstalar(app)
                                    onArrastrando: (si, hecho) => w.arrastra(si, hecho) }
                        }
                    }

                    Text { text: T.t("Tu equipo"); color: tema.texto; font.family: w.fuente; font.pixelSize: w.px(w.letra - 1); font.weight: Font.Medium }
                    Row {
                        id: filaEquipo
                        width: parent.width
                        spacing: Math.round(8 * w.s)
                        readonly property var tejas: [
                            { t: "Preferencias", d: T.t("pantalla, sonido, wifi"), h: "ajustes", ok: w.rutaAjustes.length > 0 },
                            { t: T.t("Conectar cuentas"), d: T.t("correo, IA, voz"), h: "cuentas", ok: true },
                            { t: T.t("Instalar programas"), d: T.t("la tienda"), h: "tienda", ok: w.rutaTienda.length > 0 }].filter(x => x.ok)
                        Repeater {
                            model: filaEquipo.tejas
                            Rectangle {
                                required property var modelData
                                width: (filaEquipo.width - filaEquipo.spacing * (filaEquipo.tejas.length - 1)) / filaEquipo.tejas.length
                                height: Math.round(52 * w.s); radius: Math.round(10 * w.s)
                                color: zonaTeja.containsMouse ? tema.tinta(0.1) : tema.tinta(0.05)
                                Column {
                                    x: Math.round(12 * w.s); width: parent.width - 2 * x
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 1
                                    Text { width: parent.width; text: modelData.t; elide: Text.ElideRight; color: tema.secundario
                                           font.family: w.fuente; font.pixelSize: w.px(w.letra - 1) }
                                    Text { width: parent.width; text: modelData.d; elide: Text.ElideRight; color: tema.tenue
                                           font.family: w.fuente; font.pixelSize: w.px(w.letra - 3) }
                                }
                                MouseArea {
                                    id: zonaTeja; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: modelData.h === "ajustes" ? w.lanzar({ ruta: w.rutaAjustes })
                                             : modelData.h === "tienda" ? w.lanzar({ ruta: w.rutaTienda })
                                             : w.pedir("configura")
                                }
                            }
                        }
                    }
                }

                // ── todas (o lo buscado): la cuadrícula completa, dentro del menú ──
                Column {
                    visible: w.buscando || w.verTodas
                    width: parent.width
                    spacing: Math.round(10 * w.s)
                    Item {
                        width: parent.width; height: Math.round(22 * w.s)
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: T.t("←  Volver")
                            color: zonaVolver.containsMouse ? tema.fuerte : tema.tenue
                            font.family: w.fuente; font.pixelSize: w.px(w.letra - 2)
                            MouseArea { id: zonaVolver; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: { buscador.text = ""; filtrar.stop(); w.filtro = ""; w.verTodas = false } }
                        }
                        Text {
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            text: w.buscando ? (w.vistas.length === 1 ? T.t("1 aplicación") : w.vistas.length + T.t(" aplicaciones"))
                                             : T.t("Todas las aplicaciones")
                            color: tema.texto; font.family: w.fuente; font.pixelSize: w.px(w.letra - 1); font.weight: Font.Medium
                        }
                    }
                    GridView {
                        id: rejilla
                        width: parent.width
                        // hasta cuatro filas, sin pasar de lo que cabe sobre el dock
                        readonly property int filas: Math.max(1, Math.min(4, Math.ceil(w.vistas.length / 6)))
                        height: w.vistas.length ? Math.min(filas * cellHeight,
                                                           w.height - w.altoDock - 360 * w.s) : Math.round(60 * w.s)
                        cellWidth: Math.floor(w.anchoUtil / 6); cellHeight: Math.round(102 * w.s)
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        keyNavigationWraps: true
                        model: w.buscando || w.verTodas ? w.vistas : []
                        delegate: Celda {
                            required property var modelData
                            required property int index
                            app: modelData
                            width: rejilla.cellWidth
                            s: w.s; letra: w.letra
                            onElegida: w.lanzar(app)
                            quitable: w.quitable(modelData); onDesinstalar: w.desinstalar(app)
                            onArrastrando: (si, hecho) => w.arrastra(si, hecho)
                            marcada: (rejilla.activeFocus && rejilla.currentIndex === index) || (w.buscando && index === 0)
                        }
                        Keys.onReturnPressed: w.lanzar(w.vistas[currentIndex])
                        Keys.onEnterPressed: w.lanzar(w.vistas[currentIndex])
                        Text {
                            anchors.centerIn: parent
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                            visible: w.vistas.length === 0 && w.buscando
                            text: T.t("No la encuentro. Pulsa Intro y se lo pido a Markai.")
                            color: tema.tenue; font.family: w.fuente; font.pixelSize: w.px(w.letra - 1)
                        }
                    }
                }

                // ── sin el diálogo de Plasma: se pregunta aquí antes de reiniciar o apagar ──
                Rectangle {
                    visible: w.confirmar.length > 0
                    width: parent.width; height: Math.round(52 * w.s); radius: Math.round(10 * w.s)
                    color: tema.notaA(0.08); border.color: tema.notaA(0.25); border.width: 1
                    Text {
                        x: Math.round(14 * w.s)
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - x - filaSiNo.width - Math.round(24 * w.s)
                        wrapMode: Text.Wrap
                        text: (w.confirmar === "reiniciar" ? T.t("¿Reinicio el equipo ahora?")
                               : w.confirmar === "salir" ? T.t("¿Cierro la sesión ahora?") : T.t("¿Apago el equipo ahora?"))
                              + T.t(" Lo que no hayas guardado se pierde.")
                        color: tema.notaTexto; font.family: w.fuente; font.pixelSize: w.px(w.letra - 2)
                    }
                    Row {
                        id: filaSiNo
                        anchors { right: parent.right; rightMargin: Math.round(10 * w.s); verticalCenter: parent.verticalCenter }
                        spacing: Math.round(6 * w.s)
                        Boton { texto: w.confirmar === "reiniciar" ? T.t("Reiniciar") : w.confirmar === "salir" ? T.t("Cerrar sesión") : T.t("Apagar")
                                principal: true; s: w.s; letra: w.letra
                                onPulsado: { const acc = w.confirmar; w.confirmar = ""; w.salir(); programas.sistema(acc + "-ya") } }
                        Boton { texto: "No"; s: w.s; letra: w.letra; onPulsado: w.confirmar = "" }
                    }
                }

                // ── pie: la persona y bloquear / suspender / reiniciar / apagar (lupa 30/11: y, al tocar a la persona,
                // cerrar sesión y cambiar de usuario) ──
                Rectangle { width: parent.width; height: 1; color: tema.tinta(0.08) }
                Item {
                    width: parent.width; height: Math.round(32 * w.s)
                    Rectangle {
                        id: avatar
                        width: Math.round(28 * w.s); height: width; radius: width / 2
                        anchors.verticalCenter: parent.verticalCenter
                        color: "#3E6FB8"
                        Text { anchors.centerIn: parent; text: (w.persona || "?").charAt(0).toUpperCase(); color: "#FFFFFF"   // sobre su azul, en los dos
                               font.family: w.fuente; font.pixelSize: w.px(w.letra - 2); font.weight: Font.Medium }
                    }
                    Text {
                        anchors { left: avatar.right; leftMargin: Math.round(10 * w.s); right: acciones.left; rightMargin: 8
                                  verticalCenter: parent.verticalCenter }
                        text: w.persona + (w.masOpciones ? (w.verCuenta ? "  ▴" : "  ▾") : "")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        color: zonaPersona.containsMouse ? tema.fuerte : tema.secundario
                        font.family: w.fuente; font.pixelSize: w.px(w.letra - 1)
                    }
                    MouseArea {   // la persona: sus opciones de cuenta
                        id: zonaPersona
                        visible: w.masOpciones
                        anchors { left: parent.left; right: acciones.left; top: parent.top; bottom: parent.bottom }
                        hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: w.verCuenta = !w.verCuenta
                    }
                    Row {
                        id: acciones
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        spacing: Math.round(6 * w.s)
                        Boton { texto: T.t("Bloquear"); s: w.s; letra: w.letra; onPulsado: w.sistema("bloquear") }
                        Boton { visible: w.masOpciones; texto: T.t("Suspender"); s: w.s; letra: w.letra; onPulsado: w.sistema("suspender") }
                        Boton { texto: T.t("Reiniciar"); s: w.s; letra: w.letra; onPulsado: w.sistema("reiniciar") }
                        Boton { texto: T.t("Apagar"); s: w.s; letra: w.letra; onPulsado: w.sistema("apagar") }
                    }
                }
                Row {   // las de la cuenta (al tocar a la persona)
                    visible: w.verCuenta && w.masOpciones
                    x: Math.round(38 * w.s)
                    spacing: Math.round(6 * w.s)
                    Boton { texto: T.t("Cerrar sesión"); s: w.s; letra: w.letra; onPulsado: w.sistema("salir") }
                    Boton { visible: w.cuentas > 1; texto: T.t("Cambiar de usuario"); s: w.s; letra: w.letra; onPulsado: w.sistema("cambiar") }
                }
            }
        }
    }

    // una aplicación: su icono y su nombre (los componentes de aquí abajo reciben sus medidas: no ven los id de arriba)
    component Celda: Item {
        id: celda
        Tema { id: tema }
        property var app
        property bool marcada: false
        property real s: 1
        property int letra: 15
        property bool quitable: false   // JC 03/12: la puso la persona: el clic derecho también ofrece «Desinstalar…»
        signal elegida()
        signal desinstalar()
        signal arrastrando(bool si, bool hecho)   // JC 30/11: el inicio deja pasar el ratón mientras dura (w.arrastra)
        height: Math.round(98 * s)   // revisión 30/11: el nombre cabe en dos líneas
        Rectangle {
            anchors.fill: parent; anchors.margins: Math.round(3 * celda.s); radius: Math.round(12 * celda.s)
            color: zonaCelda.containsMouse || celda.marcada ? tema.tinta(0.08) : "transparent"
        }
        Image {
            id: icono
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(10 * celda.s)
            width: Math.round(40 * celda.s); height: width
            sourceSize: Qt.size(Math.round(width * 1.5), Math.round(width * 1.5))
            // lupa 4, punto 2: los iconos de línea salen con la paleta del esquema (la misma del vidrio del inicio); al
            // cambiar de claro a oscuro se piden otra vez (un programa anterior no entiende el «?»: sin él)
            source: "image://icono/" + ((celda.app && celda.app.icono) || "application-x-executable")
                    + (typeof programas.cuentas === "function" ? (tema.claro ? "?claro" : "?oscuro") : "")
            asynchronous: false   // los iconos del tema se dibujan en el hilo principal (son pocos)
            smooth: true
            scale: zonaCelda.pressed ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: 120 } }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: icono.y + icono.height + Math.round(7 * celda.s)
            width: parent.width - Math.round(8 * celda.s)
            horizontalAlignment: Text.AlignHCenter
            text: celda.app ? celda.app.nombre : ""
            textFormat: Text.PlainText
            // revisión 30/11: «LibreOffice Wri…» no se leía: el nombre en dos líneas; «…» solo si ni así cabe
            wrapMode: Text.Wrap; elide: Text.ElideRight; maximumLineCount: 2; lineHeight: 0.95
            color: tema.secundario; font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, celda.letra - 3)
        }
        MouseArea {
            id: zonaCelda; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: (m) => m.button === Qt.RightButton ? celda.alDock = 1 : celda.elegida()
            onContainsMouseChanged: if (!containsMouse) salDock.restart()
            // revisión 30/11: al arrastrar se ve el icono (una foto suya de 40 px, hecha al pulsar: barata)
            onPressed: (m) => { if (m.button === Qt.LeftButton && celda.app && celda.app.ruta)
                                    icono.grabToImage(r => { celda.foto = r; arrastre.Drag.imageSource = r.url }) }
            // JC 30/11: arrastrar el programa al dock. Un arrastre de verdad entre ventanas (Drag.Automatic, el de
            // Wayland): lleva el lanzador como text/uri-list («file:///usr/share/applications/x.desktop»), que es lo que
            // entiende el dock (v3/dock, DropArea). Mover un poco (12 px) no es un clic: el clic sigue abriendo.
            drag.target: arrastre
            drag.threshold: Math.round(12 * celda.s)
        }
        Item {   // lo que viaja: sin tamaño, solo lleva los datos; vuelve a su sitio al soltar
            id: arrastre
            width: 1; height: 1
            Drag.active: zonaCelda.drag.active && !!(celda.app && celda.app.ruta)
            Drag.dragType: Drag.Automatic
            // JC 01/12 («soltar en el escritorio deja un ?»): al escritorio de Plasma le hace falta una dirección de
            // archivo completa y bien escrita (file:///ruta/absoluta/x.desktop, con los espacios y las tildes en %XX) y
            // poder elegir «enlace»: con eso crea un acceso con su icono que se abre con doble clic. El dock sigue
            // aceptándolo como «copia».
            Drag.supportedActions: Qt.CopyAction | Qt.LinkAction
            Drag.proposedAction: Qt.LinkAction
            Drag.mimeData: { "text/uri-list": celda.app && String(celda.app.ruta).charAt(0) === "/"
                                              ? "file://" + celda.app.ruta.split("/").map(encodeURIComponent).join("/") + "\r\n" : "" }
            Drag.hotSpot.x: icono.width / 2; Drag.hotSpot.y: icono.height / 2
            Drag.onDragStarted: celda.arrastrando(true, false)
            Drag.onDragFinished: (accion) => { arrastre.x = 0; arrastre.y = 0; celda.arrastrando(false, accion !== Qt.IgnoreAction) }
        }
        // JC 27/11 («que sea fácil meter iconos en el dock»): clic derecho → «Poner en el dock» (el núcleo lo apunta en
        // ~/.config/markai/dock.json, v3/nucleo/dock.py, y el dock se recoloca solo)
        property int alDock: 0          // 0 nada · 1 enseña el botón · 2 hecho
        property var foto: null         // la foto del icono para el arrastre (su url vale mientras se guarde)
        Timer { id: hechoDock; interval: 1400; onTriggered: celda.alDock = 0 }
        Timer { id: salDock; interval: 250
                onTriggered: if (celda.alDock === 1 && !zonaCelda.containsMouse && !zonaDock.containsMouse && !zonaQuitar.containsMouse) celda.alDock = 0 }
        Rectangle {
            visible: celda.alDock > 0 && celda.app && celda.app.ruta
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(4 * celda.s)
            width: textoDock.implicitWidth + Math.round(18 * celda.s); height: Math.round(26 * celda.s); radius: height / 2
            color: zonaDock.containsMouse ? tema.fuerte : tema.tinta(0.9)
            Text { id: textoDock; anchors.centerIn: parent; color: tema.sobreLleno
                   text: celda.alDock === 2 ? T.t("En el dock ✓") : T.t("Poner en el dock")
                   font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, celda.letra - 4); font.weight: Font.Medium }
            MouseArea {
                id: zonaDock; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onContainsMouseChanged: if (!containsMouse) salDock.restart()
                onClicked: {
                    if (celda.alDock !== 1) return
                    if (puente.conectado) puente.enviar({ tipo: "dock.poner", app: celda.app.ruta })
                    celda.alDock = 2; hechoDock.restart()
                }
            }
        }
        // JC 03/12 («varios caminos»): debajo, «Desinstalar…» (solo las que puso la persona). El núcleo lo trata como
        // «desinstala X» dicho: pregunta en la barra antes de quitar nada
        Rectangle {
            id: pildoraQuitar
            visible: celda.alDock === 1 && celda.quitable
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(34 * celda.s)
            width: textoQuitar.implicitWidth + Math.round(18 * celda.s); height: Math.round(26 * celda.s); radius: height / 2
            color: zonaQuitar.containsMouse ? tema.fuerte : tema.tinta(0.9)
            Text { id: textoQuitar; anchors.centerIn: parent; color: tema.sobreLleno; text: T.t("Desinstalar…")
                   font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, celda.letra - 4); font.weight: Font.Medium }
            MouseArea {
                id: zonaQuitar; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onContainsMouseChanged: if (!containsMouse) salDock.restart()
                onClicked: { celda.alDock = 0; celda.desinstalar() }
            }
        }
    }

    // un botón pequeño de contorno (el principal, blanco)
    component Boton: Rectangle {
        id: boton
        Tema { id: tema }
        property string texto
        property bool principal: false
        property real s: 1
        property int letra: 15
        signal pulsado()
        width: textoBoton.implicitWidth + Math.round(22 * s); height: Math.round(28 * s); radius: height / 2
        color: principal ? (zonaBoton.pressed ? tema.llenoPulsado : tema.fuerte) : (zonaBoton.containsMouse ? tema.tinta(0.12) : "transparent")
        border.color: principal ? tema.fuerte : tema.tinta(0.16); border.width: 1
        Text { id: textoBoton; anchors.centerIn: parent; text: boton.texto; color: boton.principal ? tema.sobreLleno : tema.secundario
               font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, boton.letra - 3)
               font.weight: boton.principal ? Font.Medium : Font.Normal }
        MouseArea { id: zonaBoton; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: boton.pulsado() }
    }
}
