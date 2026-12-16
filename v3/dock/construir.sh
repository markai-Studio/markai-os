#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Construye markai-dock (como v3/cara/construir.sh; mismas dependencias para construir, nada nuevo para usarlo:
# Qt 6, layer-shell-qt, KWindowSystem, Kirigami y el gestor de tareas de Plasma ya vienen con el escritorio).
#   sh construir.sh [carpeta-de-salida]
set -e
AQUI=$(cd "$(dirname "$0")" && pwd)
SAL=${1:-$AQUI}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
"/usr/lib/qt6/libexec/moc" "$AQUI/main.cpp" -o "$TMP/main.moc"
# shellcheck disable=SC2046
g++ -O2 -std=c++17 -fPIC -I"$TMP" -I/usr/include/KF6/KWindowSystem \
  $(pkg-config --cflags Qt6Quick Qt6DBus Qt6Network) \
  "$AQUI/main.cpp" -o "$SAL/markai-dock" \
  $(pkg-config --libs Qt6Quick Qt6DBus Qt6Network) -lKF6WindowSystem -lLayerShellQtInterface
strip "$SAL/markai-dock"
# La esfera es la misma de la barra (v3/cara/qml): se copia junto al dock con su líquido compilado. Y el vidrio de
# Markai (JC 24/11: uno solo para el panel, el modo agente, la barra y el dock).
mkdir -p "$SAL/qml"
[ "$SAL" = "$AQUI" ] || cp "$AQUI/qml/Dock.qml" "$AQUI/qml/Textos.js" "$SAL/qml/"
cp "$AQUI/../cara/qml/MarkaiEsfera.qml" "$AQUI/../cara/qml/Vidrio.qml" "$AQUI/../cara/qml/Tema.qml" "$SAL/qml/"
/usr/lib/qt6/bin/qsb --glsl "100 es,120,150" -o "$SAL/qml/esfera.frag.qsb" "$AQUI/../cara/qml/esfera.frag"
echo "listo: $SAL/markai-dock ($(du -k "$SAL/markai-dock" | cut -f1) KB)"
