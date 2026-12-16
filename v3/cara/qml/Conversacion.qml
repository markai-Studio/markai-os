// SPDX-License-Identifier: GPL-3.0-or-later
// La conversación (una sola: la misma en la barra rápida, el panel lateral y el modo agente; maqueta 14/11).
// Arriba, el hilo (se desliza); abajo, fijo y siempre a la vista, lo que espera una decisión (Sí/No, una contraseña,
// un recordatorio). Al llegar un turno nuevo, la vista se ancla al principio de ese turno: una respuesta larga se lee
// desde el inicio y no «se va hacia arriba»; si hay más abajo, sale el botón «↓ Al final».
// Gasto: nada se recalcula al teclear; solo cuando cambia el alto del hilo (llega texto) o empieza un turno.
import QtQuick
import "Textos.js" as T

Item {
    id: c
    Tema { id: tema }   // los colores de Markai en claro y en oscuro, en vivo (Tema.qml)
    property var cara                    // Cara.qml: toque() y enviarClave()
    property var modelo                  // el ListModel de tarjetas (null = sin delegados: ventana oculta)
    property string modo: "panel"
    property bool escCierra: false       // la barra rápida: Esc la cierra también con el foco en un botón
    property real e: 1
    property real f: 1
    property int letra: 15
    property int desde: 0                // la barra: solo desde aquí (el último turno)
    property bool conPasos: true         // la barra cuenta los pasos en su propia caja
    property bool alFondo: true          // panel y modo agente: si el hilo es corto, pegado abajo (cerca del campo)
    readonly property real espacio: Math.round(letra * 1.1)
    // lo que ocuparía todo sin recortar (la barra crece hasta su tope con esto)
    readonly property real alturaNatural: pila.height + (fijas.height > 0 ? fijas.height + (pila.height > 0 ? espacio : 0) : 0)
    readonly property bool desborda: pila.height > lista.height + 1
    property bool siguiendo: true        // la vista sigue el inicio del turno nuevo (hasta que la persona desliza)

    function pendiente(clase, respondida) {
        return (clase === "pregunta" || clase === "clave" || clase === "alarma") && !respondida
    }
    // Empieza un turno (o se abre la ventana): seguir su inicio
    function anclar() { siguiendo = true; Qt.callLater(colocar) }
    function alFinal() { siguiendo = false; lista.contentY = Math.max(0, lista.contentHeight - lista.height) }
    function colocar() {
        if (!siguiendo) return
        const max = Math.max(0, lista.contentHeight - lista.height)
        let y = max
        if (modelo) {
            for (let i = modelo.count - 1; i >= 0; i--) {
                if (modelo.get(i).clase !== "yo") continue
                const it = rep.itemAt(i)
                if (it && it.visible) y = Math.min(pila.y + it.y, max)
                break
            }
        }
        lista.contentY = Math.max(0, y)
    }
    // JC 03/12 (2912h): «Copiar todo» → la conversación entera, en orden, «Tú:» / «Markai:». Sin los pasos sueltos
    // ni lo que lleva un código de confirmación
    function textoTodo() {
        const partes = []
        for (let i = 0; i < rep.count; i++) {
            const it = rep.itemAt(i)
            if (!it || it.privado || it.clase === "pasos") continue
            const s = it.textoEntero().trim()
            if (s.length) partes.push((it.esYo ? T.t("Tú: ") : "Markai: ") + s)
        }
        return partes.join("\n\n")
    }
    // Solo pruebas: escribe la contraseña en la tarjeta «clave» con ese id
    function probarClave(tid, texto) {
        for (let i = 0; i < rep2.count; i++) {
            const it = rep2.itemAt(i)
            if (it && it.tid === tid) it.probarClave(texto)
        }
    }

    Connections {
        target: c.modelo ?? null
        ignoreUnknownSignals: true
        function onRowsInserted(padre, primero, ultimo) {
            if (c.modelo.get(primero).clase === "yo") c.anclar()
        }
        function onRowsRemoved() { if (c.modelo.count === 0) c.anclar() }
    }
    onModeloChanged: anclar()

    Flickable {
        id: lista
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: Math.max(0, c.height - (fijas.height > 0 ? fijas.height + (pila.height > 0 ? c.espacio : 0) : 0))
        contentWidth: width
        contentHeight: Math.max(height, pila.height)
        clip: true
        interactive: pila.height > height
        boundsBehavior: Flickable.StopAtBounds
        onMovementStarted: c.siguiendo = false
        onContentHeightChanged: c.colocar()
        onHeightChanged: c.colocar()

        Column {
            id: pila
            width: lista.width
            y: c.alFondo ? Math.max(0, lista.height - height) : 0
            spacing: c.espacio
            Repeater {
                id: rep
                model: c.modelo
                Tarjeta {
                    required property int index
                    required property string tid
                    required clase
                    required texto
                    required progreso
                    required respondida
                    required red
                    required nota
                    required sobre
                    required property string detalleJ
                    required property string botonesJ
                    required property string qrJ
                    required maxFilas
                    visible: index >= c.desde && !c.pendiente(clase, respondida) && (c.conPasos || clase !== "pasos")
                    modo: c.modo
                    escCierra: c.escCierra
                    letra: c.letra
                    detalle: JSON.parse(detalleJ)
                    botones: JSON.parse(botonesJ)
                    qr: JSON.parse(qrJ)
                    width: pila.width
                    e: c.e; f: c.f
                    onToque: (accion, fila) => c.cara.toque(tid, accion, fila)
                    onClave: texto => c.cara.enviarClave(tid, red, texto)
                    conTodo: true
                    onCopiarTodo: copiar(c.textoTodo())
                }
            }
        }
    }

    // «↓ Al final»: solo si la persona no está viendo lo último
    Rectangle {
        id: botonFinal
        visible: lista.interactive && lista.contentY < lista.contentHeight - lista.height - 8
        width: textoFinal.implicitWidth + Math.round(c.letra * 1.6); height: Math.round(c.letra * 2)
        radius: height / 2
        anchors { horizontalCenter: lista.horizontalCenter; bottom: lista.bottom; bottomMargin: Math.round(c.letra * 0.6) }
        color: zonaFinal.containsMouse ? tema.vidrio(0.95) : tema.vidrio(0.90)
        border.color: tema.tinta(0.2); border.width: 1
        Text { id: textoFinal; anchors.centerIn: parent; text: T.t("↓  Al final"); color: tema.secundario
               font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(13, c.letra - 2) }
        MouseArea { id: zonaFinal; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: c.alFinal() }
    }

    // lo que espera una decisión: fijo abajo, siempre a la vista (al contestarse, pasa al hilo)
    Column {
        id: fijas
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        spacing: Math.round(c.letra * 0.6)
        Repeater {
            id: rep2
            model: c.modelo
            Item {
                id: hueco
                required property int index
                required property string tid
                required property string clase
                required property string texto
                required property real progreso
                required property bool respondida
                required property string red
                required property string nota
                required property string sobre
                required property string detalleJ
                required property string botonesJ
                required property string qrJ
                required property int maxFilas
                readonly property bool activa: c.pendiente(clase, respondida)
                function probarClave(t) { if (carga.item) carga.item.probarClave(t) }
                visible: activa
                width: fijas.width
                height: activa && carga.item ? carga.item.height : 0
                Loader {
                    id: carga
                    width: parent.width
                    active: hueco.activa
                    sourceComponent: Tarjeta {
                        modo: c.modo
                        escCierra: c.escCierra
                        letra: c.letra
                        e: c.e; f: c.f
                        clase: hueco.clase
                        texto: hueco.texto
                        progreso: hueco.progreso
                        respondida: hueco.respondida
                        red: hueco.red
                        nota: hueco.nota
                        sobre: hueco.sobre
                        maxFilas: hueco.maxFilas
                        detalle: JSON.parse(hueco.detalleJ)
                        botones: JSON.parse(hueco.botonesJ)
                        qr: JSON.parse(hueco.qrJ)
                        onToque: (accion, fila) => c.cara.toque(hueco.tid, accion, fila)
                        onClave: texto => c.cara.enviarClave(hueco.tid, hueco.red, texto)
                    }
                }
            }
        }
    }
}
