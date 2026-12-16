// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · la cara: una barra de cristal que nace de la esfera del dock, y encima el último turno entero.
// Estados (del núcleo): reposo · escucho · pienso · trabajo · hablo · permiso. Ver v3/CONTRATO.md e interaccion.md §2.
// Presupuesto de movimiento (HD 3000/4000): solo opacidad y posición/escala de capas; el único shader es la esfera
// (40 px) y solo corre fuera del reposo. Oculta = sin superficie: 0 fotogramas.
// Maqueta 14/11 (aprobada por JC): tres superficies y una sola conversación (el ListModel «tarjetas» de aquí):
//   · la barra rápida (esta ventana): la última pregunta con su respuesta completa; «Seguir en el panel →».
//   · el panel lateral (Panel.qml): a la derecha, reserva su sitio; toda la conversación.
//   · el modo agente (Agente.qml): pantalla completa a dos zonas.
// Y el inicio (Inicio.qml): el menú compacto del botón de aplicaciones del dock.
import QtQuick
import QtQuick.Window
import "Textos.js" as T

Window {
    id: v
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    // JC 22/11 («todo se ve muy grande» en el Asus, 15,6" a 1366 × 768): el tamaño de todo lo de Markai, de 0,85 a 1,15.
    // Lo guarda el núcleo (v3/nucleo/tamano.py: 0,9 de serie en pantallas grandes de pocos puntos; «hazlo todo más
    // pequeño / más grande / tamaño normal») y lo manda al conectar y al cambiar ({"tipo": "tamano", "factor"}). Lo
    // usan también el panel, el modo agente y el inicio. Sin escala fraccionaria: las letras van en px enteros.
    property real tam: 1
    function px(n) { return Math.max(13, Math.round(n)) }   // ninguna letra por debajo de 13 px (auditoría 22/11)
    readonly property real e: (Screen.height > 0 ? Math.max(0.71, Math.min(1, Screen.height / 1080)) : 1) * tam   // escala del kit
    readonly property real f: puente.ligero ? 0.6 : 1                                                     // duraciones
    // JC 24/11: la barra, la hoja y los pasos son del mismo vidrio que el panel, el modo agente, el dock y la barra de
    // arriba (Vidrio.qml, al nivel de lectura: 66 %; antes 72–80 % gris). Sin desenfoque de KWin, más opaco (93 %).
    readonly property bool vidrio: typeof puente.desenfoque === "boolean" ? puente.desenfoque : !puente.ligero
    // Maqueta 14/11: la barra rápida mide 620 px a 1366 de ancho y 720 a 1920 (en medio, a proporción). Letra de
    // lectura según el alto lógico de la pantalla (JC 20/11: «todo se ve muy grande»): 14 px a 768, 16 a 1080
    readonly property int anchoRapida: Math.round(Math.max(560, Math.min(760, 620 + ((Screen.width > 0 ? Screen.width : 1366) - 1366) * 0.18)) * tam)
    readonly property int letra: px(Math.max(14, Math.min(17, 14 + ((Screen.height > 0 ? Screen.height : 768) - 768) * 2 / 312)) * tam)
    // La esfera del dock (JC 23/11: una sola esfera): la barra nace de ella y se recoge en ella, en su sitio y a su tamaño.
    // Mismas cuentas que v3/dock/qml/Dock.qml (el icono según el alto de la pantalla y el tamaño de todo; la esfera,
    // siempre en el centro) y que el inicio de Plasma (lnf/…/splash/Splash.qml). Ambas ventanas van pegadas abajo.
    readonly property real dockBase: Math.round(Math.max(36, Math.min(60, 40 + ((Screen.height > 0 ? Screen.height : 768) - 768) * 8 / 312)) * tam)
    readonly property real dockCentro: Math.round(dockBase * 0.12) + Math.round(dockBase * 0.18) + dockBase / 2   // desde abajo
    // JC 24/11: con la barra abierta, un clic en cualquier parte fuera de ella la cierra (y solo la cierra, como un menú
    // del Mac), esté escuchando, pensando o no. En Wayland no hay forma de oír un clic fuera de la propia superficie:
    // la ventana mide toda la pantalla (pegada abajo y centrada, la barra queda donde estaba) y, mientras está abierta,
    // recibe los clics de toda ella (calcZonas); un fondo invisible los recoge (clicFondo). Cerrada no tiene superficie
    // (0 fotogramas) y al recogerse vuelve a no recibir nada. Antes: 620 + 120 px de ancho y el 75 % del alto.
    width: Screen.width > 0 ? Screen.width : anchoRapida + Math.round(120 * e)
    height: Screen.height > 0 ? Screen.height : Math.round(Math.max(720 * e, 576))
    color: "transparent"
    visible: false
    flags: Qt.FramelessWindowHint
    title: "Markai"

    signal cerrada()

    // ── estado ──
    property string estado: "reposo"          // el del núcleo
    property bool abierta: false
    // Revisión 25/11 (robo del teclado): abierta por el sistema (un aviso, la alarma, un cambio de estado, el micro que
    // abre el núcleo para un «sí»), la barra no le quita el teclado ni el foco a nadie y solo recibe clics en la barra,
    // la hoja y los pasos: la persona sigue escribiendo en lo suyo (aunque sea una contraseña). Se cierra con su ✕, sola,
    // o con Esc / un clic fuera después de tocarla. Si la persona la toca (o la llama: Super, la esfera, «Markai»), pasa
    // a ser suya: teclado y clics de toda la pantalla, como siempre.
    property bool deAviso: false
    property bool salioComoAviso: false       // su ✕ se queda hasta cerrarla (si se fuera al tocarla, el clic se perdería)
    property bool tecladoDado: false          // para el registro de pruebas: si la barra tiene pedido el teclado
    property string motivoQml: ""             // por qué la abre lo que llama a mostrarPor() (el programa viejo no lo dice)
    property double avisoEn: 0                // cuándo llegó, con la barra cerrada, algo del núcleo que la abre solo
    property double avisoAbiertaEn: 0         // cuándo salió como aviso (ver activaCambia)
    property bool vozDeLaPersona: false       // el micro lo abrió la persona (su botón, la esfera, «Markai»), no el núcleo
    property bool descartandoVoz: false       // la cerró mientras escuchaba: lo que aún llegue de esa voz no cuenta
    property bool micPedido: false            // pulsado el micro; esperando a que el núcleo diga «escucho»
    property bool escuchaSola: false          // el micro lo abrió tocar la esfera (JC 20/11): si no hablas, se apaga sin aviso
    property real nivelVoz: 0                 // lo fuerte que se oye (voz.nivel del oído, 0–1): la barrita y la esfera
    property int pasoVoz: 0                   // cuenta los voz.nivel: mueve el dibujo de las ondas (sin animación propia)
    property bool pasandoATexto: false        // calló: el oído pasa la voz a texto (oido.procesando → parcial/nada)
    property bool hayOido: false              // Markai OS 1 es escrito (JC, 04/11): sin oído no hay botón del micro
    // JC 30/11: el modo conversación (v3/nucleo/conversacion.py): el micro se reabre solo tras cada respuesta. Mientras
    // dura, la píldora fija «En conversación · ✕» (su ✕ lo termina); su punto se enciende cuando el micro está abierto.
    property bool enConversacion: false
    property bool hechoFlash: false
    property string ultimaFrase: ""
    property bool tuvoResultado: false
    // Tercera revisión 28/11 (A1): con un código de la terminal a la vista, el campo donde se escribe no se expone a la
    // accesibilidad (otro programa de la sesión leería lo que se teclea)
    property bool codigoALaVista: false
    property double abiertaEn: 0
    property int pendientes: 0                // preguntas (y contraseñas) sin contestar
    property double cerradaEn: 0              // al volver tras 10 min, conversación nueva
    readonly property int guardadas: 16       // lo más viejo se olvida (la barra es una conversación, no un archivo)
    property bool esperaClave: false          // hay una tarjeta «clave» abierta: la barra no acepta pedidos
    property bool mostrarPasos: false
    property string avisoCampo: ""            // texto de ayuda temporal en el campo («No te oí»)
    property var pedidoEnEspera: null
    readonly property bool escuchando: estado === "escucho"
    readonly property bool trabajando: estado === "pienso" || estado === "trabajo"
    // JC 03/12 (2912g): tras «instala Microsoft Teams» siguió buscando en la web y nada lo decía: creyó que se había
    // parado. Mientras haya un pedido en marcha (delante o de fondo), la barra, su hoja, el panel y el modo agente lo
    // dicen con «Trabajando» (Trabajando.qml), hasta que acaba.
    readonly property bool ocupada: trabajando || trabajosFondo.length > 0
    readonly property string textoTrabajando: trabajando ? T.t("Trabajando en ello…")
        : trabajosFondo.length === 1 ? T.t("Sigo de fondo con «") + trabajosFondo[0].titulo + T.t("»")
        : trabajosFondo.length > 1 ? T.t("Sigo de fondo con ") + trabajosFondo.length + T.t(" cosas")
        : ""
    // JC 14/11: en la barra, solo el último turno (lo que pediste y lo que contestó), pero entero (maqueta 14/11); la
    // conversación completa, en el panel y en el modo agente. Lo que espera una decisión se ve siempre (fijo abajo).
    property int desde: 0
    property int turnos: 0                    // cuántos pedidos hay en la conversación (más de uno: «Seguir en el panel»)
    function calcDesde() {
        let d = 0, n = 0
        for (let i = tarjetas.count - 1; i >= 0; i--) {
            if (tarjetas.get(i).clase !== "yo") continue
            if (n === 0) d = i
            n++
        }
        desde = d
        turnos = n
        calcSigue()
    }
    // JC 19/11: «Seguir en el panel» no salía siempre (solo con más de un pedido o si la hoja ya no cabía). También
    // cuando la respuesta es larga o la conversación sigue (contestó con una pregunta suya, sin botones de sí/no).
    property bool sigueConversacion: false
    function calcSigue() {
        let letras = 0, pregunta = false
        for (let i = desde; i < tarjetas.count; i++) {
            const t = tarjetas.get(i)
            if (t.clase === "yo" || t.clase === "pasos") continue
            const texto = (t.texto || "").trim()
            letras += texto.length
            if (t.clase === "lista") letras += 60 * JSON.parse(t.detalleJ || "[]").length
            pregunta = (t.clase === "respuesta" || t.clase === "no_entendi" || t.clase === "aviso") && texto.endsWith("?")
        }
        sigueConversacion = letras > 260 || pregunta
    }
    readonly property string fuente: "Schibsted Grotesk"
    // la esfera de cada superficie, con el mismo estado
    readonly property string estadoEsfera: hechoFlash ? "fatto"
        : ({ escucho: "ascolta", pienso: "pensa", trabajo: "lavora", hablo: "parla", permiso: "permesso" })[estado] ?? "riposo"
    // Con qué IA se habla (cabecera del modo agente). El núcleo puede mandarlo en «listo» como «ia» (p. ej. «Claude
    // (tu llave)»); si no lo manda, se dice solo si es la nube o la del equipo.
    property string nombreIA: ""
    // Lo que va haciendo en este turno (todas las líneas, para «Haciendo ahora» del modo agente) y su tarjeta «pasos»
    property var pasosTurno: []
    property string pasosId: ""
    // «Lo que creó»: archivos que el núcleo dice que hizo ({"tipo": "creado", "ruta", "nombre"}); si no llegan, nada
    property var creados: []
    property var trozos: ({})                 // lo que llegó palabra a palabra y aún no se ha pintado
    Timer {
        id: pintarTrozos
        interval: 100
        onTriggered: {
            for (const id in v.trozos) {
                const i = buscar(id)
                if (i >= 0) tarjetas.setProperty(i, "texto", tarjetas.get(i).texto + v.trozos[id])
            }
            v.trozos = ({})
            v.calcSigue()   // la respuesta crece palabra a palabra: puede pasar a «larga»
        }
    }
    property string dictandoEn: ""            // modo dictado del núcleo: en qué documento se está escribiendo
    property var trabajosFondo: []            // {id, titulo, paso} de los trabajos que siguen de fondo
    readonly property string avisoDictado: dictandoEn.length ? T.t("Dictando en «") + dictandoEn.split("/").pop()
                                                               + T.t("». Di «fin del dictado» para terminar") : ""
    property bool dictando: false             // hay texto dictado a medias en los campos
    property bool dictadoNube: false          // lo dictado se pasó a texto en la nube (oido.parcial «por_nube»): marca ☁
    // Texto para el campo de la superficie que esté a la vista (dictado a medias, «Corregir»): lo oyen el panel y el
    // modo agente; la barra usa su propio campo
    signal alCampo(string texto)

    ListModel { id: tarjetas }   // tid, clase, texto, detalleJ (JSON), botonesJ (JSON), progreso, respondida, red, nota, qrJ, sobre
    ListModel { id: pasos }      // texto (los tres últimos, para la caja de pasos de la barra)

    // ── mensajes del núcleo ──
    Connections {
        target: puente
        function onMensaje(m) { v.recibir(m) }
        // El programa nuevo dice por qué se abre; el de la ISO de antes no (ver queMotivo)
        function onPideAbrir(motivo) { v.pideAbrir(v.queMotivo(motivo)) }
        function onPideEscuchar() { v.tocada(); v.escucharSola() }   // la esfera del dock: la persona
        function onPideCerrar() {
            if (!v.abierta) return
            // Super o la esfera con un aviso a la vista: la persona la toca; pasa a ser suya (otra vez: se cierra)
            if (v.deAviso && !puente.agenteAbierto && !puente.panelAbierto && !puente.appsAbierta) { v.tocada(); return }
            v.haciaAgente = puente.agenteAbierto || puente.panelAbierto
            // al modo agente, al panel o a las aplicaciones: nada se da por contestado (abrir aplicaciones no es decidir)
            v.cerrar(puente.agenteAbierto ? "agente" : puente.panelAbierto ? "panel" : puente.appsAbierta ? "apps" : "mando")
        }
        // el núcleo sabe si está en el modo agente o con el panel abierto (también para lo que se dice por voz)
        function onAgenteCambia() { v.enviarModo() }
        function onConectadoChanged() {
            if (!puente.conectado) { v.modoEnviado = ""; return }
            if (puente.agenteAbierto || puente.panelAbierto) v.enviarModo()
            if (v.pedidoEnEspera) {
                puente.enviar(v.pedidoEnEspera)
                v.pedidoEnEspera = null
            }
        }
    }

    // {"tipo": "modo", "agente": bool, "panel": bool}; solo cuando cambia (agenteCambia salta también con el inicio)
    property string modoEnviado: ""
    function enviarModo() {
        const m = { tipo: "modo", agente: puente.agenteAbierto, panel: puente.panelAbierto }
        const k = JSON.stringify(m)
        if (k === modoEnviado) return
        modoEnviado = k
        puente.enviar(m)
    }

    function recibir(m) {
        switch (m.tipo) {
        case "listo":
            hayOido = !!(m.partes && m.partes.oido)
            nombreIA = typeof m.ia === "string" && m.ia.length ? m.ia
                     : m.partes && m.partes.nube ? T.t("la IA en la nube") : m.partes && m.partes.local ? T.t("la IA del equipo") : ""
            break
        case "tamano": {   // JC 22/11: el tamaño de todo (v3/nucleo/tamano.py)
            const f = Number(m.factor)
            if (f >= 0.85 && f <= 1.15) tam = f
            break
        }
        case "estado":
            estado = m.estado
            micPedido = false
            // JC 03/12 (2912g): tras «abre Claude» (usa: la barra se recoge para que veas la app) el «hablo» que sigue
            // la volvía a abrir como aviso, que no oye los clics de fuera: solo se iba con ✕. Con una ventana que abrió
            // para ti en este turno, un cambio de estado no la saca (lo que espera un «sí» sí: «permiso» y su tarjeta).
            if (m.estado === "reposo") terminarPasos()
            else if (!(dejoVentana && m.estado !== "permiso")) mostrarPor("estado")
            if (m.estado === "trabajo" || m.estado === "pienso") mostrarPasos = pasos.count > 0
            break
        case "conversacion":   // JC 30/11: {"tipo": "conversacion", "activa": bool}
            enConversacion = m.activa === true
            break
        case "oido.despierto":
            // «persona»: lo abrió ella (su micro, la esfera, «Markai»); si no, es el núcleo que abre el micro para un «sí»
            vozDeLaPersona = m.persona === true || micPedido
            descartandoVoz = false
            mostrarPor(vozDeLaPersona ? "oido" : "voz")
            pasandoATexto = false
            break
        case "voz.nivel":   // Asus 10/11: sin nada que se moviera no se sabía si oía
            nivelVoz = escuchando || micPedido || estado === "hablo" ? Math.max(0, Math.min(1, m.nivel || 0)) : 0   // al hablar: la voz del agente (la esfera la sigue)
            pasoVoz = (pasoVoz + 1) % 1000
            break
        case "oido.procesando":
            nivelVoz = 0
            if (!descartandoVoz) pasandoATexto = true
            break
        case "oido.parcial":
        case "dictado.parcial":   // el dictado por la nube, si lo manda con este nombre (tolerante: si no llega, nada)
            pasandoATexto = false
            // revisión 25/11: la cerró mientras escuchaba (Esc o un clic fuera): lo oído no vuelve a abrirla ni se pide
            if (descartandoVoz) break
            escuchaSola = false   // entendió algo: desde aquí, como el micro pulsado
            if (!abierta) mostrarPor(vozDeLaPersona ? "oido" : "voz")
            campo.text = m.texto || ""
            campo.cursorPosition = campo.text.length
            dictando = true
            dictadoNube = m.por_nube === true   // sin el dato (oído de antes), sin marca
            alCampo(m.texto || "")   // en el panel y en el modo agente se ve lo que va entendiendo
            break
        case "oido.nada":
            micPedido = false
            pasandoATexto = false
            nivelVoz = 0
            if (descartandoVoz) { descartandoVoz = false; escuchaSola = false; break }   // la cerró ella: sin «No te oí»
            // JC 30/11: una vuelta callada del modo conversación no es un fallo: sin «No te oí» (salvo un aviso de verdad)
            if (m.conversacion === true && !(typeof m.aviso === "string" && m.aviso.length)) { escuchaSola = false; break }
            // JC 22/11: sin internet o sin dictado no es «no te oí»: el núcleo manda el aviso de verdad (es.json)
            if (typeof m.aviso === "string" && m.aviso.length) { escuchaSola = false; avisoCampo = m.aviso; avisoTimer.restart(); break }
            if (m.motivo === "solo_equipo") {   // la persona pidió dictado solo en el equipo y aún no está (5c79572)
                escuchaSola = false
                avisoCampo = T.t("El dictado sin internet aún no está listo en este equipo")
                avisoTimer.restart()
                break
            }
            if (escuchaSola) { escuchaSola = false; break }   // tocó la esfera y no dijo nada: el micro se apaga sin más
            avisoCampo = T.t("No te oí. Prueba otra vez o escribe.")
            avisoTimer.restart()
            break
        case "protector":   // el protector de pantalla (JC 20/11; v3/nucleo/reposo.py): muestra / quieto / quita
            if (m.accion === "muestra" && !protectorCual.length) {
                protectorFondo = typeof m.fondo === "string" ? m.fondo : ""
                protectorCual = typeof m.cual === "string" && /^[A-Z][A-Za-z]{1,30}$/.test(m.cual) ? m.cual : "Esfera"
            } else if (m.accion === "quieto") {   // Plasma apagó la pantalla: que no se anime sin que nadie mire
                if (cargaReposo.item) cargaReposo.item.quieto()
            } else if (m.accion === "quita") {
                protectorCual = ""
            }
            break
        case "protector.ajustes":   // JC 02/12: la ventana «Protector de pantalla» de Preferencias (ProtectoresAjustes.qml)
            if (m.abre === true) { protectoresDatos = m; protectoresAbierta = true; if (cargaProtectores.item) cargaProtectores.item.mostrar() }
            else if (protectoresAbierta) protectoresDatos = m   // un cambio por voz con la ventana a la vista
            break
        case "eco":
            ultimaFrase = m.texto || ""
            // La burbuja «yo» nace del eco, que el núcleo ya manda enmascarado («•••») si era una clave y no manda si
            // era la contraseña del wifi (auditoría 11/11: antes salía de lo escrito y la contraseña quedaba a la vista)
            if (!vuelo.yaVolo) { volar(ultimaFrase); nuevoTurno(ultimaFrase) }   // pedido por voz
            else if (!clave_o_vacio(ultimaFrase)) ponerTarjeta({ id: "yo" + Date.now(), clase: "yo", texto: ultimaFrase })
            vuelo.yaVolo = false
            campo.text = ""
            if (dictando) { dictando = false; alCampo("") }
            break
        case "paso":
            // el latido («Sigo con ello…») no se apila: una línea repetida tres veces parecía atascado (06/11)
            if (pasos.count && pasos.get(pasos.count - 1).texto === (m.texto || "")) break
            pasos.append({ texto: m.texto || "" })
            while (pasos.count > 3) pasos.remove(0)
            mostrarPasos = true
            anotarPaso(m.texto || "")
            break
        case "modo_dictado":
            dictandoEn = m.activo ? String(m.archivo || T.t("un documento")) : ""
            break
        case "trabajo": {   // varios trabajos a la vez: los de fondo se ven en el panel y en el modo agente
            const id = String(m.id || "")
            if (!id.length) break
            const resto = trabajosFondo.filter(x => x.id !== id)
            if (m.estado === "en_marcha") {
                const pasosT = Array.isArray(m.pasos) ? m.pasos : []
                resto.push({ id: id, titulo: String(m.titulo || T.t("Un trabajo")), paso: String(pasosT.length ? pasosT[pasosT.length - 1] : "") })
            }
            trabajosFondo = resto.slice(-3)
            break
        }
        case "creado": {   // un archivo que hizo para la persona (tolerante: si el núcleo no lo manda, no sale nada)
            const ruta = String(m.ruta || "")
            if (!ruta.length) break
            const lista = creados.filter(c => c.ruta !== ruta)
            lista.push({ ruta: ruta, nombre: String(m.nombre || ruta.split("/").pop()) })
            creados = lista.slice(-6)
            break
        }
        case "tarjeta":
            if (m.id in trozos) {   // la tarjeta completa manda: lo que quedaba por pintar ya va dentro
                const r = Object.assign({}, trozos); delete r[m.id]; trozos = r
            }
            ponerTarjeta(m)
            break
        case "trozo": {   // palabra a palabra: se juntan y se pintan cada 100 ms (cada trozo rehacía la tarjeta entera)
            if (buscar(m.id) < 0) ponerTarjeta({ id: m.id, clase: "respuesta", texto: "" })
            trozos[m.id] = (trozos[m.id] || "") + (m.texto || "")
            if (!pintarTrozos.running) pintarTrozos.start()
            mostrarPasos = false
            break
        }
        case "guia":   // JC 26/11: la bienvenida (5 pasos) o la guía (los temas); v3/nucleo/bienvenida.py
            if (m.abre === "bienvenida" || m.abre === "guia") abrirGuia(m.abre, m)
            break
        case "usa":   // el agente se pone a trabajar en una app: la barra le deja sitio (JC, 07/11, video del dock)
            // la guía se aparta; la bienvenida avisa (y se cierra si es una ventana del sistema que pide contraseña)
            if (guiaVisible && cargaGuia.item) cargaGuia.item.abrioVentana(String(m.app || ""))
            dejoVentana = true
            if (abierta && !hayPregunta() && !puente.prueba) cerrar("usa")
            // en el modo agente, lo que abre para ti (YouTube, el correo) queda debajo: se sale para que lo veas
            if (puente.agenteAbierto && !hayPregunta() && !puente.prueba) puente.agente(false)
            break
        case "prueba.pulsar":          // solo pruebas automáticas: pulsa un botón de una tarjeta
            if (puente.prueba) toque(m.id, m.accion, m.fila ?? -1)
            break
        case "prueba.clave":           // solo pruebas: escribe en el campo de la contraseña y pulsa Intro
            if (puente.prueba) convBarra.probarClave(m.id, m.texto)
            break
        case "prueba.foto": {          // solo pruebas: foto de la barra, el panel, el modo agente o el inicio para JC
            if (!puente.prueba) break
            const w = m.ventana === "agente" ? cargaAgente.item : m.ventana === "apps" || m.ventana === "inicio" ? cargaApps.item
                    : m.ventana === "panel" ? cargaPanel.item : m.ventana === "guia" ? cargaGuia.item : v
            if (w && m.ventana === "guia" && typeof m.fondo === "string") w.fondoPrueba = m.fondo   // el escritorio detrás
            if (w) w.contentItem.grabToImage(r => { r.saveToFile(m.ruta); puente.log("foto " + m.ruta) })
            break
        }
        case "prueba.fuera":           // solo pruebas: un clic fuera («teclado»: pierde el foco; si no, KWin activa otra)
            if (puente.prueba) fuera(m.por === "teclado" ? "sin teclado" : "otra ventana")
            break
        case "prueba.clic":            // solo pruebas: un clic en ese punto de la ventana (como la máscara y el fondo invisible)
        case "prueba.clicReal": {      // solo pruebas: el mismo clic, de verdad (ratón: PruebaRaton.qml), si hay QtTest
            if (!puente.prueba) break
            const p = m.donde === "barra" ? barraFinal.mapToItem(null, barraFinal.width / 2, barraFinal.height / 2)
                    : m.donde === "hoja" ? hoja.mapToItem(null, hoja.width / 2, 4)
                    : m.donde === "panel" ? (botonPanel.visible ? botonPanel : botonPanelBarra).mapToItem(null, 8, 8)
                    : m.donde === "cerrar" ? botonCerrar.mapToItem(null, botonCerrar.width / 2, botonCerrar.height / 2)
                    : { x: m.x ?? 0, y: m.y ?? 0 }
            if (!enZonas(p.x, p.y)) break   // fuera de sus zonas, KWin se lo da a la ventana de debajo: no llega
            if (m.tipo === "prueba.clicReal" && cargaRaton.item) cargaRaton.item.clic(v.contentItem, p.x, p.y)
            else if (m.tipo === "prueba.clicReal") puente.log("sin QtTest: no hay clic de verdad")
            else { if (deAviso) tocada(); clicFondo(p.x, p.y) }
            break
        }
        case "prueba.activa":          // solo pruebas: KWin le da el teclado (la persona hizo clic en ella)
            if (puente.prueba) alActivarse()
            break
        case "prueba.sinLatido":       // solo pruebas: la interfaz deja de latir (como si se colgara)
            if (puente.prueba) latido.running = false
            break
        case "prueba.cuelga": {        // solo pruebas: la interfaz se cuelga del todo esos milisegundos
            if (!puente.prueba) break
            const fin = Date.now() + (m.ms ?? 1000)
            while (Date.now() < fin) {}
            break
        }
        case "prueba.tecla":           // solo pruebas: una tecla de verdad a la ventana (Esc), si el programa lo permite
            if (puente.prueba && typeof puente.pruebaTecla === "function") puente.pruebaTecla(m.tecla === "esc" ? Qt.Key_Escape : 0)
            break
        case "prueba.foco":            // solo pruebas: el foco en un botón de la última tarjeta (como con Tab)
            if (puente.prueba) { const it = campo.nextItemInFocusChain(true); if (it && it !== campo) it.forceActiveFocus() }
            break
        case "prueba.abiertaHace":     // solo pruebas: hace cuánto se abrió (para no esperar el segundo y medio)
            if (puente.prueba) abiertaEn = Date.now() - (m.ms ?? 0)
            break
        case "prueba.esfera":          // solo pruebas: como tocar la esfera del dock
            if (puente.prueba) puente.Esfera()
            break
        case "prueba.panel":           // solo pruebas: abre o cierra el panel lateral
            if (puente.prueba) puente.panel(!!m.abrir)
            break
        case "prueba.agente":          // solo pruebas: abre o cierra el modo agente
            if (puente.prueba) puente.agente(!!m.abrir)
            break
        case "prueba.apps":            // solo pruebas: abre o cierra las aplicaciones (y filtra)
            if (puente.prueba) { puente.apps(!!m.abrir); if (m.filtro && cargaApps.item) cargaApps.item.filtro = m.filtro }
            break
        case "prueba.escribir":
            if (puente.prueba) { campo.text = m.texto; enviarPedido() }
            break
        case "prueba.guia": {          // solo pruebas: la bienvenida pasa de paso, toca una frase o se cierra (Esc)
            const g = cargaGuia.item
            if (!puente.prueba || !g) break
            if (m.accion === "paso") g.irA(m.n ?? 0)
            else if (m.accion === "siguiente") g.siguiente()
            else if (m.accion === "frase") g.tocarFrase(String(m.texto || ""))
            else if (m.accion === "salir") g.salir()
            else if (m.accion === "medir") puente.log("guia medida " + JSON.stringify(g.medida()))
            break
        }
        }
        actividad()
        if (puente.prueba) puente.log("ui " + JSON.stringify({ tipo: m.tipo, estado: estado, abierta: abierta, tarjetas: tarjetas.count,
                                                              pasos: pasos.count, pendientes: pendientes, campo: campo.text,
                                                              notas: notas(), clave: esperaClave, aviso: avisoCampo,
                                                              mic: micPedido, zonas: zonasDadas,
                                                              foco: campo.activeFocus ? "campo" : "otro",
                                                              modo: deAviso ? "aviso" : "persona", teclado: tecladoDado,
                                                              descarta: descartandoVoz, escucha: pasandoATexto,
                                                              botonPanel: botonPanel.visible,
                                                              seguirPanel: botonPanel.visible || botonPanelBarra.visible,
                                                              cerrarBoton: botonCerrar.visible, nube: marcaNube.visible,
                                                              guia: guiaModo, guiaPaso: cargaGuia.item ? cargaGuia.item.paso : -1,
                                                              pieSolapa: avisoCerrar.x + avisoCerrar.implicitWidth > botonPanel.x }))
    }

    function notas() {   // solo para el registro de pruebas: cuántas tarjetas llevan nota
        let n = 0
        for (let i = 0; i < tarjetas.count; i++) if (tarjetas.get(i).nota) n++
        return n
    }

    function buscar(tid) {
        for (let i = 0; i < tarjetas.count; i++) if (tarjetas.get(i).tid === tid) return i
        return -1
    }

    function ponerTarjeta(m) {
        const fila = { tid: m.id || ("local" + Date.now()), clase: m.clase || "respuesta", texto: m.texto || "",
                       detalleJ: JSON.stringify(m.detalle || []), botonesJ: JSON.stringify(m.botones || []),
                       progreso: m.progreso ?? -1, respondida: false, red: m.red || "", nota: m.nota || "", maxFilas: m.max || 5,
                       qrJ: JSON.stringify(Array.isArray(m.qr) ? m.qr : []),   // JC 25/11: el QR de KDE Connect
                       // JC 03/12: la respuesta de un pedido de antes (pasó a fondo al pedir otra cosa): «Sobre: …»
                       sobre: typeof m.sobre === "string" ? m.sobre.slice(0, 120) : "" }
        if (fila.clase === "alarma" && guiaVisible) cerrarGuia()   // lo que suena manda (JC 26/11)
        const i = buscar(fila.tid)
        if (fila.clase === "pregunta" || (i >= 0 && tarjetas.get(i).clase === "pregunta"))
            codigoALaVista = fila.clase === "pregunta" && /\b[DFHJKMNPRTX][1-9][0-9]{2}\b/.test(fila.texto)
        // la misma tarjeta «clave» vuelve tras enviar la contraseña = no valía
        if (i >= 0 && fila.clase === "clave" && tarjetas.get(i).clase === "clave" && tarjetas.get(i).respondida)
            fila.nota = T.t("Esa contraseña no vale. Prueba otra vez.")
        if (i >= 0) tarjetas.set(i, fila)
        else tarjetas.append(fila)
        if (["respuesta", "hecho", "lista", "no_entendi"].indexOf(fila.clase) >= 0) { tuvoResultado = true; mostrarPasos = false }
        if (fila.clase === "pregunta" || fila.clase === "clave") mostrarPasos = false   // lo que toca ahora es decidir
        if (fila.clase === "hecho") { hechoFlash = true; hechoTimer.restart() }
        recalcular()
        if (["respuesta", "hecho", "lista", "no_entendi", "pregunta"].indexOf(fila.clase) >= 0) terminarPasos()
        // Cerrada (la persona está en otra ventana): solo vuelve para lo que hay que leer o decidir. Lo «hecho» ya
        // se ve en la pantalla (YouTube sonando, el volumen) y el progreso lo cuenta la esfera (JC, 07/11: estorba).
        // Con el panel abierto, la barra no sale (lo decide puente.mostrar): todo se ve en el panel.
        const tapa = dejoVentana && ["respuesta", "lista", "aviso", "no_entendi"].indexOf(fila.clase) >= 0
        if (!abierta) avisoEn = Date.now()   // por si el núcleo además la abre por D-Bus (programa viejo: sin motivo)
        if (!abierta && ["progreso", "hecho", "pasos"].indexOf(fila.clase) < 0 && !tapa) mostrarPor("tarjeta")
    }

    // Los pasos del turno también quedan en la conversación: una tarjeta «pasos» (mono, ✓/●) que se pliega al terminar
    function anotarPaso(texto) {
        if (!texto.length) return
        const lista = pasosTurno.slice()
        if (lista.length && lista[lista.length - 1] === texto) return
        lista.push(texto)
        pasosTurno = lista.slice(-12)
        if (!pasosId.length) pasosId = "pasos" + Date.now()
        const i = buscar(pasosId)
        if (i >= 0) {
            tarjetas.setProperty(i, "detalleJ", JSON.stringify(pasosTurno))
            tarjetas.setProperty(i, "respondida", false)
        } else {
            ponerTarjeta({ id: pasosId, clase: "pasos", texto: "", detalle: pasosTurno })
        }
    }
    function terminarPasos() {
        const i = pasosId.length ? buscar(pasosId) : -1
        if (i >= 0 && !tarjetas.get(i).respondida) tarjetas.setProperty(i, "respondida", true)
    }

    function hayPregunta() {
        for (let i = 0; i < tarjetas.count; i++)
            if ((tarjetas.get(i).clase === "pregunta" || tarjetas.get(i).clase === "alarma") && !tarjetas.get(i).respondida) return true
        return false
    }

    function recalcular() {
        calcDesde()
        let n = 0, c = false, h = false
        for (let i = 0; i < tarjetas.count; i++) {
            const t = tarjetas.get(i)
            const espera = (t.clase === "pregunta" || t.clase === "clave" || t.clase === "alarma") && !t.respondida
            if (espera) n++
            if (t.clase === "clave" && !t.respondida) c = true
            if (espera || (i >= desde && t.clase !== "pasos")) h = true
        }
        pendientes = n
        esperaClave = c
        hayHoja = h
        Qt.callLater(calcZonas)
    }
    // ¿Hay algo que enseñar encima de la barra? (sale del modelo, no de los altos: oculta, la hoja mide 0)
    property bool hayHoja: false

    // ── lo que hace la persona ──
    // Solo la llaman los botones de las tarjetas (un clic de verdad) y, en pruebas, «prueba.pulsar».
    // Ni Intro ni un «sí» escrito confirman nada: «toque si» del botón autoriza incluso quitar lo del sistema.
    function toque(tid, accion, fila) {
        const i = buscar(tid)
        const msg = { tipo: "toque", accion: accion, id: tid }
        if (accion === "abrir" && fila >= 0) msg.fila = fila   // qué fila de una lista se pulsó
        if (accion === "corregir") {
            campo.text = ultimaFrase
            campo.forceActiveFocus()
            campo.selectAll()
            alCampo(ultimaFrase)   // en el panel o en el modo agente, a su campo
            if (i >= 0) tarjetas.remove(i)
        } else if (i >= 0 && accion !== "abrir") {
            tarjetas.setProperty(i, "respondida", true)
        }
        puente.enviar(msg)
        recalcular()
        actividad()
    }

    // Contraseña del wifi: sale solo por aquí, directa al núcleo. No va al campo, ni al eco, ni al registro,
    // ni se guarda: el campo de la tarjeta se destruye al marcarla respondida.
    function enviarClave(tid, red, texto) {
        const i = buscar(tid)
        if (i < 0) return
        if (!puente.conectado) {
            tarjetas.setProperty(i, "nota", T.t("Dame un momento, estoy terminando de arrancar."))
            return
        }
        if (red.startsWith("ia:")) puente.enviar({ tipo: "clave_ia", proveedor: red.slice(3), clave: texto })
        else puente.enviar({ tipo: "clave_wifi", red: red, clave: texto })
        tarjetas.setProperty(i, "nota", "")
        tarjetas.setProperty(i, "respondida", true)
        recalcular()
        actividad()
    }

    // ¿Pegó en el campo de abajo lo que iba en la tarjeta de la clave? (una clave de IA o una contraseña de
    // aplicación «abcd efgh ijkl mnop»). Entonces va a su tarjeta, nunca como pedido.
    function pareceClave(texto, red) {
        // Una tarjeta de wifi: una sola «palabra» de 8 a 63 es su contraseña; nunca sale como pedido (ni a la IA
        // ni al historial). Revisión 08/11: al quitar el bloqueo del campo, se iba como un pedido normal.
        if (!red.startsWith("ia:")) return /^\S{8,63}$/.test(texto) && /[0-9]|[^\wáéíóúñü]|[A-Z]/.test(texto)  // «cancelar» sigue siendo un pedido
        if (red === "ia:correo") return /^([A-Za-z]{4} ?){4}$/.test(texto) || /^[A-Za-z0-9]{16}$/.test(texto)
        return red.startsWith("ia:") && /^[A-Za-z0-9_\-.:]{16,300}$/.test(texto) && /[0-9]/.test(texto)
    }

    function enviarPedido() { enviarTexto(campo.text, "") }

    // Un pedido escrito, venga de donde venga (la barra, el panel, el modo agente, el buscador del inicio). «modo»:
    // "" (la barra y el inicio), "panel" (como la barra) o "agente" (el núcleo charla más y usa la IA más capaz).
    // La contraseña pendiente se mira igual en todos: si lo escrito es la clave, va a su tarjeta y nunca como pedido.
    function enviarTexto(texto, modo, sinClave) {
        texto = (texto || "").trim()
        if (!texto.length) return
        if (esperaClave && !sinClave) {
            // Una contraseña pendiente ya no bloquea la barra (JC, 07/11: «ya no me deja escribir»): si lo escrito
            // es la clave, va a su tarjeta; si es otra cosa, la persona pasó a otra cosa y la tarjeta se va.
            for (let i = tarjetas.count - 1; i >= 0; i--) {
                const t = tarjetas.get(i)
                if (t.clase !== "clave" || t.respondida) continue
                if (pareceClave(texto, t.red)) { campo.text = ""; enviarClave(t.tid, t.red, texto); return }
                tarjetas.remove(i)
            }
            recalcular()
        }
        ultimaFrase = texto
        if (abierta) volar(texto)
        vuelo.yaVolo = true
        nuevoTurno("")   // la burbuja «yo» llega con el eco
        const msg = { tipo: "pedido", texto: texto, origen: "texto" }
        if (modo) msg.modo = modo
        if (puente.conectado) puente.enviar(msg)
        else {
            pedidoEnEspera = msg
            ponerTarjeta({ id: "arranque", clase: "aviso", texto: T.t("Dame un momento, estoy terminando de arrancar.") })
        }
        recalcular()
    }

    // Pedido nuevo: la conversación sigue (JC 11/11: «se responde y se oculta, no hay continuidad»). Se va lo que
    // era de paso (progreso, avisos de arranque) y entra lo que pidió la persona como burbuja «yo».
    function nuevoTurno(texto) {
        dejoVentana = false
        for (let i = tarjetas.count - 1; i >= 0; i--) {
            const t = tarjetas.get(i)
            if (t.clase === "progreso" || t.tid === "arranque") tarjetas.remove(i)
        }
        if (clave_o_vacio(texto)) { /* nada: una clave nunca se muestra */ }
        else ponerTarjeta({ id: "yo" + Date.now(), clase: "yo", texto: texto })
        let sobran = tarjetas.count - guardadas
        for (let i = 0; i < tarjetas.count && sobran > 0; ) {
            const t = tarjetas.get(i)
            if ((t.clase === "pregunta" || t.clase === "clave" || t.clase === "alarma") && !t.respondida) { i++; continue }
            tarjetas.remove(i); sobran--
        }
        pasos.clear()
        mostrarPasos = false
        tuvoResultado = false
        campo.text = ""
        terminarPasos()
        pasosTurno = []
        pasosId = ""
    }
    function clave_o_vacio(texto) { return !texto.length || texto === "•••" }

    // Conversación nueva (salvo lo que espera una decisión): al volver tras un buen rato.
    function mesaLimpia() {
        for (let i = tarjetas.count - 1; i >= 0; i--) {
            const t = tarjetas.get(i)
            if (!((t.clase === "pregunta" || t.clase === "clave" || t.clase === "alarma") && !t.respondida)) tarjetas.remove(i)
        }
        pasos.clear()
        mostrarPasos = false
        tuvoResultado = false
        campo.text = ""
        pasosTurno = []
        pasosId = ""
        creados = []
    }

    // «Nueva»: conversación limpia aquí y en el núcleo (que olvida de qué se hablaba)
    function nueva() {
        mesaLimpia()
        puente.enviar({ tipo: "toque", accion: "nueva", id: "" })
        recalcular()
        campo.forceActiveFocus()
    }

    // «Seguir en el panel →»: la barra se recoge y el panel abre con toda la conversación (puente.panel la recoge)
    function alPanel() { puente.panel(true) }

    // un pedido escrito en el modo agente o en el panel: la misma conversación
    function pedirDesdeAgente(texto) { enviarTexto(texto, "agente") }
    function pedirDesdePanel(texto) { enviarTexto(texto, "panel") }

    // Se cargan aparte: si una falla, la barra sigue (revisión 14/11)
    readonly property QtObject ventanaApps: cargaApps.item
    readonly property QtObject ventanaAgente: cargaAgente.item
    readonly property QtObject ventanaPanel: cargaPanel.item
    Loader {
        id: cargaApps
        source: "Inicio.qml"
        onLoaded: item.cara = v
        onStatusChanged: if (status === Loader.Error) puente.log("Inicio.qml no cargó")
    }
    Loader {
        id: cargaAgente
        source: "Agente.qml"
        onLoaded: { item.cara = v; item.conversacion = tarjetas; item.pasosM = pasos }
        onStatusChanged: if (status === Loader.Error) puente.log("Agente.qml no cargó")
    }
    Loader {
        id: cargaPanel
        source: "Panel.qml"
        onLoaded: { item.cara = v; item.conversacion = tarjetas }
        onStatusChanged: if (status === Loader.Error) puente.log("Panel.qml no cargó")
    }
    // Solo pruebas: clics de verdad (QtTest). En el producto no se carga; sin el módulo, la prueba lo dice y sigue.
    Loader {
        id: cargaRaton
        active: puente.prueba
        source: "PruebaRaton.qml"
        onStatusChanged: if (status === Loader.Error) puente.log("sin QtTest: no hay clic de verdad")
    }
    // El protector de pantalla (JC 20/11): solo existe mientras se ve (oculto, cero memoria de gráficos y cero cuadros).
    // Primero como capa de Plasma (ReposoCapa.qml); si esa parte de layer-shell-qt no está, ventana normal (Reposo.qml).
    property string protectorCual: ""
    property string protectorFondo: ""
    property bool protectorEnCapa: true
    Loader {
        id: cargaReposo
        active: v.protectorCual.length > 0
        source: v.protectorEnCapa ? "ReposoCapa.qml" : "Reposo.qml"
        onStatusChanged: {
            if (status !== Loader.Error) return
            if (v.protectorEnCapa) { puente.log("protector: sin capa de Plasma en QML; ventana normal"); v.protectorEnCapa = false }
            else { puente.log("Reposo.qml no cargó"); v.protectorCual = "" }
        }
        onLoaded: {
            // sin la capa en QML: la capa desde el programa (que no salga en el dock como ventana normal; JC 28/11)
            if (!v.protectorEnCapa && typeof puente.capaPantallaCompleta === "function"
                    && puente.capaPantallaCompleta(item, "markai-reposo")) item.capa = true
            item.cual = v.protectorCual
            item.fondo = v.protectorFondo
            item.ligero = puente.ligero
            item.quitar.connect(function () { Qt.callLater(function () { v.protectorCual = "" }) })   // fuera de su señal
            item.mostrar()
        }
    }

    // ── «Protector de pantalla» en Preferencias (JC 02/12; ProtectoresAjustes.qml) ──
    // Una ventana normal y pequeña; solo existe mientras está abierta (al cerrarla se descarga: cero memoria).
    property bool protectoresAbierta: false
    property var protectoresDatos: ({})
    Loader {
        id: cargaProtectores
        active: v.protectoresAbierta
        source: "ProtectoresAjustes.qml"
        onStatusChanged: if (status === Loader.Error) { puente.log("protectores: la ventana no cargó"); v.protectoresAbierta = false }
        onLoaded: {
            item.datos = Qt.binding(function () { return v.protectoresDatos })
            item.cerrada.connect(function () { Qt.callLater(function () { v.protectoresAbierta = false }) })
            item.mostrar()
        }
    }

    // ── «Aplicaciones» en Preferencias (JC 03/12; AplicacionesAjustes.qml): desinstalar con el ratón ──
    // Igual que los protectores: solo existe mientras está abierta. Su botón manda {tipo:"apps.quitar"} al núcleo
    property bool aplicacionesAbierta: false
    property var aplicacionesDatos: ({})
    Connections {
        target: puente
        function onMensaje(m) {
            if (m.tipo !== "aplicaciones.ajustes") return
            if (m.abre === true) { v.aplicacionesDatos = m; v.aplicacionesAbierta = true; if (cargaAplicaciones.item) cargaAplicaciones.item.mostrar() }
            else if (v.aplicacionesAbierta) v.aplicacionesDatos = m   // instaló o quitó algo con la ventana a la vista
        }
    }
    Loader {
        id: cargaAplicaciones
        active: v.aplicacionesAbierta
        source: "AplicacionesAjustes.qml"
        onStatusChanged: if (status === Loader.Error) { puente.log("aplicaciones: la ventana no cargó"); v.aplicacionesAbierta = false }
        onLoaded: {
            item.datos = Qt.binding(function () { return v.aplicacionesDatos })
            item.cerrada.connect(function () { Qt.callLater(function () { v.aplicacionesAbierta = false }) })
            item.mostrar()
        }
    }

    // ── la bienvenida y la guía (JC 26/11; Bienvenida.qml) ──
    // Solo existe mientras se ve (oculta, cero memoria de gráficos y cero cuadros). Primero como capa de Plasma
    // (BienvenidaCapa.qml); si esa parte de layer-shell-qt no está, ventana normal a pantalla completa (Bienvenida.qml).
    // Mientras se ve, lo que contesta el núcleo se ve dentro de ella: la barra no sale encima (salvo lo que pide la
    // persona: Super o la esfera la cierran y abren la barra; y una alarma, que la aparta).
    property string guiaModo: ""              // "bienvenida" o "guia" mientras está cargada
    property var guiaDatos: ({})              // lo que mandó el núcleo (textos de es.json, nivel de la IA, la palabra)
    property bool guiaVisible: false          // a la vista (no recogiéndose)
    property bool guiaEnCapa: true
    Loader {
        id: cargaGuia
        active: v.guiaModo.length > 0
        source: v.guiaEnCapa ? "BienvenidaCapa.qml" : "Bienvenida.qml"
        onStatusChanged: {
            if (status !== Loader.Error) return
            if (v.guiaEnCapa) { puente.log("bienvenida: sin capa de Plasma en QML; ventana normal"); v.guiaEnCapa = false }
            else { puente.log("bienvenida: sin ventana"); v.guiaModo = ""; v.guiaVisible = false }
        }
        onLoaded: {
            if (!v.guiaEnCapa && typeof puente.capaPantallaCompleta === "function"
                    && puente.capaPantallaCompleta(item, "markai-bienvenida")) item.capa = true
            item.cara = v
            item.conversacion = tarjetas
            item.cerrada.connect(function () { Qt.callLater(v.guiaRetirada) })
            item.mostrar(v.guiaModo, v.guiaDatos)
        }
    }
    function abrirGuia(modo, datos) {
        guiaDatos = datos || ({})
        guiaVisible = true
        // la barra se recoge: lo que espera una decisión sigue aquí y se ve en la bienvenida
        if (abierta) cerrar("guia")
        if (guiaModo.length && cargaGuia.item) { guiaModo = modo; cargaGuia.item.mostrar(modo, guiaDatos) }
        else guiaModo = modo
    }
    function cerrarGuia() {
        guiaVisible = false
        if (cargaGuia.item) cargaGuia.item.salir()
        else guiaModo = ""
    }
    function guiaRetirada() {
        guiaVisible = false
        guiaModo = ""
    }
    // Lo que abre la barra por D-Bus (Super, la esfera, «Markai», el núcleo): con la bienvenida a la vista, lo de la
    // persona la cierra y abre la barra; lo del sistema no sale encima (y el programa no se queda creyendo que se abrió)
    function pideAbrir(motivo) {
        if (guiaVisible && !deLaPersona(motivo)) {
            puente.cerrando()
            puente.retirar()
            v.cerrada()
            return
        }
        if (guiaVisible) cerrarGuia()
        abrir(motivo)
    }

    function microfono() {
        puente.enviar({ tipo: "escucha", accion: escuchando ? "para" : "empieza" })   // propuesto en el informe
        micPedido = !escuchando
        escuchaSola = false
        if (micPedido) { vozDeLaPersona = true; descartandoVoz = false }
        campo.forceActiveFocus()
    }

    // JC 20/11: tocar la esfera abre el micro de una (el teclado no). Solo si hay oído (sin IA de la nube para el
    // dictado no hay, y entonces no se hace nada) y si está en reposo (hablando se oiría a sí mismo). Si no
    // hablas en ~4,5 s, el oído (con su detector de voz) lo apaga y manda «oido.nada»: aquí se deja estar, sin aviso.
    function escucharSola() {
        if (!hayOido || !puente.conectado || escuchando || micPedido || pasandoATexto || esperaClave || dictando) return
        if (estado !== "reposo") return   // con una pregunta abierta, el núcleo ya abre el micro para el «sí»
        escuchaSola = true
        micPedido = true
        vozDeLaPersona = true
        descartandoVoz = false
        puente.enviar({ tipo: "escucha", accion: "empieza", espera: 4.5 })
        escuchaSolaTimer.restart()
    }
    // red de seguridad: si el oído no contesta, el botón no se queda «escuchando» para siempre
    Timer {
        id: escuchaSolaTimer
        interval: 3000
        onTriggered: if (v.escuchaSola && !v.escuchando && !v.pasandoATexto) { v.micPedido = false; v.escuchaSola = false }
    }

    function actividad() { if (cierreSolo.running) cierreSolo.restart() }

    // ── abrir y cerrar ──
    // Lo que abre la barra desde aquí pasa por mostrarPor: así se sabe el motivo aunque el programa no lo devuelva.
    function mostrarPor(motivo) {
        if (guiaVisible && !deLaPersona(motivo)) return   // JC 26/11: con la bienvenida a la vista, se ve en ella
        if (!abierta && !deLaPersona(motivo)) avisoEn = Date.now()
        motivoQml = motivo
        puente.mostrar(motivo)
        motivoQml = ""
    }
    // El motivo de pideAbrir. Sin él (el programa de la ISO de antes, por D-Bus): la tecla Super y la esfera
    // (Alternar) son de la persona; el núcleo (Mostrar) siempre manda antes por el socket lo que la abre (la tarjeta,
    // el estado u «oido.despierto»), así que un D-Bus justo detrás de eso es suyo. Abierta, se queda como estaba.
    function queMotivo(motivo) {
        if (typeof motivo === "string" && motivo.length) return motivo
        if (motivoQml.length) return motivoQml
        if (abierta) return deAviso ? "aviso" : "persona"
        return Date.now() - avisoEn < 3000 ? "aviso" : "persona"
    }
    function deLaPersona(motivo) { return ["persona", "oido", "inicio"].indexOf(motivo) >= 0 }

    function darTeclado(si) {
        tecladoDado = si
        puente.teclado(si)
    }

    function abrir(motivo) {
        const suya = deLaPersona(motivo === undefined ? "persona" : motivo)
        if (!abierta && cerradaEn && Date.now() - cerradaEn > 10 * 60 * 1000) { mesaLimpia(); recalcular() }
        if (!abierta) {
            abierta = true
            abiertaEn = Date.now()
            deAviso = !suya
            salioComoAviso = deAviso
            if (deAviso) avisoAbiertaEn = Date.now()
            cierre.stop()
            apertura.restart()
        } else if (suya && deAviso) {
            tocada()
            return
        }
        latir()
        if (deAviso) {   // revisión 25/11: ni teclado, ni foco, ni la pantalla; solo sus zonas
            calcZonas()
            return
        }
        // JC 24/11 (Esc no la cerraba): abierta por voz o por la esfera, sin un clic en ella, KWin no le daba el teclado
        // («a demanda»: solo al pulsarla) y Esc iba a otra parte. Mientras está abierta (por la persona), el teclado es
        // suyo; al cerrar vuelve a «a demanda». Cualquier clic fuera la cierra, así que no deja a nadie sin teclado.
        darTeclado(true)
        calcZonas()   // los clics de toda la pantalla, ya desde el primer fotograma (antes, solo al acabar de abrirse)
        if (!esperaClave) campo.forceActiveFocus()   // con una contraseña pendiente, el foco se queda en su campo
    }

    // La persona toca la barra abierta por un aviso (un clic en ella, Super, la esfera, «Markai»): pasa a ser suya.
    function tocada() {
        if (!abierta || !deAviso) return
        deAviso = false
        puente.log("la persona la toca: el teclado y la pantalla, para ella")
        latir()
        darTeclado(true)
        calcZonas()
        if (!esperaClave && !v.activeFocusItem) campo.forceActiveFocus()
    }

    function cerrar(motivo) {
        if (!abierta) return
        abierta = false
        // lo primero: la pantalla vuelve a recibir los clics y el teclado (pase lo que pase después)
        zonasDadas = "ninguna"
        puente.zonas([], [])
        darTeclado(false)
        deAviso = false
        salioComoAviso = false
        puente.log("se recoge (" + motivo + ")")
        latir()
        // Revisión 25/11: cerrarla mientras escucha (o pasa la voz a texto) con Esc, un clic fuera o su ✕ es «déjalo»:
        // el micro se para y lo grabado se tira (antes, al llegar el texto se volvía a abrir y el pedido se hacía).
        // El micro de la barra manda «para» (y lo dicho se envía); aquí, «para» con «descarta».
        if ((motivo === "fuera" || motivo === "esc" || motivo === "boton") && (escuchando || micPedido || pasandoATexto)) {
            puente.enviar({ tipo: "escucha", accion: "para", descarta: true })
            puente.log("cerrada escuchando: se para el micro y se descarta lo oído")
            descartandoVoz = true
            descarteTimer.restart()
            micPedido = false
            escuchaSola = false
            pasandoATexto = false
            nivelVoz = 0
            campo.text = ""
            if (dictando) { dictando = false; alCampo("") }
        }
        // JC 30/11: cerrarla la persona (Esc, un clic fuera, su ✕) también acaba el modo conversación
        if (enConversacion && (motivo === "fuera" || motivo === "esc" || motivo === "boton")) {
            puente.enviar({ tipo: "conversacion", activa: false })
            enConversacion = false
        }
        puente.cerrando()
        apertura.stop()
        cierre.restart()
        // la pregunta sin contestar (aunque no sea la última tarjeta: revisión 13/11), si no la última
        let tid = tarjetas.count ? tarjetas.get(tarjetas.count - 1).tid : ""
        for (let i = tarjetas.count - 1; i >= 0; i--) {
            const t = tarjetas.get(i)
            if (t.clase === "pregunta" && !t.respondida) { tid = t.tid; break }
        }
        // al pasar al modo agente o al panel la conversación sigue allí: nada se da por contestado
        if (motivo !== "agente" && motivo !== "apps" && motivo !== "panel" && motivo !== "guia")
            puente.enviar({ tipo: "toque", accion: "cerrar", id: tid })
    }

    property bool haciaAgente: false
    // JC 14/11: «la barra no me dejaba darle a Enviar»: si en este turno abrió una ventana para ti (el correo, YouTube),
    // la respuesta no vuelve a sacar la barra encima (la dice la voz y queda para cuando la abras). Lo que pide una
    // decisión sí sale.
    property bool dejoVentana: false
    // si nada de esa voz llega (ni texto ni «nada»), se deja de descartar al rato
    Timer { id: descarteTimer; interval: 20000; onTriggered: v.descartandoVoz = false }
    function alCerrar() {
        if (!abierta) puente.zonas([], [])   // red de seguridad: oculta o no, nunca se queda con los clics de la pantalla
        puente.retirar()
        v.cerrada()
        cerradaEn = Date.now()   // la conversación se queda: al volver a abrir sigue ahí (JC 11/11)
        if (!haciaAgente) {      // al pasar al modo agente, lo que está haciendo se sigue viendo allí
            pasos.clear()
            mostrarPasos = false
        }
        haciaAgente = false
        recalcular()
    }

    // Llamada desde C++ cuando la barra gana o pierde el foco del teclado: clic fuera = cerrar
    // (salvo que haya algo que decidir o esté trabajando).
    // El clic que la abre (en el dock o la esfera) puede quitarle el foco justo después: el primer segundo y medio
    // no cuenta; si no, «se abre y se cierra de inmediato» (Asus, 06/11).
    // (un solo argumento: así la llama el programa, también el de la ISO de antes)
    function activaCambia(activa) {
        if (activa && !puente.prueba) alActivarse()   // en pruebas (sin KWin) se activa sola al salir: prueba.activa
        if (!activa && !puente.prueba) fuera("sin teclado")
    }
    // Abierta por un aviso no pide el teclado: si KWin se lo da es que la persona hizo clic en ella. No en el primer
    // instante (al reabrirse mientras se recogía, el programa viejo pedía el teclado él solo).
    function alActivarse() {
        if (deAviso && Date.now() - avisoAbiertaEn > 400) tocada()
    }
    // KWin: la persona activó otra ventana (el navegador, el escritorio). JC 24/11: si la barra no tenía el teclado (se
    // lo quitó el clic que la abrió, o se reabrió mientras se recogía), perderlo no pasaba y el clic fuera no la cerraba.
    function otraVentana(clase) {
        if (!puente.prueba) fuera("otra ventana")
    }
    // Clic fuera = al escritorio, siempre, como un menú del Mac (JC 13/11: «que sea muy predecible»). Sigue todo: lo que
    // trabaja sigue de fondo y al volver la conversación está ahí; un «¿lo hago?» sin contestar queda como «no lo hago».
    // El primer segundo y medio no cuenta (el clic que la abre puede quitarle el foco: «se abre y se cierra», Asus
    // 06/11), pero entonces la ventana pide el teclado de vuelta: si no, el siguiente clic fuera ya no se notaba.
    function fuera(por) {
        if (!abierta) return
        if (deAviso) return   // abierta por un aviso: la persona sigue con lo suyo (no tenía su teclado ni sus clics)
        // Revisión 25/11: la gracia es solo para perder el teclado (el mismo clic que la abre puede quitárselo); un clic
        // de verdad en el fondo, aunque sea en el primer segundo y medio, la cierra (antes no cerraba ni llegaba debajo).
        if (por !== "clic en la pantalla" && Date.now() - abiertaEn < 1500) {
            if (!esperaClave) campo.forceActiveFocus()
            if (!v.active) v.requestActivate()
            return
        }
        puente.log("clic fuera (" + por + "): se recoge")
        cerrar("fuera")
    }
    // El fondo invisible (toda la pantalla mientras está abierta): un clic que no cae en la barra, en la hoja ni en los
    // pasos es un clic fuera. Ese clic solo cierra la barra (no llega a lo de debajo), como un menú del Mac.
    function dentroDe(it, x, y) {
        if (!it.visible || it.width <= 0 || it.height <= 0) return false
        const p = it.mapToItem(null, 0, 0)
        return x >= p.x && x < p.x + it.width && y >= p.y && y < p.y + it.height
    }
    function enLoQueSeVe(x, y) {
        return dentroDe(barraFinal, x, y) || (cajaPasos.opacity > 0.5 && dentroDe(cajaPasos, x, y)) || dentroDe(hoja, x, y)
    }
    function clicFondo(x, y) {
        if (!abierta) return
        if (enLoQueSeVe(x, y)) return   // dentro de lo que se ve: no es fuera (y no cierra)
        fuera("clic en la pantalla")
    }
    // ¿Ese punto llega a la ventana? (sus zonas de clic: abierta por la persona, toda la pantalla; por un aviso, solo
    // lo que se ve). Para las pruebas, que no pasan por KWin.
    function enZonas(x, y) { return abierta && (!deAviso || enLoQueSeVe(x, y)) }

    // Tras terminar una tarea, vuelve sola a la esfera tras 30 s sin actividad (interaccion.md §2.1 decía 6 s:
    // JC, 06/11, «se cierra en automático muy rápido»; da tiempo a leer y a pedir lo siguiente).
    Timer {
        id: cierreSolo
        interval: 30000
        running: v.abierta && v.estado === "reposo" && (v.tuvoResultado || v.deAviso) && v.pendientes === 0 && campo.text === ""
                 && !puente.prueba && !v.enConversacion   // JC 30/11: en conversación, la píldora sigue a la vista
                 && v.trabajosFondo.length === 0           // JC 03/12: con algo de fondo, «Trabajando» sigue a la vista
        onTriggered: v.cerrar("solo")
    }
    Timer { id: hechoTimer; interval: 1200; onTriggered: v.hechoFlash = false }

    // Red de seguridad (revisión 25/11): late para el programa (puente.latido, si lo tiene: solo el de la ISO nueva)
    // mientras está abierta o recogiéndose; si deja de latir con la pantalla tomada, el programa la devuelve. Y aquí
    // mismo: cerrada, nunca se queda con los clics de la pantalla ni con el teclado.
    function latir() { if (typeof puente.latido === "function") puente.latido(abierta) }
    Timer {
        id: latido
        interval: 1000
        repeat: true
        running: v.abierta || cierre.running || v.zonasDadas !== "ninguna" || v.tecladoDado
        onTriggered: {
            v.latir()
            if (!v.abierta && !cierre.running && (v.zonasDadas !== "ninguna" || v.tecladoDado)) {
                puente.log("cerrada con la pantalla o el teclado: se devuelven")
                v.zonasDadas = "ninguna"
                puente.zonas([], [])
                v.darTeclado(false)
            }
        }
    }
    // revisión 30/11: el tiempo de leerlo entero (3 s + 90 ms por letra), como mucho 30 s
    Timer { id: avisoTimer; interval: Math.min(30000, 3000 + v.avisoCampo.length * 90); onTriggered: v.avisoCampo = "" }

    // Esc la cierra siempre (JC 24/11): escuchando, pensando o con el foco en un botón. De toda la aplicación mientras
    // está abierta (el panel, el modo agente y el inicio nunca están abiertos a la vez que ella), por si el foco de Qt
    // quedó en otra de sus ventanas; y, por si el atajo no llega, también como tecla en la escena (Keys, más abajo).
    Shortcut {
        sequence: "Esc"
        context: Qt.ApplicationShortcut
        enabled: v.abierta && v.protectorCual.length === 0
        onActivated: v.cerrar("esc")
    }

    // 0 → 1: nace de la esfera del dock (círculo → píldora), 600 ms settle. Se cierra hacia ella, 400 ms traga. En 0, la
    // esfera de la barra está exactamente donde la del dock y a su tamaño: el cambio de una a otra no se ve.
    property real ap: 0
    NumberAnimation { id: apertura; target: v; property: "ap"; to: 1; duration: 600 * v.f; easing.type: Easing.OutQuart
                      onFinished: Qt.callLater(v.calcZonas) }
    NumberAnimation { id: cierre; target: v; property: "ap"; to: 0; duration: 400 * v.f; easing.type: Easing.InCubic
                      onFinished: v.alCerrar() }

    // ── zonas de clic y de cristal (para KWin) ──
    function rectDe(it, r) {
        const p = it.mapToItem(null, 0, 0)
        return { x: p.x, y: p.y, w: it.width, h: it.height, r: r }
    }
    // Abierta, recibe los clics de toda la pantalla (JC 24/11: un clic fuera la cierra); cerrada (cerrar), ninguno.
    property string zonasDadas: "ninguna"   // para el registro de pruebas: «pantalla» o «ninguna»
    onWidthChanged: Qt.callLater(calcZonas)    // otra pantalla u otra resolución: la zona la sigue
    onHeightChanged: Qt.callLater(calcZonas)
    function calcZonas() {
        if (!abierta) return
        const cristal = []
        if (ap >= 0.999) cristal.push(rectDe(barraFinal, barra.radius))
        if (cajaPasos.visible && cajaPasos.opacity > 0.5 && ap >= 0.999) cristal.push(rectDe(cajaPasos, cajaPasos.radius))
        // la hoja con el último turno: una sola zona de cristal (antes, una por tarjeta)
        if (hoja.visible && hoja.height > 0 && ap >= 0.999) cristal.push(rectDe(hoja, hoja.radius))
        let entrada
        if (deAviso) {   // abierta por un aviso: solo lo que se ve recibe clics; lo demás sigue siendo del escritorio
            entrada = [rectDe(barraFinal, barra.radius)]
            if (cajaPasos.visible && cajaPasos.opacity > 0.5) entrada.push(rectDe(cajaPasos, cajaPasos.radius))
            if (hoja.visible && hoja.height > 0) entrada.push(rectDe(hoja, hoja.radius))
            zonasDadas = "barra"
        } else {
            entrada = [{ x: 0, y: 0, w: v.width, h: v.height, r: 0 }]
            zonasDadas = "pantalla"
        }
        puente.zonas(entrada, cristal)
    }

    // ── la escena ──
    Item {
        id: escena
        anchors.fill: parent
        visible: v.abierta || cierre.running
        // Esc desde cualquier sitio de la barra (el campo, un botón, la clave): la tecla sube hasta aquí
        Keys.onEscapePressed: v.cerrar("esc")

        // El fondo invisible: debajo de todo lo demás. Recoge el clic fuera y lo convierte en cerrar (solo eso).
        MouseArea {
            id: fondo
            anchors.fill: parent
            enabled: v.abierta
            acceptedButtons: Qt.AllButtons
            onPressed: (ev) => v.clicFondo(ev.x, ev.y)
        }

        // Abierta por un aviso: cualquier pulsación en la barra o en la hoja (las únicas zonas que reciben clics) es la
        // persona que la toca. Se entera y deja pasar la pulsación al botón o al campo de debajo (no la acepta).
        MouseArea {
            id: detector
            z: 100
            anchors.fill: parent
            enabled: v.abierta && v.deAviso
            acceptedButtons: Qt.AllButtons
            onPressed: (ev) => { v.tocada(); ev.accepted = false }
        }

        // hueco final de la barra (para las zonas; no se dibuja)
        Item {
            id: barraFinal
            // JC 14/11: mientras trabaja, la barra y lo que cuenta se ensanchan un poco (más sitio para leer)
            width: v.anchoRapida + (v.trabajando ? Math.round(40 * v.e) : 0); height: Math.round(64 * v.e)
            Behavior on width { NumberAnimation { duration: 450 * v.f; easing.type: Easing.OutQuart } }
            onWidthChanged: Qt.callLater(v.calcZonas)
            x: (v.width - width) / 2; y: v.height - height - 38   // 34 px de aire debajo: ahí cae el aura
        }

        // pasos de verdad mientras trabaja («Buscando en Documentos…»): cristal oscuro, el último más claro
        Rectangle {
            id: cajaPasos
            width: barraFinal.width
            x: barraFinal.x
            y: barraFinal.y - height - 10 * v.e
            height: colPasos.implicitHeight + 24 * v.e
            radius: 20 * v.e
            color: "transparent"   // el vidrio de Markai: el escritorio se ve desenfocado detrás
            Vidrio { anchors.fill: parent; z: -1; desenfoque: v.vidrio; lectura: true; radio: parent.radius; escala: v.e }
            visible: opacity > 0.01
            opacity: v.mostrarPasos && pasos.count > 0 && v.ap > 0.9 ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 240 * v.f } }
            onVisibleChanged: Qt.callLater(v.calcZonas)
            onHeightChanged: Qt.callLater(v.calcZonas)
            Column {
                id: colPasos
                x: 22 * v.e; y: 12 * v.e
                width: parent.width - 44 * v.e
                spacing: 4 * v.e
                Repeater {
                    model: pasos
                    Item {
                        id: lineaPaso
                        required property string texto
                        required property int index
                        readonly property bool ultimo: index === pasos.count - 1
                        width: colPasos.width; height: 26 * v.e
                        opacity: 0
                        transform: Translate { id: subePaso; y: 4 * v.e }
                        Component.onCompleted: entraPaso.start()
                        ParallelAnimation {
                            id: entraPaso
                            NumberAnimation { target: lineaPaso; property: "opacity"; to: 1; duration: 300 * v.f; easing.type: Easing.OutQuart }
                            NumberAnimation { target: subePaso; property: "y"; to: 0; duration: 300 * v.f; easing.type: Easing.OutQuart }
                        }
                        Rectangle {
                            width: 6 * v.e; height: width; radius: width / 2
                            anchors.verticalCenter: parent.verticalCenter
                            color: lineaPaso.ultimo ? tema.fuerte : tema.tenue
                        }
                        Text {
                            x: 16 * v.e
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - x
                            text: lineaPaso.texto
                            elide: Text.ElideRight
                            color: lineaPaso.ultimo ? tema.fuerte : tema.secundario   // ≥ 4,5:1 sobre el vidrio (antes #8C8C8C)
                            font.family: v.fuente; font.pixelSize: v.px(16 * v.e); font.weight: Font.Medium
                        }
                    }
                }
            }
        }

        // JC 30/11 («el texto largo de la barra se corta con … y no se puede leer entero»): lo que Markai escribe en la
        // barra (avisos, dictado) y no cabe en su línea sale entero, en varias líneas, en un globo de vidrio encima de
        // la barra (y de los pasos, si los hay). Solo se ve mientras el texto está cortado; no recibe clics.
        Rectangle {
            id: cajaAviso
            readonly property bool hace: textoAviso.visible && textoAviso.truncated && v.ap > 0.9
            width: barraFinal.width
            x: barraFinal.x
            y: barraFinal.y - height - 10 * v.e - (cajaPasos.visible ? cajaPasos.height + 10 * v.e : 0)
            height: Math.min(textoLargo.implicitHeight, v.height * 0.5) + 24 * v.e
            radius: 20 * v.e
            color: "transparent"
            z: 5
            Vidrio { anchors.fill: parent; z: -1; desenfoque: v.vidrio; lectura: true; radio: parent.radius; escala: v.e }
            visible: opacity > 0.01
            opacity: hace ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 200 * v.f } }
            Text {
                id: textoLargo
                x: 22 * v.e; y: 12 * v.e
                width: parent.width - 44 * v.e
                height: parent.height - 24 * v.e
                text: textoAviso.text
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                elide: Text.ElideRight   // solo si pasa de la mitad del alto de la pantalla
                color: tema.fuerte
                font.family: v.fuente; font.pixelSize: v.px(16 * v.e); font.weight: Font.Medium
            }
        }

        // El último turno, entero (maqueta 14/11, pantalla 1): lo que pediste y la respuesta completa, en una hoja de
        // cristal encima de la barra. Si pasa del 45 % del alto, se desliza dentro. Lo que espera una decisión va fijo
        // abajo. «Seguir en el panel →» siempre (JC 24/11: ir al panel es una opción de siempre con la barra abierta).
        Rectangle {
            id: hoja
            readonly property real pad: Math.round(v.letra * 1.2)
            readonly property real tope: Math.min(Math.round(Screen.height > 0 ? Screen.height * 0.45 : 345),
                                                  (cajaPasos.visible ? cajaPasos.y : barraFinal.y) - 20 * v.e)
            visible: v.ap > 0.5 && v.hayHoja
            width: v.anchoRapida
            x: (v.width - width) / 2
            anchors.bottom: cajaPasos.visible ? cajaPasos.top : barraFinal.top
            anchors.bottomMargin: 10 * v.e
            height: Math.max(0, convBarra.height + 2 * pad + pie.height)
            radius: Math.round(v.letra * 1.2)
            color: "transparent"                                // el vidrio de Markai (antes rgba(14,16,21,.80))
            Vidrio { anchors.fill: parent; z: -1; desenfoque: v.vidrio; lectura: true; radio: parent.radius; escala: v.e }
            opacity: Math.min(1, v.ap * 1.5)
            onVisibleChanged: Qt.callLater(v.calcZonas)
            onHeightChanged: Qt.callLater(v.calcZonas)
            onYChanged: Qt.callLater(v.calcZonas)

            Conversacion {
                id: convBarra
                x: hoja.pad; y: hoja.pad
                width: hoja.width - 2 * hoja.pad
                height: Math.max(0, Math.min(alturaNatural, hoja.tope - 2 * hoja.pad - pie.height))
                cara: v
                modelo: tarjetas
                modo: "panel"
                escCierra: true        // Esc cierra la barra aunque el foco esté en un «Sí / No» (JC 24/11)
                letra: v.letra
                e: v.e; f: v.f
                desde: v.desde
                conPasos: false        // mientras trabaja, los pasos van en su caja; al terminar ya no estorban
                alFondo: false
            }

            // pie: cómo se cierra y el paso al panel (los dos, siempre; el aviso nunca queda debajo del botón)
            Item {
                id: pie
                x: hoja.pad
                width: hoja.width - 2 * hoja.pad
                y: hoja.height - height - Math.round(hoja.pad * 0.5)
                height: Math.round(v.letra * 2.2)
                // JC 03/12: mientras trabaja, en el sitio de «Esc o un clic fuera…», qué está haciendo (hasta que acaba)
                Trabajando {
                    id: trabajandoHoja
                    activo: v.ocupada
                    anchors.verticalCenter: parent.verticalCenter
                    punto: Math.round(6 * v.e)
                    letra: v.px(v.letra - 2)
                    fuente: v.fuente
                    color: tema.acentoTexto
                    texto: v.textoTrabajando
                    anchoTexto: Math.max(0, parent.width - botonPanel.width - Math.round(v.letra) - 5 * punto)
                }
                Text {
                    id: avisoCerrar
                    visible: !trabajandoHoja.visible
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(0, parent.width - botonPanel.width - Math.round(v.letra))
                    elide: Text.ElideRight
                    text: v.deAviso ? T.t("Ciérrala con ✕ o sigue con lo tuyo") : T.t("Esc o un clic fuera para cerrar")
                    color: tema.secundario   // ≥ 4,5:1 sobre el vidrio (antes #6B7380, que no se leía)
                    font.family: v.fuente; font.pixelSize: v.px(v.letra - 2)
                }
                Rectangle {
                    id: botonPanel
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    width: textoPanel.implicitWidth + Math.round(v.letra * 1.6); height: Math.round(v.letra * 1.9)
                    radius: height / 2
                    color: zonaPanel.containsMouse ? tema.acentoA(0.15) : "transparent"
                    border.color: tema.acentoA(0.4); border.width: 1
                    Text {
                        id: textoPanel
                        anchors.centerIn: parent
                        text: T.t("Seguir en el panel  →")
                        color: tema.acentoTexto   // el cielo, más claro: ≥ 4,5:1 sobre el vidrio (#7FB0E8 se quedaba en 2,8:1)
                        font.family: v.fuente; font.pixelSize: v.px(v.letra - 1); font.weight: Font.Medium
                    }
                    MouseArea { id: zonaPanel; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: v.alPanel() }
                }
            }
        }

        // la barra: el cristal aparece alrededor de la esfera; la esfera no se apaga nunca (es la del dock que viaja)
        Item {
            id: barraZona
            readonly property real cristal: Math.min(1, v.ap * 2.5)
            width: barraFinal.width; height: barraFinal.height
            x: barraFinal.x; y: barraFinal.y
            // de la altura de la esfera del dock (ap = 0) a la de la barra (ap = 1)
            transform: Translate { y: (1 - v.ap) * (v.height - v.dockCentro - (barraFinal.y + barraFinal.height / 2)) }

            Rectangle {
                id: barra
                height: parent.height
                radius: height / 2
                width: height + (parent.width - height) * v.ap   // círculo → píldora
                anchors.horizontalCenter: parent.horizontalCenter
                color: "transparent"   // el vidrio de Markai, que aparece alrededor de la esfera (antes gris al 78 %)
                Vidrio { anchors.fill: parent; z: -1; opacity: barraZona.cristal; desenfoque: v.vidrio; lectura: true
                         radio: barra.radius; escala: v.e }

                // la esfera: el agente, a la izquierda de la barra
                MarkaiEsfera {
                    id: esfera
                    width: 40 * v.e + (v.dockBase - 40 * v.e) * (1 - v.ap); height: width   // del tamaño del dock al suyo
                    x: (barra.height - width) / 2
                    anchors.verticalCenter: parent.verticalCenter
                    respira: false
                    satelites: false
                    ligero: puente.ligero
                    nivelOido: v.escuchando ? v.nivelVoz : 0
                    nivelVoz: v.estado === "hablo" ? v.nivelVoz : 0
                    estado: v.estadoEsfera
                    // tocar la esfera también aquí = hablar (como su botón del micro), si hay oído
                    MouseArea { anchors.fill: parent; enabled: v.hayOido && v.abierta; cursorShape: Qt.PointingHandCursor
                                onClicked: v.microfono() }
                }

                // campo «Pídeme algo»: se escribe o se habla aquí mismo; lo oído se puede corregir
                TextInput {
                    id: campo
                    Accessible.ignored: v.codigoALaVista
                    activeFocusOnTab: true   // Tab lleva a los botones de lo que espera respuesta (Sí/No…) y vuelve
                    x: barra.height + 2 * v.e
                    width: barra.width - x - micro.width - 26 * v.e - (barrita.visible ? barrita.width + 10 * v.e : 0)
                           - (extras.width > 0 ? extras.width + 10 * v.e : 0)
                    anchors.verticalCenter: parent.verticalCenter
                    opacity: Math.max(0, (v.ap - 0.55) / 0.45)
                    color: v.escuchando ? tema.tinta(0.85) : tema.fuerte
                    selectionColor: tema.seleccion
                    selectedTextColor: tema.fuerte
                    font.family: v.fuente; font.pixelSize: v.px(21 * v.e); font.weight: Font.Medium
                    clip: true
                    selectByMouse: true
                    cursorDelegate: Rectangle {        // cursor sin parpadeo: no pide fotogramas en reposo
                        width: 2; color: tema.fuerte
                        visible: campo.activeFocus && !v.escuchando
                    }
                    Keys.onReturnPressed: v.enviarPedido()
                    Keys.onEnterPressed: v.enviarPedido()
                    onTextChanged: v.actividad()
                    Text {
                        id: textoAviso
                        anchors.fill: parent
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight   // en la barra, el aviso largo se recorta con «…»; entero, en cajaAviso (encima)
                        visible: campo.text.length === 0
                        text: v.avisoCampo || v.avisoDictado || (v.esperaClave ? T.t("Pega la clave arriba, o pídeme otra cosa")
                              : v.pasandoATexto ? T.t("Te entendí; un momento…")
                              : v.escuchando || v.micPedido ? T.t("Te escucho… al callar lo mando (o toca ↑)")
                              : v.ocupada ? T.t("Puedes pedirme otra cosa") : T.t("Pídeme algo"))
                        color: tema.secundario   // ≥ 4,5:1 sobre el vidrio (antes #8C8C8C)
                        font: campo.font
                    }
                }

                // Revisión 25/11: en la propia barra, «Seguir en el panel →» cuando no hay hoja (conversación vacía: la
                // primera vez o tras «+ Nueva»), para que se vea siempre con la barra abierta; y, abierta por un aviso,
                // su ✕ (no tiene el teclado ni los clics de fuera: Esc y el clic fuera no le llegan)
                Row {
                    id: extras
                    spacing: 8 * v.e
                    opacity: Math.max(0, (v.ap - 0.55) / 0.45)
                    anchors { right: barrita.visible ? barrita.left : micro.left; rightMargin: 10 * v.e
                              verticalCenter: parent.verticalCenter }
                    // JC 03/12: trabajando (delante o de fondo): tres puntos que se encienden por turno, hasta que acaba
                    Trabajando {
                        id: trabajandoBarra
                        activo: v.ocupada && v.abierta && !v.escuchando && !v.micPedido && !v.pasandoATexto
                        anchors.verticalCenter: parent.verticalCenter
                        punto: Math.round(6 * v.e)
                        letra: v.px(v.letra - 1)
                        fuente: v.fuente
                        color: tema.acentoTexto
                        texto: v.trabajando ? T.t("Trabajando") : T.t("De fondo")
                    }
                    // lo dictado salió del equipo (se pasó a texto en la nube): una marca discreta junto al texto
                    Text {
                        id: marcaNube
                        visible: v.dictando && v.dictadoNube && campo.text.length > 0
                        anchors.verticalCenter: parent.verticalCenter
                        text: "☁"
                        color: tema.secundario
                        font.family: v.fuente; font.pixelSize: v.px(v.letra)
                        Accessible.name: T.t("Dictado en la nube")
                    }
                    // JC 30/11: «En conversación · ✕», fija mientras dura el modo; tocarla lo termina. El punto se
                    // enciende con el micro abierto (sin animación propia: no gasta fotogramas)
                    Rectangle {
                        id: pildoraConversacion
                        visible: v.enConversacion && v.abierta
                        width: filaConversacion.implicitWidth + Math.round(v.letra * 1.2); height: Math.round(v.letra * 1.9)
                        radius: height / 2
                        color: zonaConversacion.containsMouse ? tema.escuchaFondo : "transparent"
                        border.color: tema.escuchaFilo; border.width: 1
                        Accessible.role: Accessible.Button
                        Accessible.name: T.t("En conversación. Terminar la conversación")
                        Row {
                            id: filaConversacion
                            anchors.centerIn: parent
                            spacing: Math.round(6 * v.e)
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: Math.round(8 * v.e); height: width; radius: width / 2
                                color: v.escuchando ? tema.escucha : tema.escuchaTenue
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: T.t("En conversación  ·  ✕")
                                color: tema.escuchaTexto   // sigue al tema (≥ 4,5:1)
                                font.family: v.fuente; font.pixelSize: v.px(v.letra - 1); font.weight: Font.Medium
                            }
                        }
                        MouseArea { id: zonaConversacion; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: { puente.enviar({ tipo: "conversacion", activa: false }); v.enConversacion = false } }
                    }
                    Rectangle {
                        id: botonPanelBarra
                        visible: !v.hayHoja && v.abierta
                        width: textoPanelBarra.implicitWidth + Math.round(v.letra * 1.4); height: Math.round(v.letra * 1.9)
                        radius: height / 2
                        color: zonaPanelBarra.containsMouse ? tema.acentoA(0.15) : "transparent"
                        border.color: tema.acentoA(0.4); border.width: 1
                        Accessible.role: Accessible.Button
                        Accessible.name: T.t("Seguir en el panel")
                        Text {
                            id: textoPanelBarra
                            anchors.centerIn: parent
                            text: T.t("Panel  →")
                            color: tema.acentoTexto   // el mismo cielo claro del botón de la hoja (≥ 4,5:1 sobre el vidrio)
                            font.family: v.fuente; font.pixelSize: v.px(v.letra - 1); font.weight: Font.Medium
                        }
                        MouseArea { id: zonaPanelBarra; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor; onClicked: v.alPanel() }
                    }
                    Rectangle {
                        id: botonCerrar
                        visible: v.salioComoAviso && v.abierta
                        width: 32 * v.e; height: width; radius: width / 2
                        color: zonaCerrar.containsMouse ? tema.tinta(0.15) : "transparent"
                        border.color: tema.tinta(0.6); border.width: 1
                        Accessible.role: Accessible.Button
                        Accessible.name: T.t("Cerrar")
                        Repeater {   // la ✕ dibujada (sin iconos de terceros)
                            model: [45, -45]
                            Rectangle {
                                required property int modelData
                                anchors.centerIn: parent
                                width: 12 * v.e; height: 1.6; radius: 1
                                color: tema.fuerte
                                rotation: modelData
                            }
                        }
                        MouseArea { id: zonaCerrar; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor; onClicked: v.cerrar("boton") }
                    }
                }

                // las ondas de la voz (JC 11/11, «como el rayito de Claude»): siete rayas que vibran con lo que oye y se
                // quedan en puntitos cuando hay silencio. Se mueven al ritmo de los mensajes del oído (~7 por segundo):
                // sin animaciones propias, así no gasta en reposo.
                Row {
                    id: barrita
                    visible: v.escuchando || v.micPedido
                    opacity: barraZona.cristal
                    spacing: 3 * v.e
                    anchors { right: micro.left; rightMargin: 10 * v.e; verticalCenter: parent.verticalCenter }
                    readonly property var dibujo: [0.45, 0.8, 0.6, 1.0, 0.7, 0.9, 0.5]
                    readonly property real fuerza: v.nivelVoz < 0.04 ? 0 : Math.min(1, v.nivelVoz * 1.8)
                    Repeater {
                        model: 7
                        Rectangle {
                            required property int index
                            width: 3 * v.e; radius: width / 2
                            height: (3 + 19 * barrita.fuerza * barrita.dibujo[(index * 3 + v.pasoVoz) % 7]) * v.e
                            anchors.verticalCenter: parent.verticalCenter
                            color: tema.fuerte
                            opacity: barrita.fuerza > 0 ? 0.95 : 0.5
                            Behavior on height { NumberAnimation { duration: 110 * v.f } }
                        }
                    }
                }

                // botón del micro: contorno blanco; relleno mientras escucha
                Rectangle {
                    id: micro
                    // siempre a la vista (Asus 11/11: sin Groq no salía y no se sabía por qué); sin dictado, al tocarlo
                    // el núcleo explica y abre la clave de Groq
                    width: 40 * v.e; height: 40 * v.e; radius: height / 2
                    opacity: Math.max(0, (v.ap - 0.55) / 0.45) * (v.hayOido ? 1 : 0.6)
                    anchors { right: parent.right; rightMargin: 12 * v.e; verticalCenter: parent.verticalCenter }
                    readonly property bool lleno: v.escuchando || v.micPedido
                    color: lleno ? tema.fuerte : (zonaMic.containsMouse ? tema.tinta(0.15) : "transparent")
                    border.color: tema.fuerte; border.width: 1.5
                    scale: zonaMic.pressed ? 0.92 : 1
                    Behavior on scale { NumberAnimation { duration: 120 * v.f } }
                    Behavior on color { ColorAnimation { duration: 240 * v.f } }
                    readonly property color tinta: lleno ? tema.sobreLleno : tema.fuerte
                    // mientras escucha es el botón de enviar (JC 11/11): una flecha; tocarlo manda ya lo dicho
                    Item {
                        visible: micro.lleno
                        width: 16 * v.e; height: 18 * v.e
                        anchors.centerIn: parent
                        Rectangle { x: (parent.width - width) / 2; y: 2 * v.e; width: 2; height: 16 * v.e; radius: 1; color: micro.tinta }
                        Rectangle { x: parent.width / 2 - 1; y: 1 * v.e; width: 2; height: 10 * v.e; radius: 1; color: micro.tinta
                                    transformOrigin: Item.Top; rotation: 40 }
                        Rectangle { x: parent.width / 2 - 1; y: 1 * v.e; width: 2; height: 10 * v.e; radius: 1; color: micro.tinta
                                    transformOrigin: Item.Top; rotation: -40 }
                    }
                    Item {   // micrófono dibujado con rectángulos (sin iconos de terceros)
                        visible: !micro.lleno
                        width: 16 * v.e; height: 22 * v.e
                        anchors.centerIn: parent
                        Rectangle { x: 4 * v.e; width: 8 * v.e; height: 13 * v.e; radius: width / 2; color: "transparent"; border.color: micro.tinta; border.width: 1.6 }
                        Item {
                            y: 8 * v.e; width: parent.width; height: 8 * v.e; clip: true
                            Rectangle { y: -8 * v.e; width: parent.width; height: 16 * v.e; radius: width / 2; color: "transparent"; border.color: micro.tinta; border.width: 1.6 }
                        }
                        Rectangle { x: (parent.width - width) / 2; y: 16 * v.e; width: 1.6; height: 4 * v.e; color: micro.tinta }
                        Rectangle { x: (parent.width - width) / 2; y: 20 * v.e; width: 8 * v.e; height: 1.6; radius: 1; color: micro.tinta }
                    }
                    MouseArea { id: zonaMic; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: v.microfono() }
                }
            }

            // el aura: mientras piensa o trabaja, una luz que fluye alrededor de la barra (aura.frag). En ligero, nada.
            ShaderEffect {
                id: aura
                readonly property real m: 34 * v.e
                property real t: 0
                property real w: width
                property real h: height
                property real r: barra.radius
                property real fuerza: (v.abierta && (v.estado === "pienso" || v.estado === "trabajo")) ? 1 : 0
                Behavior on fuerza { NumberAnimation { duration: 700; easing.type: Easing.OutCubic } }
                x: barra.x - m; y: barra.y - m
                width: barra.width + 2 * m; height: barra.height + 2 * m
                visible: fuerza > 0.01 && !puente.ligero
                opacity: barraZona.cristal
                z: -1
                fragmentShader: "aura.frag.qsb"
                // 30 imágenes por segundo bastan para una luz lenta: la mitad de trabajo para el compositor (medido 06/11)
                Timer { interval: 33; repeat: true; running: aura.visible; onTriggered: aura.t += 0.033 }
            }

            // borde de luz mientras escucha: late despacio (solo opacidad)
            Rectangle {
                anchors.fill: barra
                radius: barra.radius
                color: "transparent"
                border.color: tema.acento; border.width: 2
                visible: (v.escuchando || v.micPedido) && v.abierta && v.ap > 0.6
                SequentialAnimation on opacity {
                    running: (v.escuchando || v.micPedido) && v.abierta && !puente.ligero
                    loops: Animation.Infinite
                    NumberAnimation { from: 0.3; to: 0.95; duration: 900; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.95; to: 0.3; duration: 900; easing.type: Easing.InOutSine }
                }
            }

            // tu frase vuela dentro de la esfera (kit 3.7): se encoge y se apaga hacia ella
            Text {
                id: vuelo
                property bool yaVolo: false
                visible: opacity > 0.01
                opacity: 0
                color: tema.fuerte
                font: campo.font
                y: (barraZona.height - height) / 2
                transformOrigin: Item.Left
            }
        }
    }

    function volar(texto) {
        vuelo.text = texto
        vueloAnim.restart()
    }
    ParallelAnimation {
        id: vueloAnim
        NumberAnimation { target: vuelo; property: "x"; from: campo.x; to: esfera.x + esfera.width / 2; duration: 450 * v.f; easing.type: Easing.InCubic }
        NumberAnimation { target: vuelo; property: "scale"; from: 1; to: 0.12; duration: 450 * v.f; easing.type: Easing.InCubic }
        SequentialAnimation {
            PropertyAction { target: vuelo; property: "opacity"; value: 1 }
            NumberAnimation { target: vuelo; property: "opacity"; to: 0; duration: 450 * v.f; easing.type: Easing.InQuad }
        }
    }
}
