#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prepara la voz en /usr/lib/markai/voz. Se ejecuta UNA vez en la máquina donde se hace la ISO (necesita internet);
# la ISO copia el resultado y la persona que instala no descarga nada.
# - Kokoro-82M (conversación en directo, decisión de JC 26/10): Apache 2.0. Voces es, it, en.
# - Supertonic 3 (reserva): OpenRAIL-M, redistribuible; va su LICENSE junto al modelo.
# - sherpa-onnx (Apache-2.0): el detector ligero de «Markai» del oído (su modelo lo pone hacer-iso-debian.sh).
set -euo pipefail
VOZ=/usr/lib/markai/voz
TMP="$(mktemp -d /var/tmp/markai-voz.XXXX)"
trap 'rm -rf "$TMP"' EXIT
python3 -m venv "$TMP/venv"
TMPDIR="$TMP" "$TMP/venv/bin/pip" install -q --no-cache-dir --target "$TMP/py" supertonic kokoro-onnx sherpa-onnx==2.0.1
KOKORO=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
install -d "$TMP/kokoro"
curl -sSfL -o "$TMP/kokoro/kokoro-v1.0.int8.onnx" "$KOKORO/kokoro-v1.0.int8.onnx"
curl -sSfL -o "$TMP/kokoro/voices-v1.0.bin" "$KOKORO/voices-v1.0.bin"
PYTHONPATH="$TMP/py" "$TMP/venv/bin/python" - "$TMP/modelo" <<'EOF'
import sys
from supertonic.loader import download_model
download_model(sys.argv[1], "supertonic-3")
EOF
rm -rf "$VOZ" && install -d "$VOZ"
cp -a "$TMP/py" "$VOZ/py"
cp -a "$TMP/modelo" "$VOZ/modelo"
cp -a "$TMP/kokoro" "$VOZ/kokoro"
rm -rf "$VOZ/modelo/.cache" "$VOZ/modelo/img"
chmod -R a+rX "$VOZ"
du -sh "$VOZ"
