#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# instalar-desde-iso.sh · lo lanza el instalador al final (late-commands), dentro del sistema recién instalado.
# Pone la IA (llama.cpp + la IA básica), la voz, el oído, el buscador y la capa de Markai OS. Todo viene en la ISO: no descarga nada.
set -euo pipefail
P="$(cd "$(dirname "$0")/.." && pwd)"   # /opt/markai-instalacion
# Copiar sin gastar espacio cuando se puede (enlaces duros, misma partición); si no, copia normal.
poner() { install -d "$2"; cp -al "$1/." "$2/" 2>/dev/null || cp -a "$1/." "$2/"; }

# 1 · La IA (llama.cpp y la IA básica; ya en la ISO). Su servicio lo pone montar-sistema.sh
poner "$P/llama" /usr/lib/markai/llama
poner "$P/ia" /usr/share/markai/ia
chmod -R a+rX /usr/lib/markai/llama /usr/share/markai/ia

# 2 · Voz (Kokoro) y oído (whisper.cpp)
poner "$P/voz" /usr/lib/markai/voz
[[ -d "$P/py" ]] && poner "$P/py" /usr/lib/markai/py   # plantillas de frases (hassil) y lo que necesitan
poner "$P/oido" /usr/lib/markai/oido

# 3 · Buscador local (SearXNG), sin internet
bash "$P/sistema/instalar-buscador.sh" --desde "$P/buscador"

# 4 · La capa de Markai OS (servicio, acciones, saludo, carpeta de cada persona)
MARKAI_MODELO= bash "$P/sistema/montar-sistema.sh"

# 5 · Se borra la copia de instalación
rm -rf "$P"
echo "Markai OS instalado."
