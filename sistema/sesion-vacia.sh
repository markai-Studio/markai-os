#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# sesion-vacia.sh · al encender, el escritorio empieza limpio (JC 20/11: «al reiniciar se abren otra vez 3-4 ventanas
# de Descargas que ya había cerrado»). Uso: sesion-vacia.sh [RAIZ]   (RAIZ, para probar)
#
# Plasma guarda las ventanas abiertas al apagar y las vuelve a abrir al entrar (ksmserverrc, loginMode). Lo más simple
# (JC prefiere lo simple): empezar siempre con la sesión vacía. Para todos por defecto (/etc/xdg/ksmserverrc) y, en
# quien ya tiene su propio ksmserverrc (lo crea Plasma al apagar), también ahí: el de cada persona manda sobre el de
# /etc/xdg. Solo se cambia la clave loginMode de [General]; lo demás del archivo (y su dueño y permisos) se queda.
# Volver atrás: la actualización guarda una copia antes (plantilla.sh, --deshacer la devuelve).
set -euo pipefail
RAIZ="${1:-}"

# poner loginMode=emptySession en [General] de un archivo .ini (lee por la entrada, escribe el nuevo por la salida)
AWK_SESION='
  function cierra() { if (en_general && !puesto) { print "loginMode=emptySession"; puesto = 1 } }
  /^[[:space:]]*\[.*\][[:space:]]*$/ {
    cierra()
    s = $0; gsub(/[[:space:]\[\]]/, "", s); en_general = (s == "General")
    print; next
  }
  en_general && $0 ~ /^[[:space:]]*loginMode[[:space:]]*=/ { if (!puesto) { print "loginMode=emptySession"; puesto = 1 } next }
  { print }
  END {
    cierra()
    if (!puesto) { if (NR > 0) print ""; print "[General]"; print "loginMode=emptySession" }
  }'

# el de /etc/xdg (de root): el mismo archivo, dueño y permisos no cambian
poner() {
  local f=$1 nuevo
  nuevo=$(mktemp)
  awk "$AWK_SESION" < "$f" > "$nuevo"
  if cmp -s "$f" "$nuevo"; then
    rm -f "$nuevo"; return 1
  fi
  cat "$nuevo" > "$f"
  rm -f "$nuevo"
}

# el de cada persona (revisión 20/11): su casa es suya y root no sigue enlaces dentro de ella. Antes se miraba «no es
# un enlace» y luego root escribía (cambiar el archivo por un enlace a /etc/… entre medias lo dejaba escribir ahí). Se
# abre cada parte de la ruta sin seguir enlaces (O_NOFOLLOW) y solo un archivo normal, de la misma persona dueña de la
# casa y sin otros nombres (enlace duro); se lee y se reescribe por ese mismo descriptor (dueño y permisos igual).
# Sale 0 si lo cambió, 1 si no hacía falta o no se toca.
poner_suyo() {
  AWK_SESION="$AWK_SESION" python3 -I - "$1" <<'PY'
import os, stat, subprocess, sys
casa = sys.argv[1]
SIN = os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
try:
    d_casa = os.open(casa, os.O_RDONLY | os.O_DIRECTORY | SIN)
    dueno = os.fstat(d_casa).st_uid
    d_conf = os.open(".config", os.O_RDONLY | os.O_DIRECTORY | SIN, dir_fd=d_casa)
    fd = os.open("ksmserverrc", os.O_RDWR | os.O_NONBLOCK | SIN, dir_fd=d_conf)
except OSError:
    sys.exit(1)
st = os.fstat(fd)
if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != dueno or os.fstat(d_conf).st_uid != dueno:
    sys.exit(1)
with os.fdopen(fd, "r+b") as f:
    viejo = f.read()
    nuevo = subprocess.run(["awk", os.environ["AWK_SESION"]], input=viejo, capture_output=True, check=True).stdout
    if nuevo == viejo:
        sys.exit(1)
    f.seek(0)
    f.write(nuevo)
    f.truncate()
PY
}

cambiados=0
G="$RAIZ/etc/xdg/ksmserverrc"
if [[ ! -e $G ]]; then
  install -d -m 755 "$RAIZ/etc/xdg"
  printf '# Markai OS: el escritorio empieza limpio, sin volver a abrir las ventanas de la vez anterior\n' > "$G"
  chmod 644 "$G"
fi
if poner "$G"; then cambiados=$((cambiados + 1)); fi
# quien ya tiene su carpeta personal: solo si ya tiene su ksmserverrc (no se crea ninguno con otro dueño)
for f in "$RAIZ"/home/*/.config/ksmserverrc; do
  [[ -f $f && ! -L $f ]] || continue
  if poner_suyo "${f%/.config/ksmserverrc}"; then cambiados=$((cambiados + 1)); fi
done
echo "sesion-vacia: $cambiados archivo(s) cambiados"
