#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# markai-libre · instalador para Mac y Ubuntu.
# Pregunta antes de descargar o instalar nada. No pide contraseñas salvo las del propio sistema (sudo en Ubuntu).
set -euo pipefail

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.markai-libre"
TRABAJO="$HOME/MarkaiLibre"
SISTEMA="$(uname -s)"

pregunta() {  # pregunta "texto" → 0 si responde sí
  local r
  read -r -p "$1 (s/n): " r
  [[ "$r" =~ ^[sS] ]]
}

echo "== markai-libre · instalación =="

# 1 · Python (viene con Mac y Ubuntu)
if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Hace falta Python 3.10 o más nuevo. En Ubuntu: sudo apt install python3. En Mac: viene con las herramientas de Xcode."
  exit 1
fi

# 2 · Ollama, el programa que corre la IA en el equipo
if ! command -v ollama >/dev/null; then
  echo "Falta Ollama (gratis y de código abierto): es lo que hace funcionar la IA sin internet."
  if [[ "$SISTEMA" == "Darwin" ]]; then
    if command -v brew >/dev/null && pregunta "¿Lo instalo con Homebrew?"; then
      brew install ollama
    else
      echo "Descárgalo de https://ollama.com/download y vuelve a lanzar este instalador."
      exit 1
    fi
  else
    if pregunta "¿Lo instalo con el instalador oficial de ollama.com? (pedirá tu contraseña de Ubuntu)"; then
      curl -fsSL https://ollama.com/install.sh | sh
    else
      echo "Sin Ollama no hay IA local. Vuelve a lanzar el instalador cuando quieras."
      exit 1
    fi
  fi
fi

# 3 · Copiar el programa y crear la carpeta de trabajo
mkdir -p "$APP" "$TRABAJO"
cp "$ORIGEN"/agente/{agente.py,frenos.py,herramientas.py,fechas.py,equipo.py,servidor.py} "$APP/"
[[ -d "$ORIGEN/agente/web" ]] && cp -R "$ORIGEN/agente/web" "$APP/"
echo "Programa en $APP · tu carpeta de trabajo es $TRABAJO (el agente solo puede tocar lo que haya ahí)."

# 4 · Elegir la IA según el equipo
python3 "$APP/equipo.py"
MODELO="$(python3 -c "import sys; sys.path.insert(0, '$APP'); from equipo import revisar; p = revisar()['propuesta']; print(p['modelo'] if p else '')")"
if [[ -z "$MODELO" ]]; then
  echo "Seguimos sin IA local: podrás usar la IA grande con tu cuenta cuando haya internet."
elif ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$MODELO"; then
  echo "La IA $MODELO ya está en el equipo."
elif pregunta "¿Descargo $MODELO ahora?"; then
  (pgrep -x ollama >/dev/null || (ollama serve >/dev/null 2>&1 &) ; sleep 2)
  ollama pull "$MODELO"
else
  echo "Puedes descargarla luego con: ollama pull $MODELO"
fi
[[ -f "$APP/config.json" ]] || echo "{\"modelo\": \"$MODELO\", \"trabajo\": \"$TRABAJO\"}" > "$APP/config.json"

# 5 · Lanzador: un doble clic arranca Ollama (si hace falta) y el agente
cat > "$APP/markai" <<EOF
#!/usr/bin/env bash
pgrep -x ollama >/dev/null || (ollama serve >/dev/null 2>&1 &)
sleep 1
export MARKAI_MODELO="$MODELO" MARKAI_TRABAJO="$TRABAJO"
cd "$APP"
# Con un pedido escrito va por la terminal; sin nada, abre la pantalla en el navegador.
if [[ \$# -gt 0 ]]; then exec python3 agente.py "\$@"; else exec python3 servidor.py; fi
EOF
chmod +x "$APP/markai"

if [[ "$SISTEMA" == "Darwin" ]]; then
  ESCRITORIO="$HOME/Desktop"
  mkdir -p "$ESCRITORIO"
  printf '#!/usr/bin/env bash\nexec "%s/markai"\n' "$APP" > "$ESCRITORIO/Markai Libre.command"
  chmod +x "$ESCRITORIO/Markai Libre.command"
  echo "Listo: haz doble clic en «Markai Libre» en el escritorio."
else
  MENU="$HOME/.local/share/applications"
  mkdir -p "$MENU"
  cat > "$MENU/markai-libre.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Markai Libre
Comment=Agente local con frenos
Exec=$APP/markai
Terminal=true
Categories=Utility;
EOF
  echo "Listo: busca «Markai Libre» en tus aplicaciones."
fi
