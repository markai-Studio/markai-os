// SPDX-License-Identifier: GPL-3.0-or-later
/*
    Markai · la superficie (efecto de KWin). Cuando le hablas al agente, la pantalla entera es el agente:
    tu escritorio real retrocede y se vuelve una superficie líquida; la voz mueve la esfera y la esfera mueve
    el agua. Nada se mueve por su cuenta.

    Lo maneja `escuchar` (en la sesión de la persona): el efecto le pregunta 30 veces por segundo por
    http://127.0.0.1:Puerto/estado (con su código) y le manda lo que la persona toca (✅, «sigue de fondo»).
*/
import QtQuick
import org.kde.kwin

SceneEffect {
    id: efecto
    visible: false

    // Lo que dice `escuchar`: estado (reposo, escucho, pienso, trabajo, hablo, permiso), textos y voz (0…1)
    property string estado: "reposo"
    property string titulo: ""
    property string texto: ""
    property int permisoId: -1
    property real fuerte: 0
    property real agudo: 0
    property var botones: ({ si: "Sí, hazlo", no: "No", fondo: "Sigue tú, de fondo" })  // los manda escuchar (idiomas/*.json)
    readonly property string base: "http://127.0.0.1:" + efecto.configuration.Puerto

    function preguntar() {
        const peticion = new XMLHttpRequest();
        peticion.onreadystatechange = function () {
            if (peticion.readyState !== XMLHttpRequest.DONE || peticion.status !== 200) return;
            let d;
            try { d = JSON.parse(peticion.responseText); } catch (e) { return; }
            efecto.estado = d.estado || "reposo";
            efecto.titulo = d.titulo || "";
            efecto.texto = d.texto || "";
            efecto.permisoId = d.id === undefined ? -1 : d.id;
            efecto.fuerte = d.fuerte || 0;
            efecto.agudo = d.agudo || 0;
            // Solo si cambian: una lista «nueva» cada 33 ms obligaría a repintar los botones sin necesidad
            if (d.botones && JSON.stringify(d.botones) !== JSON.stringify(efecto.botones)) efecto.botones = d.botones;
            efecto.visible = efecto.estado !== "reposo";
        };
        peticion.open("GET", efecto.base + "/estado?c=" + efecto.configuration.Codigo);
        peticion.send();
    }
    function contestar(datos) {
        const peticion = new XMLHttpRequest();
        peticion.open("POST", efecto.base + "/toque?c=" + efecto.configuration.Codigo);
        peticion.setRequestHeader("Content-Type", "application/json");
        peticion.send(JSON.stringify(datos));
    }

    Timer {
        interval: efecto.visible ? 33 : 150
        running: efecto.configuration.Codigo !== ""
        repeat: true
        onTriggered: efecto.preguntar()
    }

    delegate: Item {
        id: pantalla
        readonly property rect zona: SceneView.screen.geometry

        // Física: la voz da el tamaño de la esfera; lo que se mueve su borde sale como un anillo de agua.
        property real p: 0
        property real abre: 0
        property real radio: 0.085
        property real empuje: 0
        property real fase: 0
        property real segundos: 0
        property var anillos: [Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 0),
                               Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 0), Qt.vector4d(0, 0, 0, 0)]
        property int siguiente: 0

        // Solo se anima cuando hay algo que mover (voz, ondas vivas o una transición). En silencio, mientras piensa
        // o trabaja, la pantalla se queda quieta y no le roba procesador a la IA (en equipos sin gráfica, mucho).
        readonly property bool hayMovimiento: efecto.fuerte > 0.01 || efecto.agudo > 0.01
                                              || segundos - ultimoAnillo < 6 || Math.abs(p - (efecto.estado === "reposo" ? 0 : 1)) > 0.01
                                              || Math.abs(abre - (efecto.estado === "escucho" ? 1 : 0)) > 0.01
                                              || Math.abs(radio - 0.085 * (0.6 + 0.4 * p)) > 0.0005
        property real ultimoAnillo: -100

        FrameAnimation {
            running: efecto.visible && pantalla.hayMovimiento
            onTriggered: {
                // Tope 0,25 s: sin saltos al despertar, y un equipo lento (pocos cuadros) acaba la transición a su hora
                const dt = Math.min(frameTime, 0.25), k = 1 - Math.exp(-dt * 3.2);
                pantalla.segundos += dt;
                pantalla.p += ((efecto.estado === "reposo" ? 0 : 1) - pantalla.p) * k;
                pantalla.abre += ((efecto.estado === "escucho" ? 1 : 0) - pantalla.abre) * k;
                pantalla.fase += dt * (18 + 30 * efecto.agudo) * 6.283;
                // Sin «respiración» propia: cada respiro hacía nacer un anillo y la animación no paraba nunca
                // (en equipos sin gráfica, la pantalla se comía los 4 núcleos). Solo la voz mueve la esfera.
                const signo = efecto.estado === "escucho" ? -1 : 1;
                const antes = pantalla.radio;
                pantalla.radio = 0.085 * (1 + signo * 0.22 * efecto.fuerte + 0.025 * efecto.agudo * Math.sin(pantalla.fase))
                                 * (0.6 + 0.4 * pantalla.p);
                if (efecto.fuerte > 0.01 || efecto.agudo > 0.01)   // las ondas las hace la voz, no el abrirse
                    pantalla.empuje += (pantalla.radio - antes) * 70 * pantalla.p;
                if (Math.abs(pantalla.empuje) > 0.05) {   // suficiente movimiento: nace un anillo
                    const lista = pantalla.anillos.slice();
                    lista[pantalla.siguiente] = Qt.vector4d(pantalla.segundos, pantalla.empuje, 0, 0);
                    pantalla.anillos = lista;
                    pantalla.siguiente = (pantalla.siguiente + 1) % 8;
                    pantalla.empuje = 0;
                    pantalla.ultimoAnillo = pantalla.segundos;
                }
            }
        }

        // Tu escritorio de verdad: cada ventana tal cual está, en su sitio
        Item {
            id: escena
            anchors.fill: parent
            Repeater {
                model: WindowModel {}
                delegate: WindowThumbnail {
                    required property var window
                    client: window
                    visible: !window.minimized && window.output === pantalla.SceneView.screen
                    x: window.x - pantalla.zona.x
                    y: window.y - pantalla.zona.y
                    width: window.width
                    height: window.height
                }
            }
        }
        ShaderEffectSource {
            id: captura
            sourceItem: escena
            hideSource: true
            live: true
            anchors.fill: parent
            visible: false
        }
        ShaderEffect {
            anchors.fill: parent
            property variant fuente: captura
            property vector2d tam: Qt.vector2d(width, height)
            property real p: pantalla.p
            property real radio: pantalla.radio
            property real abre: pantalla.abre
            property real t: pantalla.segundos
            property vector4d a0: pantalla.anillos[0]
            property vector4d a1: pantalla.anillos[1]
            property vector4d a2: pantalla.anillos[2]
            property vector4d a3: pantalla.anillos[3]
            property vector4d a4: pantalla.anillos[4]
            property vector4d a5: pantalla.anillos[5]
            property vector4d a6: pantalla.anillos[6]
            property vector4d a7: pantalla.anillos[7]
            fragmentShader: Qt.resolvedUrl("../shaders/superficie.frag.qsb")
        }

        // Lo que dice y lo que se toca
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.63
            width: Math.min(parent.width * 0.76, 1100)
            spacing: parent.height * 0.015
            opacity: pantalla.p
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                color: Qt.rgba(1, 1, 1, 0.62)
                font.family: "Schibsted Grotesk"
                font.pixelSize: pantalla.height * 0.022
                text: efecto.titulo
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                color: "white"
                font.family: "Schibsted Grotesk"
                font.weight: Font.Medium
                font.pixelSize: pantalla.height * 0.042
                text: efecto.texto
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: pantalla.height * 0.018
                visible: efecto.estado === "permiso" || efecto.estado === "trabajo"
                Repeater {
                    model: efecto.estado === "permiso"
                           ? [{ texto: efecto.botones.si, si: true, datos: { decision: true, id: efecto.permisoId } },
                              { texto: efecto.botones.no, si: false, datos: { decision: false, id: efecto.permisoId } }]
                           : [{ texto: efecto.botones.fondo, si: false, datos: { fondo: true } }]
                    delegate: Rectangle {
                        required property var modelData
                        height: pantalla.height * 0.06
                        width: etiqueta.implicitWidth + height
                        radius: height / 2
                        color: modelData.si ? "white" : "transparent"
                        border.color: Qt.rgba(1, 1, 1, modelData.si ? 0 : 0.55)
                        border.width: 2
                        Text {
                            id: etiqueta
                            anchors.centerIn: parent
                            color: modelData.si ? "black" : "white"
                            font.family: "Schibsted Grotesk"
                            font.weight: Font.Medium
                            font.pixelSize: pantalla.height * 0.024
                            text: modelData.texto
                        }
                        TapHandler { onTapped: efecto.contestar(modelData.datos) }
                    }
                }
            }
        }

        // Esc: cerrar (si estaba pidiendo permiso, es un «no»)
        focus: true
        Keys.onEscapePressed: efecto.contestar({ cerrar: true })
    }
}
