// SPDX-License-Identifier: GPL-3.0-or-later
// Markai OS v3 · el protector de pantalla (Reposo.qml) como capa de Plasma: por encima de todo (también del dock y
// de la barra), con el teclado para él mientras se ve. Usa la parte QML de layer-shell-qt (la misma biblioteca que
// ya usa markai-cara desde C++), así no hace falta cambiar el programa compilado. Si esa importación no está en el
// equipo, este archivo no carga y Cara.qml usa Reposo.qml tal cual (pantalla completa normal).
import QtQuick
import org.kde.layershell 1.0 as LayerShell

Reposo {
    capa: true
    LayerShell.Window.scope: "markai-reposo"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
                               | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityExclusive
}
