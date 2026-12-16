// SPDX-License-Identifier: GPL-3.0-or-later
// El dock de Markai OS (JC, 07/11: opción B y «me encantó» el video de los 6 momentos). Parte del agente:
//   1 · reposo: cristal transparente; la esfera tiñe de luz azul el centro del dock.
//   2 · al pasar por las apps crecen suave (×1,36, menos que un Mac) y cada una refleja su color en el cristal.
//   3 · al pasar por Markai las apps se apartan y se apagan un poco: el foco es el agente («Pídeme algo»).
//   4 · al abrir la barra, el dock «se convierte» en ella: las apps se van a los lados y el cristal se recoge;
//       la barra (v3/cara) aparece en su sitio y, al cerrarse, el dock vuelve.
//   5 · cuando el agente trabaja con una app, un hilo de luz va de la esfera a esa app y la app se enciende.
//   6 · al tocar una app: rebota hasta que sale su ventana y una onda de su color recorre el cristal.
//
// Poner y quitar (JC 27/11: «que sea fácil quitar y meter iconos»): arrastrar un programa al dock (desde Dolphin o el
// menú de Plasma, el inicio de Markai) lo deja fijo donde se suelta; sacar un icono del dock (arriba o a los extremos) y
// soltarlo lo quita con un «puf»; arrastrarlo a los lados lo cambia de sitio y las demás le hacen sitio (JC 30/11); el
// clic derecho trae «Quitar del dock» / «Dejar en el dock», «Nueva ventana» y «Cerrar». Y por voz: «pon la calculadora
// en el dock» (v3/nucleo/dock.py). La lista vive en ~/.config/markai/dock.json: la lee y la guarda el programa del dock
// (main.cpp, «fijas») y la vigila, así que lo que cambia el núcleo se ve al momento.
//
// Una sola esfera (JC 23/11: «la esfera se baja, desaparece y aparece de nuevo»; «salta, salta y después aparece la
// barra»): la esfera del agente está SIEMPRE en el centro de la pantalla, a la misma altura, y el dock se reparte a sus
// lados. Así la esfera del inicio de Plasma (lnf/…/splash/Splash.qml) aterriza justo donde está esta, y la barra
// (v3/cara) nace de ella y se recoge en ella con las mismas cuentas. Al arrancar, el dock empieza plegado en la esfera
// y se despliega de ella de una vez cuando ya sabe cuántas apps tiene (antes se recolocaba a cada una que llegaba).
//
// Gasto (optimizar-efectos): quieto no pide fotogramas. Solo se anima con el ratón encima, al abrir o cerrar la
// barra, mientras algo rebota, durante el hilo o la onda, o mientras la esfera piensa. «Ligero»: sin desenfoque,
// sin luces y crece menos.
import QtQuick
import QtQuick.Shapes
import QtQuick.Window
import org.kde.kirigami as Kirigami
import org.kde.taskmanager as TaskManager
import "Textos.js" as T

Window {
    id: v
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    width: Screen.width
    // lo que necesitan el crecer, el rótulo, el halo y el hilo (167 px a 768). JC 01/12 («línea invisible»): mientras se
    // arrastra un icono (y el «puf» que sigue) la ventana crece hasta casi toda la pantalla, siempre pegada abajo: si no,
    // el icono se cortaba por el borde de la ventana y desaparecía a ~2 cm del dock. El ratón solo recibe donde el dock
    // (zonas()); el arrastre sigue llegando fuera porque el botón está pulsado (Wayland sigue mandando el movimiento).
    height: grande ? Math.max(Math.round(200 * e), Math.round(altoPantalla * 0.9)) : Math.round(200 * e)
    property bool grande: false
    // JC 01/12: también al pulsar un icono movible (no al pasar el umbral): así la ventana ya es grande cuando empieza el
    // arrastre y no se corta durante el viaje de ida y vuelta de layer-shell.
    property bool pulsando: false
    readonly property bool pideGrande: arrastrado !== null || esfera.arrastra || puf.t < 1 || pulsando
    onPideGrandeChanged: { if (pideGrande) { finGrande.stop(); grande = true } else finGrande.restart() }
    Timer { id: finGrande; interval: 120; onTriggered: v.grande = v.pideGrande }
    onHeightChanged: Qt.callLater(zonas)
    color: "transparent"
    visible: false

    // ── medidas (JC 20/11: «todo se ve muy grande»; un dock tipo Mac) ──
    // Todo sale del alto LÓGICO de la pantalla (Plasma ya aplicó su escala: en 4K al 200 % es 1080). Iconos de 40 px
    // a 768 de alto y de 48 a 1080, en medio a proporción, sin pasar de 36–60. El resto, proporcional al icono.
    // Las mismas cuentas en v3/cara/qml/Inicio.qml (altoDock) y en v3/sistema/prueba_pantalla.py.
    readonly property real altoPantalla: Screen.height > 0 ? Screen.height : 768
    // JC 22/11: el tamaño de todo («hazlo todo más pequeño», v3/nucleo/tamano.py) llega aquí por la letra de Plasma,
    // que el núcleo pone a 10 pt × tamaño (Schibsted Grotesk; 9 pt en el Asus). Con otra letra (sin el tema de Markai),
    // tamaño 1. Mismas cuentas en v3/cara/qml/Inicio.qml (altoDock, con el tamaño que manda el núcleo).
    readonly property real tam: Kirigami.Theme.defaultFont.family === "Schibsted Grotesk" && Kirigami.Theme.defaultFont.pointSize > 0
                                ? Math.max(0.85, Math.min(1.15, Kirigami.Theme.defaultFont.pointSize / 10)) : 1
    readonly property real base: Math.round(Math.max(36, Math.min(60, 40 + (altoPantalla - 768) * 8 / 312)) * tam)
    readonly property real e: base / 48                    // escala de los detalles (1 a 1080 de alto)
    readonly property real hueco: Math.round(base * 0.2)
    readonly property real relleno: Math.round(base * 0.18)
    readonly property real altoCristal: base + 2 * relleno
    readonly property real margen: Math.round(base * 0.12)
    readonly property real radioCristal: Math.round(altoCristal * 0.38)
    // Zona exclusiva: las ventanas maximizadas acaban justo encima del cristal (nunca debajo del dock)
    readonly property int reserva: altoCristal + margen
    onReservaChanged: puente.reservar(reserva)   // otra resolución o escala: se vuelve a pedir
    readonly property real crece: puente.ligero ? 1.2 : 1.36
    readonly property real alcance: base * 3.1
    readonly property real yCristal: height - margen - altoCristal
    readonly property real yIconos: height - margen - relleno    // línea de apoyo de los iconos

    // ── estados que mueven todo ──
    property real mx: -1e4
    property real fuerza: 0                  // ratón encima del dock
    Behavior on fuerza { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    property real foco: esfera.encima ? 1 : 0   // 3 · el ratón sobre Markai
    Behavior on foco { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
    property real barra: puente.caraAbierta ? 1 : 0   // 4 · la barra abierta
    Behavior on barra { NumberAnimation { duration: puente.caraAbierta ? 520 : 420; easing.type: Easing.OutQuart } }

    // ── nacer (JC 23/11: sin saltos al arrancar) ──
    // La ventana sale ya con la esfera en su sitio (debajo de la del inicio de Plasma, que aterriza ahí) y el resto
    // plegado dentro. Las apps del gestor de tareas llegan poco a poco (lanzadores, ventanas que se abren al entrar) y
    // la letra de Plasma puede cambiar el tamaño: se espera a que nada cambie durante medio segundo (y a que el
    // inicio de Plasma se haya ido, si el programa del dock lo sabe) y entonces se despliega de una vez, 700 ms.
    property real nace: 0
    property bool nacido: false
    readonly property bool conSplash: typeof puente.splash === "boolean"   // el programa del dock nuevo lo sabe
    NumberAnimation { id: animNace; target: v; property: "nace"; to: 1; duration: puente.ligero ? 420 : 700
                      easing.type: Easing.OutQuart; onFinished: Qt.callLater(v.zonas) }
    Timer { id: asiento; interval: 500; running: true; onTriggered: v.nacer(false) }
    Timer { id: minimo; interval: 1500; running: !v.conSplash; onTriggered: v.nacer(false) }   // programa anterior
    Timer { id: tope; interval: 8000; running: true; onTriggered: v.nacer(true) }             // pase lo que pase
    function nacer(ya) {
        if (nacido) return
        if (!ya && (asiento.running || minimo.running || (conSplash && puente.splash))) return
        nacido = true
        animNace.start()
    }
    function asentar() { if (!nacido) asiento.restart() }
    Connections { target: tareas; function onCountChanged() { v.asentar() } }
    onBaseChanged: {
        v.asentar()
        if (nacido && baseAntes > 0 && base > 0) { zoom = zoom * baseAntes / base; animZoom.restart() }
        baseAntes = base
    }
    onWidthChanged: v.asentar()
    Connections {
        target: puente
        ignoreUnknownSignals: true
        function onSplashCambia() { v.nacer(false) }
    }

    // Un cambio de tamaño ya desplegado («hazlo todo más pequeño», o la letra de Plasma que llega tras arrancar) no
    // salta: el dock se dibuja ya a su tamaño nuevo, pero escalado al de antes, y se acerca a él en 450 ms.
    property real zoom: 1
    property real baseAntes: 0         // se apunta al crearse (no es una atadura: así se ve el de antes)
    NumberAnimation { id: animZoom; target: v; property: "zoom"; to: 1; duration: 450; easing.type: Easing.OutCubic }
    Binding { target: v.contentItem; property: "scale"; value: v.zoom }
    Binding { target: v.contentItem; property: "transformOrigin"; value: Item.Bottom }

    // ── la esfera es una sola (JC 23/11) ──
    // La barra (v3/cara) nace de esta esfera y se recoge en ella: en su sitio y a su tamaño, con su misma esfera.
    // Mientras la barra está abierta, esta no se ve (estaría debajo, idéntica); al cerrarse, vuelve justo cuando la de
    // la barra llega a este sitio (400 ms de recogerse; ×0,6 en ligero), un poco antes para que no haya hueco.
    property bool esferaPropia: true
    // Sin el inicio de Plasma encima (el dock se reinició a media sesión), la esfera aparece en 300 ms; con él (o con
    // el programa anterior, que no lo sabe), ya está: la del inicio aterriza encima.
    property real aparece: 1
    NumberAnimation { id: animAparece; target: v; property: "aparece"; from: 0; to: 1; duration: 300; easing.type: Easing.OutCubic }
    Timer { id: ocultaEsfera; interval: 120; onTriggered: v.esferaPropia = false }
    Timer { id: muestraEsfera; interval: (puente.ligero ? 240 : 400) - 40; onTriggered: v.esferaPropia = true }
    Connections {
        target: puente
        function onCaraCambia() {
            if (puente.caraAbierta) { muestraEsfera.stop(); ocultaEsfera.restart() }
            else { ocultaEsfera.stop(); if (!v.esferaPropia) muestraEsfera.restart() }
        }
    }

    // Colores de las apps (el de su icono) para el reflejo, el punto y la onda
    readonly property var colores: ({ "org.kde.dolphin": "#4FA3F7", "firefox": "#2FC7E0", "org.kde.okular": "#F27C6A",
                                      "org.kde.kate": "#F7C744", "systemsettings": "#A0A8B8", "org.kde.konsole": "#5BD38A",
                                      "markai-papelera": "#9AA4B2" })
    // Nombres sencillos (el rótulo): lo que hace, no la marca del programa
    readonly property var nombres: ({ "org.kde.dolphin": T.t("Archivos"), "firefox": "Internet", "org.kde.okular": T.t("Documentos"),
                                      "org.kde.kate": T.t("Notas"), "systemsettings": T.t("Preferencias"), "org.kde.konsole": "Terminal",
                                      "markai-papelera": T.t("Papelera") })
    function nombreDe(appId, otro) { return nombres[String(appId || "").replace(/\.desktop$/, "")] ?? otro }
    function colorDe(appId) {
        const id = String(appId || "").replace(/\.desktop$/, "")
        return colores[id] ?? "#7FB0E8"
    }

    // ── qué hay: aplicaciones · lanzadores (y sus ventanas) con la esfera tras el segundo · ventanas sueltas ──
    TaskManager.VirtualDesktopInfo { id: escritorios }
    TaskManager.ActivityInfo { id: actividades }
    // Las apps fijas (main.cpp, «fijas»; un programa del dock anterior no las tiene: las de serie) y la papelera al final
    readonly property var serie: ["org.kde.dolphin", "firefox", "org.kde.okular", "org.kde.kate", "systemsettings"]
    readonly property var fijas: typeof puente.fijas === "undefined" ? serie : Array.from(puente.fijas)
    function idLimpio(appId) { return String(appId || "").replace(/^applications:/, "").replace(/\.desktop$/, "") }
    function guardarFijas(lista) { if (typeof puente.fijar === "function") puente.fijar(lista) }
    // JC 28/11 (visto al grabar): al abrirse la bienvenida salía un momento un icono genérico «W» de app desconocida.
    // Las ventanas propias de Markai (la cara, la bienvenida, el protector, el modo agente, el inicio, este dock) nunca
    // salen en el dock: la esfera ya es Markai. Lo normal es que sean capas de Plasma (no son ventanas para KWin), pero
    // si alguna llega como ventana normal (p. ej. sin la parte QML de layer-shell-qt), aquí no se ve.
    readonly property var propiasIds: ["markai-cara", "markai", "markai-dock", "markai-agente", "org.markai.cara"]
    function esPropia(appId, nombre) {
        const id = idLimpio(appId).toLowerCase(), n = String(nombre || "").toLowerCase()
        return propiasIds.indexOf(id) >= 0 || id.indexOf("markai-cara") === 0 || n === "markai-cara" || n === "markai-dock"
    }
    // las filas de `tareas` que son de Markai (se recalcula cuando un icono cambia: ver Icono.oculta más abajo)
    property int cambiosPropias: 0
    readonly property var filasPropias: {
        v.cambiosPropias
        const s = []
        for (let i = 0; i < iconos.count; i++) {
            const it = iconos.itemAt(i)
            if (it && it.oculta) s.push(i)
        }
        return s
    }
    TaskManager.TasksModel {
        id: tareas
        groupMode: TaskManager.TasksModel.GroupApplications
        sortMode: TaskManager.TasksModel.SortManual
        launchInPlace: true
        separateLaunchers: false
        filterByVirtualDesktop: false
        filterByScreen: false
        filterByActivity: true
        filterMinimized: false
        virtualDesktop: escritorios.currentDesktop
        activity: actividades.currentActivity
        // JC 19/11: la papelera, siempre a la vista (abre trash:/ en Dolphin)
        launcherList: v.fijas.map(a => "applications:" + a + ".desktop").concat(["applications:markai-papelera.desktop"])
    }
    // JC 23/11: tres apps a cada lado de la esfera (con el botón de aplicaciones, cuatro a la izquierda): la esfera
    // queda en el centro con el cristal centrado; las ventanas de otras apps se suman a la derecha.
    // JC 01/12: el agente se mueve (la esfera se arrastra) y las demás pueden ir a su derecha: cuántas quedan a su
    // izquierda lo guarda main.cpp («agente» de dock.json); de serie, tres. Nunca pasa de la papelera (siempre la última).
    readonly property int antesDeLaEsfera: Math.max(0, Math.min(typeof puente.agente === "number" ? puente.agente : 3,
                                                                  tareas.count - filasPropias.length - 1))
    readonly property int casillas: tareas.count - filasPropias.length + 2
    // La papelera, siempre la última (como en un Mac): las ventanas de apps no fijas van antes que ella
    property int papeleraFila: -1
    function orden(fila) {   // su sitio entre las que se ven (sin las de Markai), con la papelera al final
        const n = tareas.count - filasPropias.length
        if (papeleraFila >= 0 && fila === papeleraFila) return Math.max(0, n - 1)
        let o = 0
        for (let i = 0; i < fila; i++) if (i !== papeleraFila && filasPropias.indexOf(i) < 0) o++
        return Math.min(o, Math.max(0, n - 1))
    }
    function casilla(fila) { const o = orden(fila); return o < antesDeLaEsfera ? o + 1 : o + 2 }
    readonly property int casillaEsfera: antesDeLaEsfera + 1

    // Posición de cada casilla. El «crecer» se calcula sobre las posiciones en reposo (si no, temblaría).
    // La esfera manda: su centro es siempre el de la pantalla y las casillas se reparten a sus lados.
    // «aparta»: 3 · se abren un poco alrededor de Markai; 4 · se van a los lados cuando sale la barra.
    // «nace» (0 → 1): todo sale de la esfera (al arrancar). Con 0, solo está la esfera.
    readonly property var reparto: {
        const n = casillas, w = [], x = [], c0 = width / 2, cE = casillaEsfera
        const x0 = c0 - cE * (base + hueco) - base / 2   // en reposo, el centro de la esfera es el de la pantalla
        for (let i = 0; i < n; i++) {
            const c = x0 + i * (base + hueco) + base / 2
            const d = Math.abs(mx - c)
            const g = d < alcance ? Math.pow(Math.cos(Math.PI / 2 * d / alcance), 2) : 0
            w.push(base * (1 + (crece - 1) * g * fuerza * (1 - barra)))
        }
        x[cE] = c0 - w[cE] / 2
        let p = x[cE]
        for (let i = cE - 1; i >= 0; i--) { p -= hueco + w[i]; x[i] = p }
        p = x[cE] + w[cE]
        for (let i = cE + 1; i < n; i++) { x[i] = p + hueco; p = x[i] + w[i] }
        // revisión 23/11: con muchas ventanas abiertas (van a la derecha) el lado derecho se salía de la pantalla: si
        // no cabe, todo se corre a la izquierda lo justo (la esfera deja el centro solo entonces)
        const sobra = Math.min(x[n - 1] + w[n - 1] + relleno - width, x[0] - relleno)
        if (sobra > 0) for (let i = 0; i < n; i++) x[i] -= sobra
        const izq = x[0] - relleno, total = x[n - 1] + w[n - 1] + relleno - izq
        for (let i = 0; i < n; i++) {
            const lado = i < cE ? -1 : i > cE ? 1 : 0
            const aparta = lado * (10 * e * foco + 70 * e * barra) * (1 + Math.abs(i - cE) * 0.15)
            // nacer: cada centro sale del de la esfera
            x[i] = c0 + (x[i] + w[i] / 2 + aparta - c0) * nace - w[i] / 2
        }
        return { w: w, x: x, total: total * nace, izq: c0 + (izq - c0) * nace }
    }
    function centro(casilla) { return (reparto.x[casilla] ?? 0) + (reparto.w[casilla] ?? base) / 2 }

    // ── sombra (capas suaves) y cristal ──
    Item {
        id: dock
        anchors.fill: parent
        opacity: (1 - v.barra) * Math.min(1, v.nace * 1.5)   // 4 · se recoge: en su sitio queda la barra
        visible: v.barra < 0.99 && v.nace > 0     // tapado por la barra (o aún plegado): no se dibuja ni anima
        // JC 24/11 («ahora se ven tres diferentes… deben hablar el mismo idioma»): el vidrio de Markai (Vidrio.qml, el
        // del panel: tinte azul noche al 54 %, filo de luz, brillo y sombra solo por fuera; 88 % en «ligero»). Antes:
        // blanco al 4–14 % con una sombra que caía debajo y lo oscurecía. Sin letras encima: al nivel de cuerpo.
        Vidrio {
            x: cristal.x; y: cristal.y; width: cristal.width; height: cristal.height
            desenfoque: !puente.ligero
            radio: v.radioCristal
            escala: v.e
        }
        Rectangle {
            id: cristal
            x: v.reparto.izq; width: v.reparto.total
            y: v.yCristal; height: v.altoCristal
            radius: v.radioCristal
            clip: true
            color: "transparent"   // el vidrio va debajo; aquí, solo las luces

            // 1 · la luz de la esfera en el centro del cristal (más fuerte con el foco en Markai)
            Luz {
                anchors.fill: parent
                cx: v.centro(v.casillaEsfera) - cristal.x; cy: cristal.height / 2
                radio: (170 + 60 * v.foco) * v.e
                tinte: Qt.rgba(0.47, 0.67, 0.96, 0.28 + 0.25 * v.foco + 0.15 * esfera.latido)
            }
            // 2 · el reflejo de color bajo cada app que crece
            Repeater {
                model: tareas
                Luz {
                    anchors.fill: parent
                    required property int index
                    required property var model
                    readonly property int c: v.casilla(index)
                    readonly property real crecido: ((v.reparto.w[c] ?? v.base) / v.base - 1) / (v.crece - 1)
                    visible: crecido > 0.02 && !puente.ligero && v.filasPropias.indexOf(index) < 0
                    cx: v.centro(c) - cristal.x; cy: cristal.height - 4 * v.e
                    radio: (v.reparto.w[c] ?? v.base) * 1.1
                    tinte: v.alfa(v.colorDe(model.AppId), 0.5 * crecido)
                }
            }
            // la luz que sigue al cursor
            Luz {
                anchors.fill: parent
                visible: v.fuerza > 0.01 && !puente.ligero
                cx: v.mx - cristal.x; cy: 0; radio: 150 * v.e
                tinte: Qt.rgba(0.67, 0.80, 1, 0.26 * v.fuerza)
            }
            // 6 · la onda de color al tocar una app
            Shape {
                id: onda
                property real cx: 0
                property real r: 0
                property string tono: "#7FB0E8"
                property real fuerza: 0
                anchors.fill: parent
                visible: fuerza > 0 && !puente.ligero
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeWidth: 0
                    fillGradient: RadialGradient {
                        centerX: onda.cx; centerY: cristal.height / 2; centerRadius: Math.max(1, onda.r)
                        focalX: centerX; focalY: centerY
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 0.75; color: v.alfa(onda.tono, 0.45 * onda.fuerza) }
                        GradientStop { position: 1; color: "transparent" }
                    }
                    PathRectangle { width: cristal.width; height: cristal.height }
                }
                function lanzar(x, tono) { cx = x; onda.tono = tono; animOnda.restart() }
                ParallelAnimation {
                    id: animOnda
                    NumberAnimation { target: onda; property: "r"; from: 20 * v.e; to: 560 * v.e; duration: 1300; easing.type: Easing.OutCubic }
                    NumberAnimation { target: onda; property: "fuerza"; from: 1; to: 0; duration: 1300; easing.type: Easing.InQuad }
                }
            }
            // la «repisa» (línea de luz arriba) ahora es el filo del vidrio (Vidrio.qml)
        }
    }

    // ── el ratón ──
    // Con el ratón encima, la zona sube solo lo que suben los iconos crecidos: por encima del cristal empieza la
    // ventana maximizada y un clic ahí es suyo (JC 20/11: «tapa los botones de las ventanas»).
    MouseArea {
        id: raton
        x: v.reparto.izq - 20; width: v.reparto.total + 40
        y: v.yCristal - (v.fuerza > 0 ? Math.ceil(v.base * (v.crece - 1) * 1.12) + 2 : 0); height: v.height - y
        visible: v.barra < 0.5 && v.nace > 0.99   // con la barra abierta (o naciendo), el dock no recibe nada
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onPositionChanged: (m) => { v.mx = m.x + x; v.fuerza = 1 }
        onContainsMouseChanged: if (!containsMouse) { v.fuerza = 0; salida.restart(); if (v.menuApp) cierraMenu.restart() }
    }
    Timer { id: salida; interval: 240; onTriggered: if (!raton.containsMouse) v.mx = -1e4 }

    // ── botón de las aplicaciones ──
    Icono {
        casilla: 0
        icono: "view-app-grid-symbolic"
        nombre: T.t("Aplicaciones")
        tono: "#8E7CF0"
        onPulsado: puente.menuApps()
    }

    // ── la esfera del agente ──
    Item {
        id: esfera
        readonly property real w: (v.reparto.w[v.casillaEsfera] ?? v.base) * (1 + 0.12 * v.foco)
        property real dx: 0              // arrastrándola (JC 01/12)
        property bool arrastra: false
        property bool salta: false       // al soltarla en otro sitio no se desliza: todo se recoloca de una vez
        Behavior on dx { enabled: !esfera.arrastra && !esfera.salta; NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
        x: v.centro(v.casillaEsfera) - w / 2 + dx
        width: w; height: w
        y: v.yIconos - w - (w - v.base) * 0.12
        // siempre en el centro (ver «reparto»). Con la barra abierta, la esfera es la de la barra (ver «esferaPropia»)
        z: 1   // encima de las apps: al nacer, salen de detrás de ella
        opacity: v.esferaPropia ? v.aparece : 0
        visible: opacity > 0
        readonly property bool encima: raton.containsMouse && Math.abs(v.mx - v.centro(v.casillaEsfera)) < v.base * 0.7
        readonly property bool activa: puente.estado !== "reposo" && puente.estado !== ""
        property real latido: 0
        SequentialAnimation on latido {      // solo si piensa o tiene el ratón encima: quieto no gasta
            running: (esfera.activa || esfera.encima) && !puente.ligero && esfera.visible  // tapado: quieto
            loops: Animation.Infinite
            NumberAnimation { to: 1; duration: 1600; easing.type: Easing.InOutSine }
            NumberAnimation { to: 0; duration: 1600; easing.type: Easing.InOutSine }
            onRunningChanged: if (!running) esfera.latido = 0
        }
        Luz {   // halo fuera del cristal
            visible: !puente.ligero
            x: -width / 2 + esfera.w / 2; y: -height / 2 + esfera.w / 2
            width: esfera.w * 3; height: width
            cx: width / 2; cy: height / 2; radio: esfera.w * (1.0 + 0.6 * v.foco)
            tinte: Qt.rgba(0.43, 0.65, 0.94, 0.30 + 0.20 * v.foco + 0.15 * esfera.latido)
        }
        MarkaiEsfera {
            anchors.fill: parent
            satelites: false
            respira: false   // la respiración redibujaba el dock (y su desenfoque) sin parar (Asus 08/11)
            ligero: puente.ligero
            estado: puente.caraAbierta ? "riposo" : ({ pienso: "pensa", trabajo: "lavora", escucho: "ascolta", hablo: "parla", error: "errore" })[puente.estado] ?? "riposo"
        }
        Rotulo { texto: T.t("Pídeme algo"); visible: esfera.encima && v.barra < 0.1 && v.nace > 0.99 }
        MouseArea {
            anchors.fill: parent
            preventStealing: true
            property real x0: 0
            property bool movida: false
            onPressed: (m) => { x0 = mapToItem(null, m.x, m.y).x; movida = false }
            onPositionChanged: (m) => {
                if (!pressed || !(m.buttons & Qt.LeftButton) || typeof puente.fijarAgente !== "function") return
                const ddx = mapToItem(null, m.x, m.y).x - x0
                if (!esfera.arrastra && Math.abs(ddx) > 10 * v.e) { esfera.arrastra = true; movida = true }
                if (esfera.arrastra) esfera.dx = ddx
            }
            onReleased: if (esfera.arrastra) { const x = esfera.dx; esfera.arrastra = false; v.soltarAgente(v.centro(v.casillaEsfera) + x); if (esfera.dx !== 0) esfera.dx = 0 }
            onCanceled: { esfera.arrastra = false; esfera.dx = 0 }
            onClicked: if (!movida) puente.alternarCara()
        }
    }

    // El agente se arrastra por el dock: se queda entre los iconos donde se suelta y las demás le hacen sitio.
    // (el dock vuelve a centrarlo en la pantalla: lo que cambia es cuántas apps quedan a cada lado)
    function iconosPlanos() {   // los centros de lo que se ve (sin la papelera ni las ventanas de Markai), de izquierda a derecha
        const r = []
        for (let i = 0; i < iconos.count; i++) {
            const it = iconos.itemAt(i)
            if (it && !it.oculta && !it.papelera) r.push(centro(it.casilla))
        }
        return r.sort((a, b) => a - b)
    }
    function antesEn(xx) { return iconosPlanos().filter(c => c < xx).length }   // cuántas quedarían a su izquierda
    function soltarAgente(xx) {
        const n = antesEn(xx)
        if (n === antesDeLaEsfera) return                 // vuelve a su sitio (suave: dx se anima a 0)
        esfera.salta = true
        puente.fijarAgente(n)                             // la esfera sigue en el centro: los iconos se recolocan a su alrededor
        esfera.dx = 0
        esfera.salta = false
    }
    Rectangle {   // dónde va a quedar el agente: una raya de luz entre los iconos
        readonly property var cs: esfera.arrastra ? v.iconosPlanos() : []
        readonly property int n: esfera.arrastra ? v.antesEn(v.centro(v.casillaEsfera) + esfera.dx) : 0
        visible: esfera.arrastra && n !== v.antesDeLaEsfera
        x: (n < cs.length ? cs[n] - v.base / 2 - v.hueco / 2 : (cs.length ? cs[cs.length - 1] + v.base / 2 + v.hueco / 2 : 0)) - width / 2
        width: 3 * v.e; radius: width / 2
        y: v.yIconos - v.base; height: v.base
        color: tema.claro ? tema.acento : "#EAF2FF"
        opacity: 0.85
    }

    // ── aplicaciones y ventanas ──
    Repeater {
        id: iconos
        model: tareas
        onItemAdded: v.cambiosPropias++     // las de Markai se recuentan con cada icono que llega o se va
        onItemRemoved: v.cambiosPropias++
        Icono {
            id: ic
            required property int index
            required property var model
            readonly property bool papelera: v.idLimpio(model.AppId) === "markai-papelera"
            oculta: v.esPropia(model.AppId, model.AppName)
            onOcultaChanged: v.cambiosPropias++
            onIndexChanged: v.cambiosPropias++
            casilla: v.casilla(index)
            // JC 27/11: la papelera con el mismo estilo que las demás, llena o vacía (main.cpp vigila su carpeta)
            fuente: papelera ? (puente.papeleraLlena === true ? "markai-papelera-llena" : "markai-papelera") : model.decoration
            movible: !papelera && v.enFijas(model.AppId) !== ""
            onMenu: v.abrirMenu(ic, model, index)
            onSoltada: v.soltarIcono(ic)
            nombre: v.nombreDe(model.AppId, model.AppName || model.display || "")
            appId: model.AppId || ""
            tono: v.colorDe(model.AppId)
            abierta: model.IsWindow === true
            activa: model.IsActive === true
            pide: model.IsDemandingAttention === true
            lanzando: model.IsStartup === true
            onPulsado: {
                const i = tareas.makeModelIndex(index)
                if (model.IsWindow && model.IsActive && !model.IsGroupParent) tareas.requestToggleMinimized(i)
                else {
                    if (!model.IsWindow) {
                        ic.rebotar()
                        // JC 20/11: lo que se abre desde el dock cuenta en «Más usadas» del inicio (si el programa del
                        // dock ya sabe mandarlo: el de una actualización anterior no; el de la ISO nueva sí)
                        if (typeof puente.enviar === "function") puente.enviar({ tipo: "apps.usada", app: model.AppId || "" })
                    }
                    onda.lanzar(v.centro(casilla) - cristal.x, tono)
                    tareas.requestActivate(i)
                }
            }
            onNueva: {
                ic.rebotar()
                if (typeof puente.enviar === "function") puente.enviar({ tipo: "apps.usada", app: model.AppId || "" })
                tareas.requestNewInstance(tareas.makeModelIndex(index))
            }
            Binding { when: ic.papelera; target: v; property: "papeleraFila"; value: ic.index }
        }
    }

    // ── poner y quitar (JC 27/11) ──
    // JC 30/11 («como en el Mac»): arrastrar un icono fijo lo mueve y las demás le hacen sitio al momento; sacarlo
    // del dock (hacia arriba o más allá de los extremos, ver Icono.fuera) y soltarlo lo quita con un «puf». La papelera,
    // la esfera y el botón de aplicaciones no se mueven ni se quitan (no son «movible»).
    // El nombre tal como está en las fijas («" si no está). Sin distinguir mayúsculas: el gestor de tareas a veces
    // da el nombre en minúsculas («org.mozilla.thunderbird») y entonces no se podía mover ni quitar.
    function enFijas(appId) {
        const id = idLimpio(appId).toLowerCase()
        return fijas.find(a => a.toLowerCase() === id) ?? ""
    }
    property Item arrastrado: null       // el icono que se arrastra ahora
    property var planSoltado: null       // al soltar: dónde va cada una hasta que el gestor de tareas se recoloca
    readonly property var huecos: arrastrado ? planDe(arrastrado).en : planSoltado
    Timer { id: finPlan; interval: 900; onTriggered: v.planSoltado = null }
    // Cómo quedaría el dock si se soltara ya: la lista nueva y, para cada fija, la casilla que ocupará
    function planDe(ic) {
        const id = enFijas(ic.appId)
        const lista = ic.fuera ? fijas.filter(a => a !== id) : conIdEn(id, centro(ic.casilla) + ic.dx, id)
        const casillaDe = {}, sitios = []
        for (let i = 0; i < iconos.count; i++) {
            const it = iconos.itemAt(i)
            if (it && it.movible) { casillaDe[enFijas(it.appId)] = it.casilla; sitios.push(it.casilla) }
        }
        sitios.sort((a, b) => a - b)
        const en = {}
        let k = 0
        for (const a of lista) if (casillaDe[a] !== undefined) en[a] = sitios[k++]
        return { lista: lista, en: en }
    }
    // JC 01/12: el agente se mueve y las demás pueden ir a su derecha. Cuántas apps quedan a la izquierda de la esfera
    // tras poner (o quitar) `id` en `xx`: las demás siguen a su lado y `id` cuenta si cae a la izquierda de la esfera.
    function antesTras(id, xx, quitar) {
        const pos = fijas.indexOf(id)
        const eraIzq = pos >= 0 && pos < antesDeLaEsfera
        return Math.max(0, antesDeLaEsfera - (eraIzq ? 1 : 0) + (!quitar && xx < centro(casillaEsfera) ? 1 : 0))
    }
    function guardarConAgente(lista, antes) {
        if (typeof puente.fijarAgente === "function" && antes !== antesDeLaEsfera) puente.fijar(lista, antes)
        else guardarFijas(lista)
    }
    function soltarIcono(ic) {
        const id = enFijas(ic.appId), p = id !== "" ? planDe(ic) : null
        const xFin = centro(ic.casilla) + ic.dx
        arrastrado = null
        if (!p) { ic.arrastra = false; ic.dx = 0; ic.dy = 0; return }
        const antes = antesTras(id, xFin, ic.fuera)
        if (antes !== antesDeLaEsfera) {   // cruzó al agente: los huecos son los de la nueva cuenta
            const en = {}
            p.lista.forEach((a, k) => { en[a] = k < antes ? k + 1 : k + 2 })
            p.en = en
        }
        planSoltado = p.en; finPlan.restart()
        if (ic.fuera) {
            puf.lanzar(ic); ic.despedir()
            ic.arrastra = false; ic.dx = 0; ic.dy = 0
        } else {
            // sin salto: se queda donde se soltó y se desliza a su hueco nuevo
            ic.dx = centro(ic.casilla) + ic.dx - centro(p.en[id] ?? ic.casilla)
            ic.arrastra = false; ic.dx = 0; ic.dy = 0
        }
        guardarConAgente(p.lista, antes)
    }
    // La lista de fijas con `id` en el hueco más cercano a `xSuelta` (contando solo las fijas que no son `fuera`)
    function conIdEn(id, xSuelta, fuera) {
        const resto = fijas.filter(a => a !== id), centros = {}
        for (let i = 0; i < iconos.count; i++) {
            const it = iconos.itemAt(i)
            if (it && it.movible) centros[idLimpio(it.appId)] = centro(it.casilla)
        }
        let pos = 0
        for (let i = 0; i < resto.length; i++)
            if (resto[i] !== fuera && (centros[resto[i]] ?? -1e9) < xSuelta) pos = i + 1
        resto.splice(pos, 0, id)
        return resto
    }
    // Arrastrar un programa desde fuera (Dolphin con un .desktop, el menú de Plasma): se queda donde se suelta
    property string llega: ""
    property real llegaX: 0
    // d = lo que llega: las direcciones (text/uri-list) y, si el origen solo manda texto (algunos menús mandan
    // «applications:org.kde.kcalc.desktop» o la ruta suelta como text/plain), las líneas del texto
    function idDeArrastre(d) {
        if (typeof puente.idDeUrl !== "function" || !d) return ""
        const cand = []
        for (let i = 0; i < (d.urls ? d.urls.length : 0); i++) cand.push(String(d.urls[i]))
        if (d.hasText && d.text) String(d.text).split(/\r?\n/).forEach(l => { if (l.trim() !== "") cand.push(l.trim()) })
        for (let i = 0; i < cand.length; i++) {
            const id = puente.idDeUrl(cand[i])
            if (id !== "" && id !== "markai-papelera") return id
        }
        return ""
    }
    // Lupa 30/11 («como en el Mac»): archivos soltados ENCIMA de la papelera van a la papelera (se recuperan desde ella:
    // no es borrar, no se pregunta). Solo encima de su icono: en el resto del dock un archivo no se acepta.
    property bool archivos: false        // lo que se arrastra ahora son archivos (no un programa)
    function archivosDe(d) {
        const r = []
        for (let i = 0; i < (d && d.urls ? d.urls.length : 0); i++)
            if (String(d.urls[i]).startsWith("file:///")) r.push(String(d.urls[i]))
        return r
    }
    function papeleraEn(xx) {   // ¿esa x cae sobre el icono de la papelera?
        const it = papeleraFila >= 0 ? iconos.itemAt(papeleraFila) : null
        if (!puedeVaciar || !it) return false
        return Math.abs(xx - centro(it.casilla)) <= (reparto.w[it.casilla] ?? base) / 2 + 4 * e
    }
    DropArea {
        x: raton.x; width: raton.width
        y: v.yCristal - v.base; height: v.height - y
        enabled: v.barra < 0.5 && v.nace > 0.99
        onEntered: (d) => {
            const id = v.idDeArrastre(d)
            if (id === "") {
                if (!v.puedeVaciar || v.archivosDe(d).length === 0) { d.accepted = false; return }
                // se acepta al entrar (si no, el dock deja de oír el arrastre) y luego solo encima de la papelera
                v.archivos = true; v.fuerza = 1; v.mx = d.x + x
                d.accept(Qt.CopyAction)
                return
            }
            v.llega = id; v.llegaX = d.x + x; v.fuerza = 1; v.mx = v.llegaX
            d.accept(Qt.CopyAction)
        }
        onPositionChanged: (d) => {
            v.mx = d.x + x
            if (v.archivos) d.accepted = v.papeleraEn(d.x + x)   // fuera de la papelera, «aquí no»
            else v.llegaX = d.x + x
        }
        onExited: { v.llega = ""; v.archivos = false; v.fuerza = 0 }
        onDropped: (d) => {
            if (v.archivos) {
                v.archivos = false; v.fuerza = 0
                const fs = v.archivosDe(d)
                if (fs.length > 0 && v.papeleraEn(d.x + x) && puente.aLaPapelera(fs) > 0) d.accept(Qt.CopyAction)
                else d.accepted = false
                return
            }
            const id = v.idDeArrastre(d)
            // revisión 30/11: si ya está en el dock (con otro nombre: «applications:…», mayúsculas), se mueve, no se duplica
            const ya = v.fijas.find(a => v.idLimpio(a).toLowerCase() === v.idLimpio(id).toLowerCase())
            if (id !== "") { v.guardarConAgente(v.conIdEn(ya || id, d.x + x, ""), v.antesTras(v.enFijas(id) || ya || id, d.x + x, false)); d.accept(Qt.CopyAction) }
            v.llega = ""; v.fuerza = 0
        }
    }
    Rectangle {   // dónde va a quedar: una raya de luz en el cristal
        visible: v.llega !== ""
        x: v.llegaX - width / 2; width: 3 * v.e; radius: width / 2
        y: v.yIconos - v.base; height: v.base
        color: tema.claro ? tema.acento : "#EAF2FF"
        opacity: 0.85
    }

    // El «puf» al sacar un icono (JC 30/11; JC 01/12: «casi no se nota»). Dura 380 ms y se ve de verdad: el icono se
    // encoge y se apaga mientras un aro suave se abre y ocho nubecitas (tres tamaños) salen hacia fuera, subiendo un
    // poco, y se disuelven. Barato (el piso es un portátil de 2 núcleos con render por software): círculos planos sin
    // sombras ni shaders, 8 + 1 elementos, y quieto no se dibuja ni se anima. En modo ligero, sin las nubecitas.
    Item {
        id: puf
        Kirigami.Theme.colorSet: Kirigami.Theme.Window
        Kirigami.Theme.inherit: false
        property var fuente: ""
        property real t: 1
        visible: t < 1
        z: 5
        Kirigami.Icon {
            anchors.fill: parent
            source: puf.fuente
            isMask: false
            scale: 1 - 0.8 * puf.t           // se encoge hasta casi nada
            opacity: Math.max(0, 1 - 1.5 * puf.t)
        }
        Rectangle {   // el aro: la onda de la nubecita
            anchors.centerIn: parent
            width: puf.width * (0.6 + 1.5 * puf.t); height: width; radius: width / 2
            color: "transparent"
            border.width: Math.max(1, Math.round(2 * v.e))
            border.color: tema.claro ? "#5A6272" : "#EAF2FF"
            opacity: 0.55 * (1 - puf.t)
        }
        Repeater {
            model: puente.ligero ? 0 : 8
            Rectangle {
                required property int index
                readonly property real ang: index * Math.PI / 4 + 0.3
                readonly property real tam: puf.width * (index % 3 === 0 ? 0.42 : index % 3 === 1 ? 0.32 : 0.24)
                width: tam * (0.7 + 0.8 * puf.t); height: width; radius: width / 2
                x: puf.width / 2 + Math.cos(ang) * puf.width * 0.95 * puf.t - width / 2
                y: puf.height / 2 + Math.sin(ang) * puf.width * 0.95 * puf.t - puf.width * 0.35 * puf.t - height / 2
                color: tema.claro ? "#6B7384" : "#E6EEF8"
                opacity: 0.7 * (1 - puf.t) * Math.min(1, puf.t * 8)
            }
        }
        NumberAnimation { id: animPuf; target: puf; property: "t"; from: 0; to: 1; duration: 380; easing.type: Easing.OutCubic }
        function lanzar(ic) {
            fuente = ic.fuente !== undefined ? ic.fuente : ic.icono
            x = ic.x; y = ic.y; width = ic.w; height = ic.w
            animPuf.restart()
        }
    }

    // El menú del clic derecho: vidrio como el de las ventanas (Kvantum «Markai»), encima del icono
    // (un programa del dock anterior al 30/11 no sabe vaciar la papelera ni recibir archivos: entonces no se ofrece)
    readonly property bool puedeVaciar: typeof puente.aLaPapelera === "function"
    property var menuApp: null
    property var menuOpciones: []
    property int menuFila: -1
    function abrirMenu(ic, m, fila) {
        const id = idLimpio(m.AppId)
        const op = []
        if (ic.papelera) {
            op.push({ t: T.t("Abrir la papelera"), a: "abrir" })
            // lupa 30/11: vaciarla es borrar para siempre: el núcleo pide el botón en la barra, como por voz (solo con
            // un programa del dock que sabe mandarlo y si hay algo dentro)
            if (puedeVaciar && puente.papeleraLlena === true) op.push({ t: T.t("Vaciar la papelera…"), a: "vaciar" })
        }
        else {
            if (m.IsWindow === true) op.push({ t: T.t("Nueva ventana"), a: "nueva" })
            if (enFijas(id) !== "") op.push({ t: T.t("Quitar del dock"), a: "quitar" })
            else if (typeof puente.idDeUrl === "function" && puente.idDeUrl("applications:" + id + ".desktop") !== "")
                op.push({ t: T.t("Dejar en el dock"), a: "dejar" })
            if (m.IsWindow === true) op.push({ t: m.IsGroupParent === true ? T.t("Cerrar todas") : T.t("Cerrar"), a: "cerrar" })
            if (m.IsWindow !== true) op.unshift({ t: T.t("Abrir"), a: "abrir" })
            if (sePuedeDesinstalar(id)) op.push({ t: T.t("Desinstalar…"), a: "desinstalar" })
        }
        menuApp = ic; menuFila = fila; menuOpciones = op
        Qt.callLater(zonas)
    }
    // JC 03/12 («varios caminos»): «Desinstalar…» abre «Aplicaciones» (la de Preferencias) con esta app marcada; allí
    // su botón pasa por el núcleo y los frenos, como «desinstala X» dicho. El dock no quita nada (ni sabe mandarlo:
    // main.cpp, ya compilado, solo manda dos cosas al núcleo). Lo de serie del dock y lo de Markai no lo ofrecen; si
    // otra app vino con el sistema, la ventana lo dice y no la lista (las de KDE que pone Markai, como Krita, sí salen)
    function sePuedeDesinstalar(id) {
        return id !== "" && serie.indexOf(id) < 0 && !/^(markai|systemsettings|firefox|libreoffice)/.test(id)
            && /^[A-Za-z0-9][A-Za-z0-9._+-]{0,119}$/.test(id)
    }
    function cerrarMenu() { if (menuApp) { menuApp = null; menuOpciones = []; Qt.callLater(zonas) } }
    function hacerMenu(a) {
        const ic = menuApp, i = tareas.makeModelIndex(menuFila), id = ic ? idLimpio(ic.appId) : ""
        cerrarMenu()
        if (!ic) return
        if (a === "vaciar") puente.enviar({ tipo: "papelera.vaciar" })   // el núcleo pide el botón (borra para siempre)
        else if (a === "abrir") ic.pulsado()
        else if (a === "nueva") ic.nueva()
        else if (a === "quitar") { puf.lanzar(ic); ic.despedir(); guardarConAgente(fijas.filter(x => x !== enFijas(id)), antesTras(enFijas(id), 0, true)) }
        else if (a === "dejar") { guardarFijas(fijas.concat([id])); ic.rebotar() }
        else if (a === "cerrar") tareas.requestClose(i)
        else if (a === "desinstalar") Qt.openUrlExternally("markai-aplicaciones:" + id)   // v3/sistema/aplicaciones
    }
    Timer { id: cierraMenu; interval: 700; onTriggered: if (!zonaMenu.containsMouse && !raton.containsMouse) v.cerrarMenu() }
    Item {
        id: menu
        visible: v.menuApp !== null && v.menuOpciones.length > 0
        z: 5
        readonly property real fila: Math.round(30 * v.e)
        readonly property real pad: Math.round(6 * v.e)
        width: Math.max(Math.round(150 * v.e), anchoMenu.implicitWidth + 2 * Math.round(16 * v.e) + 2 * pad)
        height: v.menuOpciones.length * fila + 2 * pad
        x: Math.max(4, Math.min(v.width - width - 4, (v.menuApp ? v.centro(v.menuApp.casilla) : 0) - width / 2))
        y: Math.max(0, (v.menuApp ? v.menuApp.y : v.yIconos - v.base) - height - Math.round(10 * v.e))
        onVisibleChanged: Qt.callLater(v.zonas)
        Text { id: anchoMenu; visible: false
               font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(14 * v.e))
               text: v.menuOpciones.reduce((a, o) => o.t.length > a.length ? o.t : a, "") }
        Rectangle {   // el vidrio (tinte al 80 %: el dock no pide desenfoque aquí) con su filo y el canto claro arriba
            anchors.fill: parent; radius: Math.round(10 * v.e)
            color: tema.vidrio(puente.ligero ? 0.95 : 0.86)
            border.width: 1; border.color: tema.tinta(0.12)
        }
        Rectangle {
            x: Math.round(10 * v.e); width: parent.width - 2 * x; height: 1
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.rgba(1, 1, 1, 0.12) }
                GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.40) }
                GradientStop { position: 1; color: Qt.rgba(1, 1, 1, 0.12) }
            }
        }
        MouseArea {
            id: zonaMenu
            anchors.fill: parent
            hoverEnabled: true
            onContainsMouseChanged: if (!containsMouse) cierraMenu.restart()
        }
        Column {
            x: menu.pad; y: menu.pad; width: menu.width - 2 * menu.pad
            Repeater {
                model: v.menuOpciones
                Rectangle {
                    required property var modelData
                    width: parent.width; height: menu.fila; radius: Math.round(6 * v.e)
                    color: zonaOp.containsMouse ? tema.tinta(0.14) : "transparent"
                    Text {
                        x: Math.round(12 * v.e); anchors.verticalCenter: parent.verticalCenter
                        text: modelData.t
                        color: modelData.a === "quitar" || modelData.a === "cerrar" ? tema.texto : tema.fuerte
                        font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(14 * v.e))
                    }
                    MouseArea { id: zonaOp; anchors.fill: parent; hoverEnabled: true; onClicked: v.hacerMenu(modelData.a) }
                }
            }
        }
    }

    // ── 5 · el hilo de luz: de la esfera a la app con la que trabaja el agente ──
    Shape {
        id: hilo
        property real ax: 0
        property real bx: 0
        property real avance: 0      // 0 → 1: la punta viaja; 1 → 2: se apaga
        readonly property real yy: v.yIconos - v.base / 2
        readonly property real alto: 70 * v.e
        anchors.fill: parent
        visible: avance > 0 && avance < 2 && !puente.ligero
        opacity: avance <= 1 ? 1 : 2 - avance
        preferredRendererType: Shape.CurveRenderer
        function punto(s) { return Qt.point(ax + (bx - ax) * s, yy - 4 * alto * s * (1 - s)) }
        Trazo { grosor: 10; alfa: 0.18 }
        Trazo { grosor: 4; alfa: 0.5 }
        Trazo { grosor: 1.6; alfa: 1 }
        NumberAnimation { id: animHilo; target: hilo; property: "avance"; from: 0; to: 2; duration: 2200; easing.type: Easing.InOutSine }
        function tirar(casilla) {
            ax = v.centro(v.casillaEsfera); bx = v.centro(casilla)
            animHilo.restart()
        }
    }
    // Si la barra está abierta, el hilo espera a que el dock vuelva (la app que se abre le quita el foco a la
    // barra y la barra se recoge): así se ve de dónde sale y a dónde va.
    property string hiloPendiente: ""
    Timer { id: olvidarHilo; interval: 6000; onTriggered: v.hiloPendiente = "" }
    Connections {
        target: puente
        function onUsa(app) {
            if (!app) return
            if (v.barra > 0.05) { v.hiloPendiente = app; olvidarHilo.restart(); return }
            v.tirarHilo(app)
        }
    }
    function tirarHilo(app) {
        {   // la app del dock cuyo id contiene lo que dijo el núcleo («firefox», «org.kde.dolphin»…)
            for (let i = 0; i < iconos.count; i++) {
                const ic = iconos.itemAt(i)
                if (ic && !ic.oculta && ic.appId.toLowerCase().indexOf(app) >= 0) {
                    hilo.tirar(ic.casilla)
                    ic.encender()
                    return
                }
            }
        }
    }

    // ── zonas: el ratón solo donde está el dock; el cristal con desenfoque detrás ──
    function zonas() {
        if (barra > 0.5) puente.zonas({ x: 0, y: 0, w: 1, h: 1 }, { x: 0, y: 0, w: 0, h: 0, r: 0 })
        else {
            let x0 = raton.x, y0 = raton.y, x1 = raton.x + raton.width, y1 = raton.y + raton.height
            if (menu.visible) {   // el menú del clic derecho también recibe el ratón
                x0 = Math.min(x0, menu.x); y0 = Math.min(y0, menu.y)
                x1 = Math.max(x1, menu.x + menu.width); y1 = Math.max(y1, menu.y + menu.height)
            }
            puente.zonas({ x: x0, y: y0, w: x1 - x0, h: y1 - y0 },
                         { x: cristal.x, y: cristal.y, w: cristal.width, h: cristal.height, r: cristal.radius })
        }
    }
    onRepartoChanged: Qt.callLater(zonas)
    onBarraChanged: {
        Qt.callLater(zonas)
        if (barra > 0.05) cerrarMenu()
        if (barra < 0.05 && hiloPendiente !== "") { const a = hiloPendiente; hiloPendiente = ""; tirarHilo(a) }
    }
    Component.onCompleted: {
        baseAntes = base
        puente.reservar(reserva)
        Qt.callLater(zonas)
        if (conSplash && !puente.splash) animAparece.start()
    }

    // ── piezas ──
    component Luz: Shape {     // un brillo redondo suave (degradado radial)
        id: luz
        property real cx
        property real cy
        property real radio
        property color tinte
        visible: !puente.ligero
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeWidth: 0
            fillGradient: RadialGradient {
                centerX: luz.cx; centerY: luz.cy; centerRadius: Math.max(1, luz.radio)
                focalX: centerX; focalY: centerY
                GradientStop { position: 0; color: luz.tinte }
                GradientStop { position: 1; color: "transparent" }
            }
            PathRectangle { width: luz.width; height: luz.height }
        }
    }

    function alfa(hex, a) {   // "#RRGGBB" con transparencia
        const n = parseInt(String(hex).slice(1), 16)
        return Qt.rgba((n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255, a)
    }

    component Trazo: ShapePath {   // una capa del hilo (tres: halo ancho, medio y núcleo fino)
        property real grosor
        property real alfa
        readonly property real s: Math.min(1, hilo.avance)
        strokeWidth: grosor * v.e
        strokeColor: Qt.rgba(0.63, 0.80, 1, alfa)
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        startX: hilo.ax; startY: hilo.yy
        // la parte de la curva hasta s (de Casteljau): la punta avanza sobre el mismo arco
        PathQuad {
            controlX: hilo.ax + ((hilo.ax + hilo.bx) / 2 - hilo.ax) * s
            controlY: hilo.yy - 2 * hilo.alto * s
            x: hilo.punto(s).x; y: hilo.punto(s).y
        }
    }

    component Rotulo: Rectangle {
        Tema { id: tema }
        property string texto
        anchors.horizontalCenter: parent.horizontalCenter
        y: -height - 12 * v.e
        width: t.implicitWidth + 26 * v.e; height: t.implicitHeight + 12 * v.e
        radius: height / 2
        color: tema.vidrio(0.80)   // el tinte del vidrio; sin desenfoque detrás, más denso (≥ 4,5:1)
        border.width: 1; border.color: tema.tinta(0.12)
        Text {
            id: t; anchors.centerIn: parent
            text: parent.texto
            color: tema.texto
            font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, Math.round(14 * v.e)); font.weight: Font.Medium
        }
    }

    component Icono: Item {
        id: icono
        // Lupa 4, punto 2: los iconos de línea (FollowsColorScheme) se repintan con el texto de esta paleta. El vidrio
        // del dock sigue ahora el esquema elegido (Tema.qml), así que es la de las ventanas: blancos en oscuro, tinta
        // en claro. Fijada aquí para que nada de fuera la cambie (nunca negro sobre negro).
        Kirigami.Theme.colorSet: Kirigami.Theme.Window
        Kirigami.Theme.inherit: false
        property int casilla
        property var fuente
        property string icono: ""
        property string nombre
        property string appId: ""
        property string tono: "#7FB0E8"
        property bool abierta: false
        property bool activa: false
        property bool pide: false
        property bool lanzando: false
        property real salto: 0
        property real brillo: 0          // 5 · se enciende cuando el agente la usa
        property bool movible: false     // fija en el dock: se puede sacar o mover arrastrando
        property bool oculta: false      // una ventana de Markai: no sale (ver esPropia)
        property real dx: 0              // arrastrándola
        property real dy: 0
        property bool arrastra: false
        Behavior on dx { enabled: !icono.arrastra; NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        Behavior on dy { enabled: !icono.arrastra; NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        // soltarla aquí la quita del dock (JC 30/11): por encima del cristal o más allá de sus extremos
        readonly property real centroX: (v.reparto.x[casilla] ?? 0) + w / 2 + dx
        // JC 01/12 (arrastrar hacia arriba no sacaba el icono): la altura del puntero se mide desde el BORDE INFERIOR de
        // la ventana (la ventana crece pegada abajo, así que las coordenadas de arriba cambian), y «fuera» es: el puntero
        // por encima de la franja del dock (cristal + margen + 0,3 de icono) o más allá de los extremos (margen fijo en px).
        property real punteroAbajo: 0
        readonly property real margenLado: Math.round(30 * v.e)
        readonly property bool fuera: arrastra && (punteroAbajo > v.altoCristal + v.margen + v.base * 0.3
                                                   || centroX < v.reparto.izq - margenLado
                                                   || centroX > v.reparto.izq + v.reparto.total + margenLado)
        onArrastraChanged: if (arrastra) v.arrastrado = icono
        // hacer sitio (JC 30/11): mientras otra se arrastra, cada fija se corre a la casilla que tendrá al soltarla
        property real aparta: {
            const h = v.huecos
            if (!h || arrastra || !movible) return 0
            const c = h[v.enFijas(appId)]
            return c === undefined ? 0 : v.centro(c) - v.centro(casilla)
        }
        // solo en vivo; al soltar, el gestor de tareas la pone en su casilla y «aparta» vuelve a 0 sin moverse
        Behavior on aparta { enabled: v.arrastrado !== null; NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
        property real adios: 1           // al quitarla: el «puf» la sustituye; si sigue (tiene ventana), vuelve suave
        signal pulsado()
        signal nueva()
        signal menu()
        signal soltada()
        function rebotar() { rebote.restart() }
        function despedir() { animAdios.restart() }
        function encender() { animBrillo.restart(); rebote.restart() }

        readonly property real w: v.reparto.w[casilla] ?? v.base
        readonly property bool encima: raton.containsMouse && v.mx >= x - v.hueco / 2 && v.mx < x + w + v.hueco / 2
        x: (v.reparto.x[casilla] ?? 0) + dx + aparta
        width: w; height: w
        y: v.yIconos - w - (w - v.base) * 0.12 - salto + dy
        z: arrastra ? 3 : 0
        scale: adios
        opacity: (1 - 0.45 * v.foco) * (1 - v.barra) * Math.min(1, v.nace * 1.4) * (fuera ? 0.55 : 1) * adios
        visible: !oculta && v.barra < 0.99 && v.nace > 0

        Luz {   // 5 · el brillo de su color al llegar el hilo
            visible: icono.brillo > 0 && !puente.ligero
            x: -icono.w; y: -icono.w; width: icono.w * 3; height: width
            cx: width / 2; cy: height / 2; radio: icono.w * 1.3
            tinte: v.alfa(icono.tono, 0.6 * icono.brillo)
        }
        Kirigami.Icon {
            anchors.fill: parent
            source: icono.fuente !== undefined ? icono.fuente : icono.icono
            smooth: true
            roundToIconSize: false
            isMask: false        // los iconos de Markai son de color: nunca teñirlos
        }
        Rotulo { texto: icono.fuera ? T.t("Suelta para quitarla") : icono.nombre
                 visible: (icono.encima && icono.nombre !== "" && v.foco < 0.5 && !icono.arrastra && !v.menuApp) || icono.fuera }
        Rectangle {   // el punto de luz de las apps abiertas, del color de su icono
            visible: icono.abierta
            anchors.horizontalCenter: parent.horizontalCenter
            y: v.height - v.margen - 6 * v.e - icono.y
            width: 5 * v.e; height: width; radius: width / 2
            color: icono.pide ? "#F2A65A" : icono.tono
            opacity: icono.activa ? 1 : 0.75
        }
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
            preventStealing: true
            property point inicio
            property real inicioAbajo: 0     // distancia del clic al borde inferior de la ventana (no cambia al crecer)
            property bool movida: false
            onPressed: (m) => {
                v.cerrarMenu()
                inicio = mapToItem(null, m.x, m.y); movida = false
                inicioAbajo = v.height - inicio.y
                if (icono.movible && (m.button === Qt.LeftButton)) v.pulsando = true
            }
            onPositionChanged: (m) => {
                if (!pressed || !icono.movible || !(m.buttons & Qt.LeftButton)) return
                const p = mapToItem(null, m.x, m.y), ddx = p.x - inicio.x
                const abajo = v.height - p.y, ddy = -(abajo - inicioAbajo)   // subida medida desde el borde inferior
                if (!icono.arrastra && Math.hypot(ddx, ddy) > 10 * v.e) { icono.arrastra = true; movida = true }
                if (icono.arrastra) {
                    icono.punteroAbajo = abajo
                    icono.dx = ddx; icono.dy = Math.max(Math.min(ddy, 0), -(v.height - v.margen - v.base))
                }
            }
            onReleased: { v.pulsando = false; if (icono.arrastra) icono.soltada() }   // Dock.qml (soltarIcono) decide y la devuelve a su sitio
            onCanceled: {
                v.pulsando = false
                if (v.arrastrado === icono) v.arrastrado = null
                icono.arrastra = false; icono.dx = 0; icono.dy = 0
            }
            onClicked: (m) => {
                if (movida) return
                if (m.button === Qt.RightButton) icono.menu()
                else if (m.button === Qt.MiddleButton) icono.nueva()
                else icono.pulsado()
            }
        }
        SequentialAnimation {   // quitarla: desaparece al momento (el «puf» ocupa su sitio); sin ventana, se va del dock
            id: animAdios
            PropertyAction { target: icono; property: "adios"; value: 0 }
            PauseAnimation { duration: 420 }
            NumberAnimation { target: icono; property: "adios"; to: 1; duration: 220; easing.type: Easing.OutCubic }
        }
        SequentialAnimation {   // 6 · rebote al abrir (como mucho 3)
            id: rebote
            loops: 3
            NumberAnimation { target: icono; property: "salto"; to: 18 * v.e; duration: 260; easing.type: Easing.OutQuad }
            NumberAnimation { target: icono; property: "salto"; to: 0; duration: 300; easing.type: Easing.OutBounce }
            onStopped: icono.salto = 0
        }
        SequentialAnimation {
            id: animBrillo
            PauseAnimation { duration: 900 }      // cuando llega el hilo
            NumberAnimation { target: icono; property: "brillo"; to: 1; duration: 250; easing.type: Easing.OutCubic }
            NumberAnimation { target: icono; property: "brillo"; to: 0; duration: 1200; easing.type: Easing.InQuad }
        }
        onAbiertaChanged: if (abierta && rebote.running) rebote.complete()
        onLanzandoChanged: if (lanzando && !rebote.running) rebote.restart()
    }
}
