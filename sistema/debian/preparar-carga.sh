#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# preparar-carga.sh ARQ · prepara en /srv/markai-carga-ARQ lo que la ISO lleva dentro para otra arquitectura
# (voz y buscador), dentro de un Debian 13 de esa arquitectura (con qemu si no es la de esta máquina).
# Los modelos del oído son los mismos en todas: se enlazan de los de /srv/markai-carga. Una vez por arquitectura (con internet).
# Uso: sudo bash preparar-carga.sh amd64
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
ARQ="$1"
ORIGEN="$(cd "$(dirname "$0")/.." && pwd)"   # sistema/
DESTINO=/srv/markai-carga-$ARQ
RAIZ=/srv/markai-raiz-$ARQ

# 1 · Un Debian 13 de esa arquitectura (solo para preparar; no va en la ISO)
if [[ ! -x "$RAIZ/usr/bin/python3" ]]; then
  debootstrap --arch="$ARQ" --include=python3,python3-venv,python3-pip,git,curl,ca-certificates,sudo,systemd \
    trixie "$RAIZ" http://deb.debian.org/debian >/dev/null
fi
cp /etc/resolv.conf "$RAIZ/etc/resolv.conf"
for d in proc sys dev; do mountpoint -q "$RAIZ/$d" || mount --bind "/$d" "$RAIZ/$d"; done
trap 'for d in dev sys proc; do umount "$RAIZ/$d" 2>/dev/null || true; done' EXIT
install -d "$RAIZ/tmp/markai"
cp "$ORIGEN"/{instalar-voz.sh,instalar-buscador.sh,searxng-settings.yml,searxng.service} "$RAIZ/tmp/markai/"

# 2 · Voz y buscador, compilados y descargados para esa arquitectura
chroot "$RAIZ" bash -c 'export DEBIAN_FRONTEND=noninteractive; apt-get install -y -q zstd >/dev/null
  [[ -d /usr/lib/markai/voz/py/sherpa_onnx ]] || bash /tmp/markai/instalar-voz.sh   # se rehace si le falta el detector
  [[ -d /usr/local/searxng/venv ]] || bash /tmp/markai/instalar-buscador.sh'
rm -rf "$DESTINO" && install -d "$DESTINO"/usr/{lib/markai,local/bin,local/lib}
cp -a "$RAIZ/usr/lib/markai/voz" "$DESTINO/usr/lib/markai/voz"
cp -a "$RAIZ/usr/local/searxng" "$DESTINO/usr/local/searxng"
find "$DESTINO/usr/local/searxng" -name __pycache__ -prune -exec rm -rf {} +

# 3 · Los modelos del oído (mismos archivos en todas las arquitecturas): enlaces, no copias.
#     La IA y llama-server ya no van aquí: la IA es la misma en todas y llama-server se compila dentro de la ISO.
for f in modelo.bin rapido.bin vad.onnx; do
  install -d "$DESTINO/usr/lib/markai/oido" && cp -l "/srv/markai-carga/usr/lib/markai/oido/$f" "$DESTINO/usr/lib/markai/oido/"
done
du -sh "$DESTINO"/usr/* 2>/dev/null
echo "Carga de $ARQ lista en $DESTINO."
