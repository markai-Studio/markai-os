#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# hacer-iso.sh · crea la ISO de Markai OS a partir de la ISO oficial de Ubuntu (se lanza en Ubuntu, con sudo).
# Uso: sudo ./hacer-iso.sh ubuntu-26.04.1-desktop-arm64.iso markai-os.iso
# Mete en la ISO: el agente, la capa del sistema, Ollama, la IA pequeña, la voz, el oído y el buscador. Nada de esto se descarga al instalar.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
ENTRADA="$(realpath "$1")"; SALIDA="$(realpath -m "$2")"
ORIGEN="$(cd "$(dirname "$0")/.." && pwd)"
LIVEFS="${LIVEFS:-livefs-edit}"
TRABAJO="$(mktemp -d /var/tmp/markai-iso.XXXX)"
trap 'umount "$TRABAJO/iso" 2>/dev/null || true; rm -rf "$TRABAJO"' EXIT
CARGA="$TRABAJO/markai"

# 1 · La carga: lo nuestro + motor + IA + voz
install -d "$CARGA"/{ollama/bin,ollama/lib,modelos,voz}
cp -a "$ORIGEN/agente" "$ORIGEN/sistema" "$CARGA/"
find "$CARGA" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$CARGA/agente/registro" "$CARGA/agente/trabajo"
cp -a /usr/local/bin/ollama "$CARGA/ollama/bin/"
# Sin las librerías de tarjetas NVIDIA/AMD: ocupan casi 2 GB y la mayoría de equipos no las usan.
rsync -a --exclude 'cuda_*' --exclude 'rocm*' --exclude 'vulkan*' /usr/local/lib/ollama/ "$CARGA/ollama/lib/"
M=/usr/share/ollama/.ollama/models
install -d "$CARGA/modelos/manifests/registry.ollama.ai/library/qwen3.5" "$CARGA/modelos/blobs"
cp "$M/manifests/registry.ollama.ai/library/qwen3.5/4b" "$CARGA/modelos/manifests/registry.ollama.ai/library/qwen3.5/"
python3 -c "
import json, sys; m = json.load(open('$M/manifests/registry.ollama.ai/library/qwen3.5/4b'))
print('\n'.join(l['digest'].replace(':', '-') for l in [m['config']] + m['layers']))" | while read -r b; do cp "$M/blobs/$b" "$CARGA/modelos/blobs/"; done
cp -a /usr/lib/markai/voz/. "$CARGA/voz/"
# Oído: whisper.cpp + modelos small (fiable) y base (reconocer «Markai») + detector de voz
cp -a /usr/lib/markai/oido "$CARGA/oido"
# Buscador local (SearXNG) ya instalado: así funciona sin descargar nada. La clave se crea en cada equipo.
cp -a /usr/local/searxng "$CARGA/buscador"
find "$CARGA/buscador" -name __pycache__ -prune -exec rm -rf {} +
du -sh "$CARGA"

# 2 · Menú de arranque con nuestro nombre
install -d "$TRABAJO/iso"
mount -o loop,ro "$ENTRADA" "$TRABAJO/iso"
sed 's/menuentry "Try or Install Ubuntu"/menuentry "Instalar Markai OS (basado en Ubuntu)"/' "$TRABAJO/iso/boot/grub/grub.cfg" > "$TRABAJO/grub.cfg"
umount "$TRABAJO/iso"

# 3 · ISO nueva: menú, configuración del instalador y la carga en /markai
"$LIVEFS" "$ENTRADA" "$SALIDA" \
  --cp "$TRABAJO/grub.cfg" new/iso/boot/grub/grub.cfg \
  --add-autoinstall-config "${AUTOINSTALL:-$ORIGEN/sistema/autoinstall.yaml}" \
  --add-xorriso-args -V "Markai OS" -graft-points "/markai=$CARGA"
ls -lh "$SALIDA"
