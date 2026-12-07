#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Pruebas del oído siempre activo con audios de prueba (sin micrófono). Se ejecuta en la máquina de pruebas,
# con Markai OS montado. Fabrica las frases con la propia voz del sistema y las junta con silencios.
set -uo pipefail
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
REGISTRO=/var/lib/markai/registro/registro.jsonl
bien=0; mal=0
frase() { MARKAI_VOZ="$1" /usr/lib/markai/decir --guardar "$T/$2.wav" "$3"; }
juntar() {  # juntar salida.wav pieza1 pieza2… (a 16 kHz mono, con 2 s de silencio entre piezas)
  PYTHONPATH=/usr/lib/markai/voz/py python3 - "$@" <<'PY'
import sys, wave
import numpy as np
salida, piezas = sys.argv[1], sys.argv[2:]
datos = b""
for p in piezas:
    if p.startswith("silencio"):
        datos += b"\0\0" * 16000 * int(p[8:] or 2); continue
    w = wave.open(p); d = w.readframes(w.getnframes())
    if w.getframerate() != 16000:
        x = np.frombuffer(d, "<i2").astype(np.float32)
        n = int(len(x) * 16000 / w.getframerate())
        d = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype("<i2").tobytes()
    datos += d + b"\0\0" * 16000 * 2
o = wave.open(salida, "wb"); o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000); o.writeframes(datos)
PY
}
caso() {  # caso "nombre" audio.wav "texto que debe llegar al agente, o NADA"
  local antes; antes=$(wc -l < "$REGISTRO")
  MARKAI_SIN_PANTALLA=1 MARKAI_DEPURAR=1 MARKAI_ENTRADA="$2" timeout 300 /usr/lib/markai/escuchar --siempre >/dev/null 2>"$T/depuracion.txt"
  # Privacidad: ni la depuración escribe nada de lo que no era para Markai.
  if grep -q -i -E "tiempo|paseo|mañana|contaré" "$T/depuracion.txt"; then
    echo "✘ $1 · la depuración ha escrito una frase ajena"; mal=$((mal + 1))
  fi
  local pedidos; pedidos=$(tail -n +"$((antes + 1))" "$REGISTRO" | python3 -c '
import sys, json
for l in sys.stdin:
    e = json.loads(l)
    if e.get("evento") == "pedido": print(e["tarea"])')
  if [[ "$3" == NADA && -z "$pedidos" ]] || [[ "$3" != NADA && "${pedidos,,}" == *"${3,,}"* ]]; then
    echo "✔ $1"; bien=$((bien + 1))
  else
    echo "✘ $1 · esperaba «$3» · llegó «$pedidos»"; mal=$((mal + 1))
  fi
}
frase em_alex ajeno "Hoy hace muy buen tiempo, vamos a dar un paseo."
frase ef_dora parecido "Para qué quieres saber eso, ya te lo contaré mañana."
frase em_santa completo "Markai, crea una nota que diga llamar a mamá."
frase ef_dora solo "Markai."
frase em_alex pedido "Crea una nota que diga comprar huevos."
juntar "$T/1.wav" "$T/ajeno.wav" "$T/parecido.wav"
juntar "$T/2.wav" "$T/ajeno.wav" "$T/completo.wav"
juntar "$T/3.wav" "$T/solo.wav" "$T/pedido.wav"
juntar "$T/4.wav" "$T/pedido.wav"
caso "conversación ajena: no hace nada" "$T/1.wav" NADA
caso "«Markai, …» de corrido" "$T/2.wav" "llamar a"  # «mamá» a veces sale «Ma.» o sin tilde
caso "«Markai» y luego el pedido" "$T/3.wav" "comprar huevo"
caso "pedido sin nombre: no hace nada" "$T/4.wav" NADA
[[ -f "${MARKAI_VOZ_REAL:-}" ]] && caso "voz real de JC" "$MARKAI_VOZ_REAL" "comprar pan y leche"
echo "$bien bien, $mal mal"
[[ $mal -eq 0 ]]
