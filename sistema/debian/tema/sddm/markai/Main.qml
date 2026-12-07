// SPDX-License-Identifier: GPL-3.0-or-later
// Entrada de Markai OS (kit, sección 3.3): negro con la esfera asomando como horizonte, reloj grande, fecha en mono,
// la persona y su contraseña. Ningún logo: el horizonte es la marca. Medidas del kit a 1920×1080, escaladas.
// Sin cortes (JC, 31/10): empieza con la esfera donde la dejó el arranque (centro, del mismo tamaño que en Plymouth:
// 192 px por debajo de 1000 de alto, 256 por encima, ×2 en 4K; con su resplandor detrás, 14/11), baja y crece hasta
// ser el horizonte; al entrar, el horizonte se recoge en una esfera en el centro, donde sigue el inicio del escritorio.
// El primer arranque tras instalar (theme.conf.user: primerArranque=true), antes se posa en el punto de la i del logo.
import QtQuick

Rectangle {
    id: raiz
    color: "#000000"
    width: 1920; height: 1080

    readonly property real s: Math.max(0.71, height / 1080)
    readonly property string letra: "Schibsted Grotesk"
    readonly property string mono: "JetBrains Mono"
    property int persona: userModel.lastIndex >= 0 ? userModel.lastIndex : 0
    property string nombreUsuario: ""
    property string nombreVisible: ""
    property string cara: ""
    property bool mal: false
    property real verUi: 0          // 0 → 1: aparece lo de entrar (reloj, persona, contraseña)
    readonly property bool primer: config.primerArranque === "true"

    // Dónde está el horizonte del fondo en esta pantalla (en la imagen de 1920×1080: centro 960, 2226; 2642 de ancho)
    readonly property real f: Math.max(width / 1920, height / 1080)
    readonly property real hx: width / 2
    readonly property real hy: (height - 1080 * f) / 2 + 2226 * f
    readonly property real hd: 2642 * f

    Image {
        id: fondo
        anchors.fill: parent
        source: raiz.width > 2400 ? "login_3840x2160.jpg" : "login_1920x1080.jpg"
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
        opacity: 0
    }

    // El logo, solo el primer arranque: la esfera se posa en su i y las letras nacen de ella
    readonly property real logoAncho: 760 * s
    readonly property real logoAlto: logoAncho * 115.24 / 435.29
    property real revelado: 0
    Item {
        id: ventanaLogo
        visible: raiz.primer
        width: raiz.logoAncho * raiz.revelado; height: raiz.logoAlto
        x: (raiz.width - width) / 2; y: (raiz.height - raiz.logoAlto) / 2
        clip: true
        Image {
            x: -(raiz.logoAncho - ventanaLogo.width) / 2
            width: raiz.logoAncho; height: raiz.logoAlto
            sourceSize.width: raiz.logoAncho
            source: "logo-sin-punto.svg"
        }
    }

    // El resplandor del arranque (la misma imagen que en Plymouth, quieta): se apaga mientras la esfera baja
    readonly property real tamArranque: (height < 1000 ? 192 : 256) * (height >= 1800 ? 2 : 1)
    Image {
        id: resplandor
        source: "resplandor.png"
        width: raiz.tamArranque * 2.8125; height: width       // 720/256: igual que en el arranque
        x: (raiz.width - width) / 2; y: (raiz.height - height) / 2
        smooth: true
        visible: opacity > 0.01
    }

    // La esfera (protagonista): respira muy poco (±1 % en 6 s); viaja entre el arranque, el horizonte y el escritorio
    Item {
        id: esfera
        property real cx: raiz.width / 2
        property real cy: raiz.height / 2
        property real d: raiz.tamArranque
        x: cx - d / 2; y: cy - d / 2; width: d; height: d
        Image {
            id: liquido
            anchors.fill: parent
            source: "esfera.png"
            sourceSize.width: 512
            smooth: true; mipmap: true
        }
        // Solo mientras se ve: escondida seguía animando y obligaba a repintar la pantalla entera sin parar
        // (sin tarjeta gráfica, la pantalla de entrar se comía 2,5 procesadores; 05/11)
        SequentialAnimation on scale {
            running: esfera.opacity > 0
            loops: Animation.Infinite
            NumberAnimation { from: 1; to: 1.01; duration: 3000; easing.type: Easing.InOutSine }
            NumberAnimation { from: 1.01; to: 1; duration: 3000; easing.type: Easing.InOutSine }
        }
    }

    // Arranque → horizonte (con el logo antes, el primer arranque)
    SequentialAnimation {
        id: llegada
        PauseAnimation { duration: 150 }
        ParallelAnimation {
            NumberAnimation { target: resplandor; property: "opacity"; to: 0; duration: 700; easing.type: Easing.OutQuad }
            NumberAnimation { target: esfera; property: "cx"; to: raiz.hx; duration: 1400; easing.type: Easing.OutQuart }
            NumberAnimation { target: esfera; property: "cy"; to: raiz.hy; duration: 1400; easing.type: Easing.OutQuart }
            NumberAnimation { target: esfera; property: "d"; to: raiz.hd; duration: 1400; easing.type: Easing.OutQuart }
            SequentialAnimation {
                PauseAnimation { duration: 900 }
                NumberAnimation { target: fondo; property: "opacity"; to: 1; duration: 500 }
            }
        }
        NumberAnimation { target: esfera; property: "opacity"; to: 0; duration: 200 }
        NumberAnimation { target: raiz; property: "verUi"; to: 1; duration: 600; easing.type: Easing.OutQuart }
        ScriptAction { script: clave.forceActiveFocus() }
    }

    // El primer arranque tras instalar: antes del horizonte, el logo
    SequentialAnimation {
        id: logoPrimero
        ParallelAnimation {
            NumberAnimation { target: resplandor; property: "opacity"; to: 0; duration: 700; easing.type: Easing.OutQuad }
            NumberAnimation { target: esfera; property: "cx"; to: (raiz.width - raiz.logoAncho) / 2 + 0.7243 * raiz.logoAncho; duration: 900; easing.type: Easing.InOutQuad }
            NumberAnimation { target: esfera; property: "cy"; to: (raiz.height - raiz.logoAlto) / 2 + 0.1299 * raiz.logoAlto; duration: 900; easing.type: Easing.InOutQuad }
            NumberAnimation { target: esfera; property: "d"; to: 0.048 * raiz.logoAncho; duration: 900; easing.type: Easing.InOutQuad }
        }
        NumberAnimation { target: raiz; property: "revelado"; to: 1; duration: 900; easing.type: Easing.OutQuart }
        PauseAnimation { duration: 900 }
        ParallelAnimation {
            NumberAnimation { target: ventanaLogo; property: "opacity"; to: 0; duration: 400; easing.type: Easing.InCubic }
            NumberAnimation { target: ventanaLogo; property: "y"; to: (raiz.height - raiz.logoAlto) / 2 - 30 * raiz.s; duration: 400; easing.type: Easing.InCubic }
        }
        ScriptAction { script: llegada.start() }
    }

    // Entrar: lo de entrar se va y el horizonte se recoge en una esfera en el centro; allí sigue el escritorio
    SequentialAnimation {
        id: salida
        ParallelAnimation {
            NumberAnimation { target: raiz; property: "verUi"; to: 0; duration: 400; easing.type: Easing.InCubic }
            NumberAnimation { target: esfera; property: "opacity"; to: 1; duration: 150 }
        }
        ParallelAnimation {
            NumberAnimation { target: fondo; property: "opacity"; to: 0; duration: 400 }
            NumberAnimation { target: esfera; property: "cx"; to: raiz.width / 2; duration: 900; easing.type: Easing.OutQuart }
            NumberAnimation { target: esfera; property: "cy"; to: raiz.height / 2; duration: 900; easing.type: Easing.OutQuart }
            NumberAnimation { target: esfera; property: "d"; to: 160 * raiz.s; duration: 900; easing.type: Easing.OutQuart }
        }
        ScriptAction { script: sddm.login(raiz.nombreUsuario, clave.text, sessionModel.lastIndex) }
    }
    // Contraseña mal: vuelta al horizonte y aviso en arena
    SequentialAnimation {
        id: vuelta
        ParallelAnimation {
            NumberAnimation { target: esfera; property: "cx"; to: raiz.hx; duration: 700; easing.type: Easing.OutQuart }
            NumberAnimation { target: esfera; property: "cy"; to: raiz.hy; duration: 700; easing.type: Easing.OutQuart }
            NumberAnimation { target: esfera; property: "d"; to: raiz.hd; duration: 700; easing.type: Easing.OutQuart }
            NumberAnimation { target: fondo; property: "opacity"; to: 1; duration: 500 }
        }
        NumberAnimation { target: esfera; property: "opacity"; to: 0; duration: 150 }
        NumberAnimation { target: raiz; property: "verUi"; to: 1; duration: 300 }
        ScriptAction { script: { temblor.restart(); clave.forceActiveFocus() } }
    }

    // Lee nombre y foto de la persona elegida (el modelo de SDDM no deja leer filas sueltas sin un Repeater)
    Repeater {
        model: userModel
        Item {
            required property int index
            required property string name
            required property string realName
            required property string icon
            Component.onCompleted: if (index === raiz.persona) raiz.elegir(name, realName, icon)
        }
    }
    function elegir(nombre, real, foto) {
        nombreUsuario = nombre
        nombreVisible = real !== "" ? real : nombre
        cara = foto
    }

    Column {
        id: reloj
        opacity: raiz.verUi
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.13
        spacing: 6 * raiz.s
        Text {
            id: hora
            anchors.horizontalCenter: parent.horizontalCenter
            color: "#FFFFFF"
            font { family: raiz.letra; pixelSize: 132 * raiz.s; weight: Font.Medium; letterSpacing: -0.03 * 132 * raiz.s }
        }
        Text {
            id: fecha
            anchors.horizontalCenter: parent.horizontalCenter
            color: "#8FA1B3"
            font { family: raiz.mono; pixelSize: 13 * raiz.s * 1.2; weight: Font.Medium; letterSpacing: 0.1 * 13 * raiz.s * 1.2; capitalization: Font.AllUppercase }
        }
        Timer {
            interval: 1000; running: true; repeat: true; triggeredOnStart: true
            onTriggered: {
                const ahora = new Date()
                // 12 horas con «a. m.»/«p. m.», como el reloj de la barra (la letra del idioma la pone Qt.locale())
                hora.text = Qt.locale().toString(ahora, "h:mm ap")
                fecha.text = ahora.toLocaleDateString(Qt.locale(), "dddd · d MMMM")
            }
        }
    }

    Column {
        id: entrada
        opacity: raiz.verUi
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.47
        spacing: 18 * raiz.s

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 96 * raiz.s; height: width; radius: width / 2
            color: "#121214"
            border.color: Qt.rgba(1, 1, 1, 0.28); border.width: 1
            clip: true
            // Su foto si la ha puesto; si no (la silueta genérica), su inicial
            readonly property bool propia: raiz.cara !== "" && raiz.cara.indexOf("/sddm/faces/") < 0
            Image {
                anchors.fill: parent; anchors.margins: 1
                source: parent.propia ? raiz.cara : ""
                fillMode: Image.PreserveAspectCrop
                visible: parent.propia && status === Image.Ready
            }
            Text {
                anchors.centerIn: parent
                visible: !parent.propia
                text: raiz.nombreVisible.charAt(0).toUpperCase()
                color: "#FFFFFF"
                font { family: raiz.letra; pixelSize: 40 * raiz.s; weight: Font.Bold }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: raiz.nombreVisible
            color: "#FFFFFF"
            font { family: raiz.letra; pixelSize: 22 * raiz.s; weight: Font.Medium }
        }
        Rectangle {
            id: campo
            anchors.horizontalCenter: parent.horizontalCenter
            width: 360 * raiz.s; height: 52 * raiz.s; radius: height / 2
            color: Qt.rgba(1, 1, 1, 0.08)
            border.color: raiz.mal ? "#D8C3A0" : (clave.activeFocus ? Qt.rgba(1, 1, 1, 0.6) : Qt.rgba(1, 1, 1, 0.28))
            border.width: 1.5
            Behavior on border.color { ColorAnimation { duration: 240 } }
            TextInput {
                id: clave
                anchors { fill: parent; leftMargin: 24 * raiz.s; rightMargin: 24 * raiz.s }
                verticalAlignment: TextInput.AlignVCenter
                echoMode: TextInput.Password
                passwordCharacter: "•"
                color: "#FFFFFF"
                font { family: raiz.letra; pixelSize: 19 * raiz.s; letterSpacing: 2 }
                focus: true
                clip: true
                onTextChanged: raiz.mal = false
                Keys.onReturnPressed: raiz.entrar()
                Keys.onEnterPressed: raiz.entrar()
            }
            Text {
                anchors { fill: parent; leftMargin: 24 * raiz.s }
                verticalAlignment: Text.AlignVCenter
                text: "Contraseña"
                color: Qt.rgba(1, 1, 1, 0.45)
                font { family: raiz.letra; pixelSize: 19 * raiz.s }
                visible: clave.text.length === 0
            }
            SequentialAnimation {
                id: temblor
                NumberAnimation { target: campo; property: "anchors.horizontalCenterOffset"; to: 10 * raiz.s; duration: 40 }
                NumberAnimation { target: campo; property: "anchors.horizontalCenterOffset"; to: -8 * raiz.s; duration: 70 }
                NumberAnimation { target: campo; property: "anchors.horizontalCenterOffset"; to: 4 * raiz.s; duration: 70 }
                NumberAnimation { target: campo; property: "anchors.horizontalCenterOffset"; to: 0; duration: 120; easing.type: Easing.OutQuart }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: raiz.mal ? "No es esa. Prueba otra vez." : "Intro para entrar"
            color: raiz.mal ? "#D8C3A0" : "#8FA1B3"
            font { family: raiz.mono; pixelSize: 13 * raiz.s; weight: Font.Medium; letterSpacing: 0.1 * 13 * raiz.s; capitalization: Font.AllUppercase }
        }
    }

    // Otras personas del equipo (solo si hay más de una)
    Row {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 190 * raiz.s }
        spacing: 14 * raiz.s
        opacity: raiz.verUi
        visible: userModel.count > 1
        Repeater {
            model: userModel
            Rectangle {
                required property int index
                required property string name
                required property string realName
                required property string icon
                width: 44 * raiz.s; height: width; radius: width / 2
                color: "#121214"
                border.color: index === raiz.persona ? "#FFFFFF" : Qt.rgba(1, 1, 1, 0.28)
                Text {
                    anchors.centerIn: parent
                    text: (realName || name).charAt(0).toUpperCase()
                    color: "#FFFFFF"
                    font { family: raiz.letra; pixelSize: 18 * raiz.s; weight: Font.Bold }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: { raiz.persona = index; raiz.elegir(name, realName, icon); clave.forceActiveFocus() }
                }
            }
        }
    }

    // Apagar y reiniciar, discretos, abajo a la derecha
    Row {
        anchors { right: parent.right; bottom: parent.bottom; margins: 32 * raiz.s }
        opacity: raiz.verUi
        spacing: 28 * raiz.s
        Repeater {
            model: [{ t: "Reiniciar", f: function () { sddm.reboot() }, v: sddm.canReboot },
                    { t: "Apagar", f: function () { sddm.powerOff() }, v: sddm.canPowerOff }]
            Text {
                required property var modelData
                visible: modelData.v
                text: modelData.t
                color: zona.containsMouse ? "#FFFFFF" : "#8FA1B3"
                font { family: raiz.mono; pixelSize: 13 * raiz.s; weight: Font.Medium; letterSpacing: 0.1 * 13 * raiz.s; capitalization: Font.AllUppercase }
                MouseArea { id: zona; anchors.fill: parent; hoverEnabled: true; onClicked: modelData.f() }
            }
        }
    }

    function entrar() {
        if (nombreUsuario === "" || salida.running || llegada.running) return
        salida.start()
    }
    Connections {
        target: sddm
        function onLoginFailed() {
            raiz.mal = true
            clave.text = ""
            vuelta.start()
        }
    }
    Component.onCompleted: raiz.primer ? logoPrimero.start() : llegada.start()
}
