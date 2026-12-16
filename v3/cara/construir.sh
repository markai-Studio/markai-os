#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Construye markai-cara (Debian 13). Solo para construir hacen falta:
#   g++ qt6-base-dev qt6-declarative-dev liblayershellqtinterface-dev libkf6windowsystem-dev qt6-shader-baker
# Para usarlo no hace falta nada nuevo: Qt 6, layer-shell-qt y KWindowSystem ya vienen con Plasma.
#   sh construir.sh [carpeta-de-salida]     (por defecto, esta misma carpeta)
#   MARKAI_CARA_PRUEBAS=1 sh construir.sh   → markai-cara-prueba: la única que lee MARKAI_CARA_QML, MARKAI_NUCLEO y
#                                             MARKAI_CARA_* (revisión de seguridad 28/11, H1; la instalada, nunca)
set -e
AQUI=$(cd "$(dirname "$0")" && pwd)
SAL=${1:-$AQUI}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
MOC=/usr/lib/qt6/libexec/moc
QSB=/usr/lib/qt6/bin/qsb

"$MOC" "$AQUI/main.cpp" -o "$TMP/main.moc"
NOMBRE=markai-cara
DEFINIR=
if [ "${MARKAI_CARA_PRUEBAS:-0}" = 1 ]; then NOMBRE=markai-cara-prueba; DEFINIR=-DMARKAI_CARA_DE_PRUEBA; fi
# shellcheck disable=SC2046
g++ -O2 -std=c++17 -fPIC $DEFINIR -I"$TMP" -I/usr/include/KF6/KWindowSystem \
  $(pkg-config --cflags Qt6Quick Qt6DBus Qt6Network) \
  "$AQUI/main.cpp" -o "$SAL/$NOMBRE" \
  $(pkg-config --libs Qt6Quick Qt6DBus Qt6Network) -lKF6WindowSystem -lLayerShellQtInterface
strip "$SAL/$NOMBRE"

# La interfaz va junto al programa (qml/); el líquido de la esfera se compila a .qsb.
if [ "$SAL" != "$AQUI" ]; then
  mkdir -p "$SAL/qml/protectores"
  cp "$AQUI"/qml/*.qml "$AQUI"/qml/*.js "$AQUI"/qml/*.frag "$SAL/qml/"
  cp "$AQUI"/qml/protectores/* "$SAL/qml/protectores/"   # los vídeos e imágenes de los protectores (JC 22/11)
fi
"$QSB" --glsl "100 es,120,150" -o "$SAL/qml/esfera.frag.qsb" "$AQUI/qml/esfera.frag"
"$QSB" --glsl "100 es,120,150" -o "$SAL/qml/aura.frag.qsb" "$AQUI/qml/aura.frag"
# el agua del protector Onde (JC 22/11): si no compilara, Onde sale con su vídeo (no se para la fábrica por eso)
"$QSB" --glsl "100 es,120,150" -o "$SAL/qml/onde.frag.qsb" "$AQUI/qml/onde.frag" \
  || echo "aviso: onde.frag no compiló; el protector Onde irá con su vídeo" >&2
echo "listo: $SAL/$NOMBRE ($(du -k "$SAL/$NOMBRE" | cut -f1) KB)"
