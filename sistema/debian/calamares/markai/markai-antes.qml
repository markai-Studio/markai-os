// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · página «Tus archivos», antes de elegir disco (corrección del 30/10: el instalador borró las fotos de
   JC). Dice bien grande qué hay en cada disco y qué pasa si se borra. Los datos los escribe discos-instalador.py. */
import QtQuick 2.15
import QtQuick.Layouts 1.15
import "discos.js" as Discos

Rectangle {
    id: pagina
    color: "#FFFFFF"
    readonly property bool sabido: Discos.discos !== null   // null: no se pudo mirar (se avisa igual)
    readonly property var discos: Discos.discos || []
    // Doble arranque (28/11): la partición de arranque (EFI) que ya hay, o el aviso si el equipo es UEFI y no hay
    readonly property bool uefi: Discos.uefi === true
    // las mismas reglas que el paso markai-esp: nunca la de una memoria USB
    readonly property var conEfi: discos.filter(function (d) { return d.efi && !d.extraible })
    readonly property var conDatos: discos.filter(function (d) { return d.ocupado_gb >= 1 || d.sistemas.length > 0 })

    function onActivate() {}
    function onLeave() {}

    function describir(d) {
        var partes = [d.tamano_gb + " GB"]
        if (d.sistemas.length) partes.push("con " + d.sistemas.join(" y "))
        if (d.ocupado_gb >= 1) partes.push(Math.round(d.ocupado_gb) + " GB ocupados")
        return partes.join(" · ")
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 48
        spacing: 18

        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: !pagina.sabido ? "Antes de elegir disco" : pagina.conDatos.length ? "Este computador ya tiene archivos." : "Los discos están vacíos."
            color: "#000000"
            font.family: "Schibsted Grotesk"; font.pixelSize: 40; font.weight: Font.Bold; font.letterSpacing: -0.8
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: pagina.conDatos.length > 0 || !pagina.sabido
            text: "Si en el paso siguiente eliges <b>«Borrar el disco»</b>, todo lo que hay en ese disco (fotos, documentos, "
                  + "programas) se pierde para siempre y no se puede recuperar.<br><br>"
                  + "Para conservarlo, elige <b>«Instalación paralela»</b> o usa otro disco. Si vas a borrar, "
                  + "copia antes lo que te importe a una memoria USB."
            textFormat: Text.StyledText
            color: "#000000"
            font.family: "Schibsted Grotesk"; font.pixelSize: 19
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: pagina.sabido && pagina.conDatos.length === 0
            text: "No hemos encontrado archivos en ellos. Puedes instalar Markai OS sin miedo a perder nada."
            color: "#000000"
            font.family: "Schibsted Grotesk"; font.pixelSize: 19
        }

        Repeater {
            model: pagina.discos
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 76
                radius: 16
                readonly property bool tiene: modelData.ocupado_gb >= 1 || modelData.sistemas.length > 0
                color: tiene ? "#FBF7F0" : "#F5F5F5"
                border.color: tiene ? "#D8C3A0" : "#E5E5E5"
                border.width: tiene ? 2 : 1
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 22
                    spacing: 4
                    Text {
                        text: (modelData.extraible ? "Disco externo · " : "Disco · ") + modelData.nombre
                        color: "#6A6A6A"
                        font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium
                        font.letterSpacing: 1.3; font.capitalization: Font.AllUppercase
                    }
                    Text {
                        text: pagina.describir(modelData)
                        color: "#000000"
                        font.family: "Schibsted Grotesk"; font.pixelSize: 20; font.weight: Font.Medium
                    }
                }
            }
        }
        Text {
            Layout.fillWidth: true
            Layout.topMargin: 6
            wrapMode: Text.WordWrap
            visible: pagina.sabido && pagina.uefi && pagina.discos.length > 0
            textFormat: Text.StyledText
            text: pagina.conEfi.length === 1
                  ? "<b>Arranque:</b> ya hay partición de arranque (EFI) en " + pagina.conEfi[0].efi + ". Markai OS la usa "
                    + "sin borrar nada y su menú de arranque incluye los sistemas que ya tienes. En «Manual» no hace falta marcarla: si el "
                    + "instalador avisa «No hay una partición del sistema EFI configurada», pulsa Aceptar y sigue."
                  : pagina.conEfi.length > 1
                  ? "<b>Arranque:</b> hay varias particiones de arranque (EFI): "
                    + pagina.conEfi.map(function (d) { return d.efi }).join(", ") + ". Markai OS usa la del disco donde lo "
                    + "instales. Si ese disco no tiene ninguna, en «Manual» marca la que quieras con el punto /boot/efi, sin formatearla."
                  : "<b>Ojo:</b> ningún disco tiene partición de arranque (EFI). «Borrar el disco» la crea sola. En «Manual», "
                    + "crea una de 300 MB, FAT32, con el punto de montaje /boot/efi."
            color: pagina.conEfi.length ? "#3A3A3A" : "#8A4B00"
            font.family: "Schibsted Grotesk"; font.pixelSize: 17
        }
        Item { Layout.fillHeight: true }
    }
}
