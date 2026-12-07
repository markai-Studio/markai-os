// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS · la esfera viva (Qt 6.8 / Plasma 6): barra, modo agente y dock.
//
//   MarkaiEsfera { width: 160; height: 160; estado: "ascolta"; nivelOido: micro.nivel }
//
// Rediseño 14/11 (maqueta aprobada por JC, investigación en scratchpad/investigacion/esfera.md): fuera los gestos
// literales (rayitas, anillos con temporizador, satélites, cambios de tamaño por estado, sacudida, ✓ que traga y
// suelta). Ahora es UN solo material (esfera.frag, un pase, sin desenfoques) cuyo movimiento interior cambia por
// estado y sigue el sonido real:
//   · escuchando: ondas transparentes y suaves que entran hacia la esfera; solo avanzan cuando hay voz y su fuerza
//     es la del micrófono (nivelOido).
//   · hablando: el interior gira y brilla con la voz del agente (nivelVoz); tamaño como mucho +2 %; ondas de aire,
//     casi invisibles, que salen.
//   · pensando: el líquido se agita sin ritmo fijo (deriva no periódica).
//   · trabajando: una luz tenue recorre el borde (una vuelta cada ~4 s).
//   · reposo: casi quieta (quieta del todo si respira = false: así no pide cuadros).
//   · permiso: un brillo suave y quieto en el borde. Error: el tono se vuelve cálido. Hecho: un destello del interior.
// Nada usa animaciones de duración fija: un único reloj (30/s) acerca cada valor a su objetivo de forma exponencial
// (≈ 600 ms hasta asentarse), así un cambio de estado a medias nunca salta ni reinicia. El reloj se para solo cuando
// todo está quieto (nada que mover = ningún cuadro nuevo).
//
// ── API pública ──
// estado     "riposo" | "ascolta" | "pensa" | "lavora" | "parla" | "permesso" | "fatto" | "errore"
//            («lavora» = trabajando; quien siga mandando «pensa» al trabajar ve «pensando»: no se rompe nada)
// nivelOido  0–1, micrófono de la persona (voz.nivel del oído mientras el núcleo está en «escucho»)
// nivelVoz   0–1, voz del agente (voz.nivel de markai-voz mientras el núcleo está en «hablo»)
// nivel      compatibilidad: si nadie alimenta los dos de arriba, vale como oído al escuchar y como voz al hablar
// agudo      0–1, tono de la voz (hablando: un poco más de destello). Opcional.
// simular    true: hablando sin ningún nivel real en los últimos 10 s (nadie alimenta nivelVoz), la voz se simula con
//            senos que no encajan (nunca un bucle). Con niveles reales, una pausa al hablar es una pausa de verdad.
// ligero     sin shader (equipos sin gráfica / render por software): degradado fijo y un halo cuya opacidad sigue
//            al sonido. Nada más.
// chiaro     sobre fondo blanco (resplandor más flojo)
// respira    reposo con vida (líquido muy lento + ±1 % de tamaño en 6 s). false en la barra, el modo agente y el dock:
//            quieta del todo, cero cuadros en reposo (lección de CPU del 08/11).
// viveza     multiplica la velocidad del líquido en reposo con «respira» (1 = como siempre). El inicio de Plasma la
//            sube mientras carga el escritorio (JC 24/11: «la esfera parece quieta»); al bajar al dock vuelve a 1.
// satelites  ya no tiene efecto (los satélites se quitaron el 14/11); se deja para no romper a quien la ponga.
// alcance    hasta dónde llega la luz de alrededor, en radios de la esfera (1,9 = como el halo de antes). Dibuja
//            fuera de su caja, como antes.
//
// Requiere esfera.frag.qsb junto a este archivo (ver esfera.frag; los uniformes están documentados allí).
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string estado: "riposo"
    property real nivel: 0
    property real nivelOido: 0
    property real nivelVoz: 0
    property real agudo: 0
    property bool simular: true
    property bool ligero: false
    property bool chiaro: false
    property bool respira: true
    property real viveza: 1
    property bool satelites: false   // sin efecto desde el 14/11 (ver arriba)
    property real alcance: 1.9
    implicitWidth: 120; implicitHeight: 120

    readonly property real d: Math.min(width, height)

    // ── tiempos y escalas (documentados para afinarlos en el Asus) ──
    readonly property real ritmo: 1.5          // velocidad del líquido: multiplica las velocidades de la tabla
    readonly property real tauEstado: 0.2      // s · constante de las transiciones entre estados (≈ 600 ms a asentarse)
    readonly property real tauSube: 0.045      // s · el nivel de audio sube rápido…
    readonly property real tauBaja: 0.30       // s · …y baja despacio (≈ 7× más): se siente musical, no mecánico
    readonly property real tauPresencia: 1.0   // s · media lenta del sonido, para el brillo general

    // ── objetivos por estado: [velocidad, remolino, brillo, halo, escucha, habla, arco, permiso, cálido] ──
    // velocidad 0 en reposo sin «respira» = quieta. El sonido se suma encima (ver paso()).
    readonly property var tabla: ({
        riposo:   [0.15, 0.20, 0.94, 0.80, 0, 0, 0, 0, 0],
        ascolta:  [0.35, 0.30, 0.97, 0.90, 1, 0, 0, 0, 0],
        pensa:    [0.70, 0.60, 0.95, 0.85, 0, 0, 0, 0, 0],
        lavora:   [0.50, 0.45, 0.96, 0.85, 0, 0, 1, 0, 0],
        parla:    [0.20, 0.40, 0.94, 0.85, 0, 1, 0, 0, 0],
        permesso: [0.25, 0.30, 1.00, 1.00, 0, 0, 0, 1, 0],
        fatto:    [0.40, 0.30, 1.00, 0.95, 0, 0, 0, 0, 0],
        errore:   [0.20, 0.20, 0.90, 0.70, 0, 0, 0, 0, 1]
    })

    // ── valores vivos (los mueve el reloj; los lee el shader) ──
    property real bVel: 0
    property real bRemolino: 0.2
    property real bBrillo: 0.94
    property real bHalo: 0.8
    property real pEscucha: 0
    property real pHabla: 0
    property real pArco: 0
    property real pPermiso: 0
    property real calido: 0
    property real oido: 0            // envolvente del micrófono (0–1)
    property real voz: 0             // envolvente de la voz del agente (0–1)
    property real presencia: 0
    property real destello: 0
    property real pico: 0
    property real tiempo: 7          // reloj del líquido (avanza con la velocidad)
    property real faseOido: 0        // ondas de escucha: avanzan con ∫ oído dt (si callas, se paran)
    property real faseVoz: 0         // ondas de aire al hablar: avanzan con ∫ voz dt
    property real faseArco: 0        // luz del borde al trabajar
    property real velActual: 0
    property real reloj: 0           // segundos reales desde que se creó (para la deriva y la voz simulada)
    property bool quieto: false
    property bool lento: false       // reposo ya asentado: el reloj va a 15/s
    property double antes: 0
    property double tVoz: -1e9       // cuándo llegó el último nivel real de voz

    function despertar() { if (quieto) antes = 0; quieto = false }
    onEstadoChanged: { if (estado === "fatto") pico = 1; despertar() }
    onNivelChanged: { if (nivel > 0.01 && estado === "parla") tVoz = Date.now(); despertar() }
    onNivelOidoChanged: despertar()
    onNivelVozChanged: { if (nivelVoz > 0.01) tVoz = Date.now(); despertar() }
    onRespiraChanged: despertar()
    onVivezaChanged: despertar()
    onLigeroChanged: despertar()
    onVisibleChanged: { antes = 0; despertar() }

    function acercar(x, obj, dt, tau) { return x + (obj - x) * (1 - Math.exp(-dt / tau)) }
    function curva(x) { return Math.pow(Math.max(0, Math.min(1, x)), 0.7) }   // realza voces bajas sin saturar
    // voz simulada: sílabas y pausas con frecuencias que no encajan entre sí (no se repite)
    function vozSimulada(s) {
        var x = Math.max(0, 0.6 * Math.sin(s * 9.1) + 0.5 * Math.sin(s * 3.7 + 0.8) + 0.3 * Math.sin(s * 1.3))
        return 0.7 * Math.min(1, x) * (Math.sin(s * 0.7) > -0.6 ? 1 : 0.05)
    }

    function paso() {
        var ahora = Date.now()
        var dt = antes > 0 ? Math.min(0.1, (ahora - antes) / 1000) : 0.033
        antes = ahora
        reloj += dt
        var o = tabla[estado] || tabla.riposo

        // 1 · sonido: seguidor de envolvente (sube rápido, baja lento) y media lenta
        var entOido = estado === "ascolta" ? Math.max(nivelOido, nivel) : 0
        var entVoz = 0
        if (estado === "parla") {
            entVoz = Math.max(nivelVoz, nivel)
            if (simular && ahora - tVoz > 10000) entVoz = vozSimulada(reloj)   // sin niveles reales: simulada
        }
        entOido = curva(entOido); entVoz = curva(entVoz)
        oido = acercar(oido, entOido, dt, entOido > oido ? tauSube : tauBaja)
        voz = acercar(voz, entVoz, dt, entVoz > voz ? tauSube : tauBaja)
        presencia = acercar(presencia, Math.max(oido, voz), dt, tauPresencia)

        // 2 · estado: cada valor base se acerca a su objetivo (exponencial, sin duración fija)
        var velObj = (estado === "riposo" && !respira) ? 0 : estado === "riposo" ? o[0] * viveza : o[0]
        // pensando: deriva no periódica de ±0,1 en la velocidad y ±0,03 en el brillo
        var deriva = estado === "pensa" ? 0.5 * Math.sin(0.71 * reloj) + 0.5 * Math.sin(1.37 * reloj + 1.3) * Math.sin(0.23 * reloj + 0.4) : 0
        bVel = acercar(bVel, velObj + 0.1 * deriva, dt, tauEstado)
        bRemolino = acercar(bRemolino, o[1], dt, tauEstado)
        bBrillo = acercar(bBrillo, o[2] + 0.03 * deriva, dt, tauEstado)
        bHalo = acercar(bHalo, o[3], dt, tauEstado)
        pEscucha = acercar(pEscucha, o[4], dt, tauEstado)
        pHabla = acercar(pHabla, o[5], dt, tauEstado)
        pArco = acercar(pArco, o[6], dt, tauEstado)
        pPermiso = acercar(pPermiso, o[7], dt, tauEstado)
        calido = acercar(calido, o[8], dt, tauEstado * 2)

        // 3 · hecho: destello que sube en ~50 ms y se apaga en ~1 s (sin cambio de tamaño)
        destello = acercar(destello, pico, dt, 0.05)
        pico *= Math.exp(-dt / 0.35)

        // 4 · el sonido encima: escuchar mueve el borde, hablar mueve el interior (fórmula de ElevenLabs para la voz)
        velActual = ritmo * (bVel + 0.4 * oido * pEscucha + 0.9 * (1 - (voz - 1) * (voz - 1)) * pHabla)
        if (!ligero) {
            tiempo += dt * velActual
            faseOido += dt * 0.7 * oido * pEscucha
            faseVoz += dt * 0.8 * voz * pHabla
            faseArco += dt * pArco * 2 * Math.PI / 4
        }

        // 5 · ¿todo quieto? entonces el reloj se para y no se piden más cuadros
        var resto = Math.abs(velObj - bVel) + Math.abs(o[1] - bRemolino) + Math.abs(o[2] - bBrillo) + Math.abs(o[3] - bHalo)
                  + Math.abs(o[4] - pEscucha) + Math.abs(o[5] - pHabla) + Math.abs(o[6] - pArco) + Math.abs(o[7] - pPermiso)
                  + Math.abs(o[8] - calido) + oido + voz + destello
        lento = estado === "riposo" && resto < 0.02
        var mueve = !ligero && (velActual > 0.001 || pArco > 0.002)
        if (!mueve && resto < 0.004 && (estado !== "pensa" || ligero)) { presencia = 0; quieto = true }
    }

    // Un solo reloj. 30/s mientras algo se mueve; 15/s en reposo con «respira» (el líquido va tan lento que no se
    // nota y es la mitad de trabajo); parado si todo está quieto o la esfera no se ve.
    Timer {
        interval: root.lento ? 66 : 33
        repeat: true
        running: root.visible && !root.quieto && !!root.Window.window && root.Window.window.visible   // ventana oculta: 0 %
        onTriggered: root.paso()
    }

    Item {
        id: k
        anchors.centerIn: parent
        width: root.d; height: root.d
        scale: 1 + 0.02 * root.voz * root.pHabla      // hablando: como mucho +2 %

        // ── completo: un solo ShaderEffect (esfera + resplandor + ondas + luz del borde) ──
        ShaderEffect {
            id: liquido
            anchors.centerIn: parent
            width: root.d * root.alcance; height: width
            visible: !root.ligero
            property real t: root.tiempo
            property real a: root.bRemolino + 0.9 * root.voz * root.pHabla   // hablando, gira más con cada palabra
            property real w: root.calido
            property real g: root.destello + 0.15 * root.agudo * root.voz * root.pHabla
            // borde suavizado ~1,2 px a cualquier tamaño (en radios de la esfera, no del plano)
            property real e: Math.max(0.004, Math.min(0.09, 2.4 / Math.max(1, root.d)))
            // detalle del líquido según el tamaño: pequeña, manchas grandes (a 40 px el ruido fino se ve pixelado)
            property real k: root.d > 2000 ? 2.6 : root.d > 900 ? 1.8 : root.d < 90 ? 0.62 : 1
            property real fz: root.alcance
            property real b: root.bBrillo + 0.08 * root.presencia * root.pEscucha + 0.2 * root.voz * root.pHabla
            property real h: root.bHalo + 0.3 * root.oido * root.pEscucha + 0.35 * root.voz * root.pHabla
            property real o: root.oido
            property real ow: root.pEscucha
            property real fo: root.faseOido
            property real v: root.voz
            property real vw: root.pHabla
            property real fv: root.faseVoz
            property real ar: root.pArco
            property real fa: root.faseArco
            property real pm: root.pPermiso
            property real cl: root.chiaro ? 1 : 0
            fragmentShader: "esfera.frag.qsb"
        }

        // ── ligero (sin shader): halo cuya opacidad sigue al sonido + degradado fijo. Sin reloj de líquido. ──
        Shape {
            preferredRendererType: Shape.CurveRenderer
            anchors.centerIn: parent; width: root.d * 1.9; height: width
            visible: root.ligero
            opacity: Math.max(0, Math.min(1, 0.5 * root.bHalo + 0.4 * root.oido * root.pEscucha
                                             + 0.4 * root.voz * root.pHabla + 0.15 * root.pPermiso - 0.25 * root.calido))
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: root.d * 0.95; centerY: root.d * 0.95; centerRadius: root.d * 0.95; focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: root.chiaro ? "#382D6BD6" : "#6B2D6BD6" }
                    GradientStop { position: 0.55; color: root.chiaro ? "#102D6BD6" : "#1F2D6BD6" }
                    GradientStop { position: 1; color: "#002D6BD6" }
                }
                PathAngleArc { centerX: root.d * 0.95; centerY: root.d * 0.95; radiusX: root.d * 0.95; radiusY: radiusX; sweepAngle: 360 }
            }
        }
        Item {
            anchors.fill: parent
            visible: root.ligero
            Shape {
                preferredRendererType: Shape.CurveRenderer
                anchors.fill: parent
                ShapePath {
                    strokeColor: "#8C7FB0E8"; strokeWidth: 1
                    fillGradient: RadialGradient {
                        centerX: root.d * 0.34; centerY: root.d * 0.29; centerRadius: root.d * 0.8; focalX: centerX; focalY: centerY
                        GradientStop { position: 0; color: "#EEF4FF" }
                        GradientStop { position: 0.17; color: "#9CC2EE" }
                        GradientStop { position: 0.6; color: "#2D6BD6" }
                        GradientStop { position: 1; color: "#0B1E4A" }
                    }
                    PathAngleArc { centerX: root.d / 2; centerY: root.d / 2; radiusX: root.d / 2; radiusY: radiusX; sweepAngle: 360 }
                }
            }
            Rectangle { anchors.fill: parent; radius: width / 2; color: "#D8C3A0"; opacity: root.calido * 0.45; visible: opacity > 0.01 }
            Rectangle { anchors.fill: parent; radius: width / 2; color: "#FFFFFF"; opacity: root.destello * 0.35; visible: opacity > 0.01 }
        }
    }

    // reposo con vida: ±1 % en 6 s, en el hilo de render (solo si «respira»; en la barra y el dock, no)
    SequentialAnimation {
        running: root.visible && root.respira && root.estado === "riposo"
        loops: Animation.Infinite
        ScaleAnimator { target: root; from: 1; to: 1.01; duration: 3000; easing.type: Easing.InOutSine }
        ScaleAnimator { target: root; from: 1.01; to: 1; duration: 3000; easing.type: Easing.InOutSine }
    }
}
