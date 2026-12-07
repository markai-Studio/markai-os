#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Red de seguridad de los iconos de Preferencias (JC 30/11). Las secciones de Plasma 6, los equipos y estados, los lugares
# y las apps comunes tienen ya icono propio de Markai (iconos/propios/hacer.py). Si un programa de fuera trae una sección
# de Preferencias que aún no lo tiene («preferences-…»), KDE recortaría el nombre hasta «preferences-system» y saldría el
# engranaje genérico (lo que vio JC en el Asus): esa, y solo esa, se hereda de Breeze con su nombre. Nada que ya tenga
# Markai (en cualquier carpeta del tema) se pisa. Lo llaman crear-tema.sh (instalación) y la actualización. Sin Breeze,
# no hace nada.
M=${MARKAI_ICONOS:-/usr/share/icons/markai}
B=${MARKAI_BREEZE:-/usr/share/icons/breeze}
[[ -d $B && -d $M ]] || exit 0
mkdir -p "$M/apps"
for tam in 64 48 32 24 22 16 scalable; do
  D="$B/preferences/$tam"
  [[ -d $D ]] || continue
  for f in "$D"/*.svg; do
    [[ -e $f ]] || continue
    n=${f##*/}
    hay=
    for c in "$M"/*/; do
      if [[ -e $c$n || -L $c$n ]]; then hay=1; break; fi
    done
    [[ -n $hay ]] || cp -L "$f" "$M/apps/$n" 2>/dev/null || true
  done
done
