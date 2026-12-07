#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# carpetas-es.sh · las carpetas de cada persona en su idioma (Asus 17/11: el equipo instalado en español salió con
# Downloads, Documents, Pictures…). Uso: carpetas-es.sh IDIOMA [RAIZ]   (IDIOMA como es_CO.UTF-8; RAIZ, para probar)
#
# Por qué salían en inglés: las crea xdg-user-dirs la primera vez que la persona entra, traduciendo los nombres con el
# idioma de ese momento. Si no está instalado (no venía en la lista de la ISO) o la sesión arranca sin idioma, nadie
# escribe ~/.config/user-dirs.dirs y cada programa (el navegador, KDE, las capturas) se inventa la suya en inglés.
#
# Qué hace (solo para personas NUEVAS: nunca cambia ni renombra la carpeta de nadie que ya exista):
#   1. /etc/xdg/user-dirs.defaults con los nombres en español (valen aunque falte la traducción o el idioma).
#   2. /etc/skel con las carpetas y su user-dirs.dirs: quien se cree (en el instalador o en la sesión en vivo) ya nace
#      con Descargas, Documentos… y los programas las usan desde el primer momento.
#   3. Si /etc/skel traía «Desktop» (el acceso del instalador en la sesión en vivo), lo suyo pasa a «Escritorio».
set -euo pipefail
IDIOMA="${1:-es_CO.UTF-8}"; RAIZ="${2:-}"
case "$IDIOMA" in es*) ;; *) echo "carpetas-es: $IDIOMA no es español; se deja lo de serie"; exit 0 ;; esac

# clave de xdg-user-dirs → nombre en español (los de la traducción oficial de xdg-user-dirs)
CARPETAS="DESKTOP=Escritorio
DOWNLOAD=Descargas
TEMPLATES=Plantillas
PUBLICSHARE=Público
DOCUMENTS=Documentos
MUSIC=Música
PICTURES=Imágenes
VIDEOS=Vídeos"

install -d "$RAIZ/etc/xdg"
{ echo "# Markai OS: las carpetas de cada persona nueva, en español (los nombres van sin \$HOME/)"
  echo "$CARPETAS"; } > "$RAIZ/etc/xdg/user-dirs.defaults"

SKEL="$RAIZ/etc/skel"
install -d "$SKEL/.config"
{ echo "# Markai OS: las carpetas de siempre de esta persona (las lee xdg-user-dir y cada programa)"
  echo "$CARPETAS" | while IFS='=' read -r clave nombre; do echo "XDG_${clave}_DIR=\"\$HOME/$nombre\""; done
} > "$SKEL/.config/user-dirs.dirs"
# el idioma con que se pusieron: así nadie ofrece «renombrarlas» al inglés al entrar
echo "${IDIOMA%%.*}" > "$SKEL/.config/user-dirs.locale"
echo "$CARPETAS" | while IFS='=' read -r _ nombre; do install -d "$SKEL/$nombre"; done

if [[ -d "$SKEL/Desktop" && ! -L "$SKEL/Desktop" ]]; then
  cp -a "$SKEL/Desktop/." "$SKEL/Escritorio/"
  rm -rf "$SKEL/Desktop"
fi
echo "carpetas-es: carpetas en español para las personas nuevas"
