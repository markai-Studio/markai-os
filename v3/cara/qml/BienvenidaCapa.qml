// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · la bienvenida y la guía (Bienvenida.qml) como capa de Plasma: por encima de todo (también del dock y
// de la barra de arriba), con el teclado para ella mientras se ve (Tab, Intro, Esc). Usa la parte QML de layer-shell-qt
// (como el protector, ReposoCapa.qml): no hace falta cambiar el programa compilado. Si esa importación no está en el
// equipo, este archivo no carga y Cara.qml usa Bienvenida.qml tal cual (pantalla completa normal).
import QtQuick
import org.kde.layershell 1.0 as LayerShell

Bienvenida {
    capa: true
    LayerShell.Window.scope: "markai-bienvenida"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
                               | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityExclusive
}
