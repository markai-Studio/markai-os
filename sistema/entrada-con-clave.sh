#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# entrada-con-clave.sh · el equipo instalado pide la contraseña al entrar (JC 19/11: «al reiniciar entra sin pedir
# contraseña», un error de seguridad). Uso: entrada-con-clave.sh [RAIZ]   (RAIZ, para probar)
#
# Quita la entrada automática de SDDM: el «User=» y el «Relogin=» de cada [Autologin] de /etc/sddm.conf y de
# /etc/sddm.conf.d/*.conf (sin «User=», SDDM pide la contraseña). Lo demás (el tema, la sesión) no se toca. Y saca a
# las personas de los grupos de «entrar sin contraseña» (autologin, nopasswdlogin). Lo mismo que hace el instalador
# en un equipo nuevo (sistema/debian/calamares/modulos/markai/main.py, limpiar_entrada).
# La sesión de prueba del USB sigue entrando sola: esto solo se usa en el equipo instalado.
set -euo pipefail
RAIZ="${1:-}"
cambiados=0
for f in "$RAIZ/etc/sddm.conf" "$RAIZ"/etc/sddm.conf.d/*.conf; do
  [[ -f $f ]] || continue
  nuevo=$(mktemp)
  awk '
    /^[[:space:]]*\[.*\][[:space:]]*$/ { s = tolower($0); gsub(/[[:space:]\[\]]/, "", s) }
    s == "autologin" && tolower($0) ~ /^[[:space:]]*(user|relogin)[[:space:]]*=/ { next }
    { print }' "$f" > "$nuevo"
  if cmp -s "$f" "$nuevo"; then
    rm -f "$nuevo"
  else
    cat "$nuevo" > "$f"   # el mismo archivo (sus permisos y su dueño)
    rm -f "$nuevo"
    cambiados=$((cambiados + 1))
  fi
done
# Los grupos: solo en el equipo de verdad (gpasswd también cambia /etc/gshadow)
if [[ -z $RAIZ ]] && command -v gpasswd >/dev/null; then
  for g in autologin nopasswdlogin; do
    miembros=$( (getent group "$g" || true) | cut -d: -f4 | tr ',' ' ')   # el grupo puede no existir
    for u in $miembros; do gpasswd -d "$u" "$g" >/dev/null 2>&1 || true; done
  done
fi
echo "entrada-con-clave: $cambiados archivo(s) de la entrada cambiados"
