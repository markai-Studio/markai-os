#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Los formatos (fecha, hora, números, moneda…) siguen al idioma del sistema, no al teclado ni al país del instalador
# (JC 22/11, Asus con teclado italiano: el bloqueo decía «domenica 22 novembre 2026» con el sistema en español). El
# instalador pone los formatos del país de la zona horaria (o de la ubicación); con el sistema en español y los
# formatos de OTRO idioma (it_IT, en_US…), los formatos pasan a ser los del idioma del sistema (LANG).
# Solo ese caso: si LANG no es español, o los formatos ya son de algún español (es_CO, es_ES…), o son C/POSIX, no se
# toca nada. Mira /etc/default/locale (y /etc/locale.conf si es un archivo aparte). La región que alguien eligió a mano
# en Ajustes (~/.config/plasma-localerc; el instalador no la escribe) no se toca. Vale al volver a entrar.
# Uso: bash formatos-del-idioma.sh [RAIZ]     (RAIZ: el sistema instalado, para el instalador; vacío = este)
set -euo pipefail
RAIZ=${1:-}
F=$RAIZ/etc/default/locale
[[ -f $F ]] || exit 0
IDIOMA=$(sed -n 's/^LANG=//p' "$F" | tr -d "\"'" | tail -n 1)
[[ $IDIOMA =~ ^es_[A-Z]{2}(\.[A-Za-z0-9-]+)?(@[a-z]+)?$ ]] || exit 0
# un valor de formatos de otro idioma: xx_YY… con xx distinto de «es»
OTRO='[a-df-z][a-z]{1,2}_[A-Z]{2}[^"'"'"' ]*|e[a-rt-z][a-z]?_[A-Z]{2}[^"'"'"' ]*'
arreglar() {   # $1: archivo; $2: patrón de las claves que son formatos
  local a=$1 claves=$2
  [[ -f $a && ! -L $a ]] || return 0
  if grep -Eq "^($claves)=[\"']?($OTRO)[\"']?[[:space:]]*$" "$a"; then
    sed -E "s/^($claves)=[\"']?($OTRO)[\"']?[[:space:]]*$/\1=$IDIOMA/" "$a" > "$a.markai" && cat "$a.markai" > "$a"
    rm -f "$a.markai"
    echo "formatos: $a → $IDIOMA"
  fi
}
FORMATOS='LC_[A-Z_]+'
arreglar "$F" "$FORMATOS"
arreglar "$RAIZ/etc/locale.conf" "$FORMATOS"
exit 0
