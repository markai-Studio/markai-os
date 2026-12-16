// SPDX-License-Identifier: GPL-3.0-or-later
/* Markai OS · lo que se ve mientras se instala (kit, 3.2): frases cortas de lo que hará el agente, con los dibujos
   del kit. El texto va aparte del dibujo para poder traducirlo. */
import QtQuick 2.15
import calamares.slideshow 1.0
import "Textos.js" as T

Presentation {
    id: presentacion
    function nextSlide() { presentacion.goToNextSlide() }
    Timer { interval: 8000; running: presentacion.activatedInCalamares; repeat: true; onTriggered: nextSlide() }

    Rectangle { anchors.fill: parent; color: "#000000"; z: -1 }

    component Diapositiva: Slide {
        property string dibujo
        property string frase
        property string detalle
        Image {
            id: imagen
            source: dibujo
            width: Math.min(parent.width, 800)
            fillMode: Image.PreserveAspectFit
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.verticalCenter
            anchors.bottomMargin: 10
        }
        Text {
            id: titulo
            anchors.top: imagen.bottom; anchors.topMargin: 18
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.85; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
            text: frase
            color: "#FFFFFF"
            font.family: "Schibsted Grotesk"; font.pixelSize: 30; font.weight: Font.Bold
        }
        Text {
            anchors.top: titulo.bottom; anchors.topMargin: 12
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.7; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
            text: detalle
            color: "#8FA1B3"
            font.family: "Schibsted Grotesk"; font.pixelSize: 18
        }
    }

    Diapositiva {
        dibujo: "dibujo-1.png"
        frase: T.t("Tu agente trabaja solo.")
        detalle: T.t("Le escribes lo que necesitas, o se lo dictas, y lo hace. Lo básico, también sin internet.")
    }
    Diapositiva {
        dibujo: "dibujo-2.png"
        frase: T.t("Solo te pregunta lo que importa.")
        detalle: T.t("Lo delicado, como lo que cuesta dinero o sale en tu nombre, siempre lo decides tú.")
    }
    Diapositiva {
        dibujo: "dibujo-3.png"
        frase: T.t("Si algo no va: Deshacer.")
        detalle: T.t("Todo lo que hace se puede dar marcha atrás.")
    }
}
