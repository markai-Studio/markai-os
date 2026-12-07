#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prueba el filtro del ayudante sin instalar nada (modo simulado).
cd "$(dirname "$0")"
bien=0; total=0
caso() {  # caso "descripción" esperado(ok|no) args...
  local desc="$1" esperado="$2"; shift 2
  total=$((total + 1))
  if salida=$(MARKAI_SIMULAR=1 ./markai-apps "$@" 2>&1); then r=ok; else r=no; fi
  if [[ "$r" == "$esperado" ]]; then bien=$((bien + 1)); echo "✓ $desc → $salida"; else echo "✗ $desc → $salida"; fi
}
caso "instalar vlc (Ubuntu)" ok instalar vlc
caso "instalar VLC (Flathub)" ok instalar org.videolan.VLC
caso "quitar vlc" ok quitar vlc
caso "orden colada con ;" no instalar "vlc; rm -rf /"
caso "opción colada" no instalar "--allow-unauthenticated"
caso "archivo .deb suelto" no instalar ./malo.deb
caso "dirección web" no instalar https://web.com/app.deb
caso "dos nombres" no instalar vlc gimp
caso "acción rara" no purgar vlc
caso "sin nombre" no instalar
caso "actualizar" ok actualizar sistema
caso "controladores" ok controladores sistema
caso "acción inventada" no borrar sistema
echo; echo "$bien/$total bien"
[[ $bien -eq $total ]]
