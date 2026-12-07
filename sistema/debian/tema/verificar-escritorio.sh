#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# verificar-escritorio.sh · se ejecuta en el equipo de verdad (sesión de escritorio abierta, sin sudo) y dice en
# castellano si el escritorio de Markai OS va como debe: con qué dibuja, qué efectos tiene, cuánto gasta en reposo y
# cuántas imágenes por segundo saca. Cada prueba dice PASA o NO PASA. Solo mira; lo único que toca es encender el
# contador de imágenes 10 segundos y abrir y cerrar el lanzador (todo vuelve como estaba).
#   verificar-escritorio            todo (unos 70 s)
#   verificar-escritorio --rapido   sin las medidas de 30 s ni el contador
set -uo pipefail
export LC_ALL=C.UTF-8
RAPIDO=0; [[ "${1:-}" == "--rapido" ]] && RAPIDO=1
UMBRAL_REPOSO=10   # % de UN núcleo, kwin_wayland + plasmashell juntos, sin tocar nada
SEGUNDOS=30
pasa=0; falla=0
ok()  { printf '  PASA     %s\n' "$*"; pasa=$((pasa + 1)); }
mal() { printf '  NO PASA  %s\n' "$*"; falla=$((falla + 1)); }
dato(){ printf '           %s\n' "$*"; }
Q=$(command -v qdbus6 || command -v qdbus || true)
kwin() { [[ -n "$Q" ]] && "$Q" org.kde.KWin "$@" 2>/dev/null; }

echo "Markai OS · prueba del escritorio · $(date '+%d/%m/%Y %H:%M') · $(hostname)"
echo
echo "1 · El equipo"
modelo=$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ *//')
dato "procesador: ${modelo:-$(lscpu 2>/dev/null | awk -F: '/Model name|Nombre del modelo/ {gsub(/^ +/, "", $2); print $2; exit}')}"
fisicos=$(for c in /sys/devices/system/cpu/cpu[0-9]*/topology; do echo "$(cat $c/physical_package_id)-$(cat $c/core_id)"; done 2>/dev/null | sort -u | wc -l)
dato "núcleos físicos: $fisicos · hilos: $(nproc)"
dato "memoria: $(awk '/MemTotal/ {printf "%.1f GB", $2/1048576}' /proc/meminfo)"
for c in /sys/class/drm/card[0-9]; do
  [[ -e "$c/device/driver" ]] && dato "tarjeta $(basename "$c"): controlador $(basename "$(readlink -f "$c/device/driver")")"
done
if grep -qw nomodeset /proc/cmdline; then mal "el arranque lleva «nomodeset»: la gráfica no se usa (quitarlo de GRUB)"; else ok "el arranque no desactiva la gráfica (sin nomodeset)"; fi
# JC 20/11 («todo se ve muy grande, como un Windows sin el driver de video»): resolución nativa y escala con sitio
if [[ -x /usr/lib/markai/v3/sistema/escala ]] && command -v kscreen-doctor >/dev/null; then
  pantalla=$(/usr/lib/markai/v3/sistema/escala --ver 2>&1)
  while IFS= read -r l; do [[ $l == escala:* ]] && dato "${l#escala: }"; done <<<"$pantalla"
  if [[ $(tail -n1 <<<"$pantalla") == "nada que cambiar" ]]; then ok "la pantalla va a su resolución y con una escala que deja sitio"
  else mal "la pantalla está por debajo de su resolución o con demasiada escala (arreglo: $(tail -n1 <<<"$pantalla"))"; fi
fi

echo
echo "2 · Con qué dibuja KWin"
info=$(kwin /KWin supportInformation || true)
if [[ -z "$info" ]]; then
  mal "no se puede hablar con KWin (¿se ejecuta dentro de la sesión de escritorio?)"
else
  render=$(grep -m1 'OpenGL renderer string' <<<"$info" | cut -d: -f2- | sed 's/^ *//')
  tipo=$(grep -m1 'Compositing Type' <<<"$info" | cut -d: -f2- | sed 's/^ *//')
  dato "compositor: ${tipo:-?} · renderizador: ${render:-?}"
  dato "$(grep -m1 'OpenGL version string' <<<"$info" | sed 's/^ *//')"
  if grep -qiE 'llvmpipe|softpipe|swrast|lavapipe' <<<"$render" || [[ "$tipo" != *OpenGL* ]]; then
    mal "dibuja POR SOFTWARE: todo lo pinta la CPU. Hay que arreglar la gráfica antes de juzgar el aspecto"
  else
    ok "dibuja con la tarjeta gráfica ($render)"
  fi
fi

echo
echo "3 · Efectos"
decision=$("${EFECTOS:-/usr/lib/markai/efectos}" --explicar 2>/dev/null || echo "?")
dato "Markai decidió: $(head -1 <<<"$decision")"
tail -n +2 <<<"$decision" | while IFS= read -r l; do dato "$l"; done
cargados=$(kwin /Effects org.freedesktop.DBus.Properties.Get org.kde.kwin.Effects loadedEffects | tr '\n' ' ')
dato "cargados: ${cargados:-ninguno}"
[[ "$(kwin /Effects org.kde.kwin.Effects.isEffectSupported blur)" == true ]] && ok "el desenfoque está soportado" || mal "el desenfoque no está soportado"
if [[ "$(head -1 <<<"$decision")" == completos ]]; then
  for e in blur contrast scale squash slide slidingpopups; do
    [[ " $cargados " == *" $e "* ]] && ok "efecto «$e» cargado" || mal "efecto «$e» NO cargado (debería, con efectos completos)"
  done
else
  [[ " $cargados " != *" blur "* ]] && ok "sin desenfoque (efectos ligeros)" || mal "desenfoque cargado con efectos ligeros"
fi
# JC 30/11: con el cristal claro (esquema MarkaiClaro), su estilo de Plasma y sus temas de Kvantum
claro=$([[ "$(kreadconfig6 --file kdeglobals --group General --key ColorScheme 2>/dev/null)" == MarkaiClaro ]] && echo Claro)
quiero_tema=$([[ -n $claro ]] && echo markai-claro || echo markai)
tema=$(kreadconfig6 --file plasmarc --group Theme --key name 2>/dev/null || echo ?)
[[ "$tema" == "$quiero_tema" ]] && ok "estilo de Plasma: $tema (cristal)" || mal "estilo de Plasma: $tema (debería ser $quiero_tema)"
# JC 26/11: el vidrio en las ventanas (Kvantum) según los efectos: «Markai» con desenfoque, «MarkaiLigero» sin él
# (en claro, «MarkaiClaro» y «MarkaiClaroLigero»)
estilo=$(kreadconfig6 --file kdeglobals --group KDE --key widgetStyle 2>/dev/null)
kvtema=$(kreadconfig6 --file "$HOME/.config/Kvantum/kvantum.kvconfig" --group General --key theme 2>/dev/null)
quiero=$([[ "$(head -1 <<<"$decision")" == completos ]] && echo "Markai$claro" || echo "Markai${claro}Ligero")
[[ "${estilo,,}" == kvantum ]] && ok "estilo de las ventanas: Kvantum (el vidrio de Markai)" || mal "estilo de las ventanas: ${estilo:-?} (debería ser kvantum)"
[[ "$kvtema" == "$quiero" ]] && ok "tema de las ventanas: $kvtema" || mal "tema de las ventanas: ${kvtema:-ninguno} (con estos efectos, $quiero)"
dato "barra de título: $(kreadconfig6 --file kdeglobals --group Colors:Header --key BackgroundNormal 2>/dev/null) (66 % = 10,13,23,168; 93 % = 10,13,23,237; claro 56 % = 250,251,254,143)"
animacion=$(kreadconfig6 --file kdeglobals --group KDE --key AnimationDurationFactor 2>/dev/null)
dato "velocidad de las animaciones: ${animacion:-1} (1 = la de serie; menos = más rápidas)"

# CPU de kwin_wayland + plasmashell durante N segundos, en % de un núcleo (de /proc: no hace falta ningún programa)
cpu() {
  local pids t0=0 t1=0 p hz
  hz=$(getconf CLK_TCK)
  pids=$(pgrep -u "$(id -u)" -x 'kwin_wayland|plasmashell' | tr '\n' ' ')
  for p in $pids; do t0=$((t0 + $(awk '{print $14 + $15}' "/proc/$p/stat"))); done
  sleep "$1"
  for p in $pids; do t1=$((t1 + $(awk '{print $14 + $15}' "/proc/$p/stat" 2>/dev/null || echo 0))); done
  awk -v d=$((t1 - t0)) -v hz="$hz" -v s="$1" 'BEGIN {printf "%.1f", 100 * d / hz / s}'
}

echo
echo "4 · Gasto en reposo"
if [[ $RAPIDO == 1 ]]; then
  dato "(saltado con --rapido)"
else
  echo "           No toques el ratón ni el teclado durante $SEGUNDOS segundos…"
  r=$(cpu $SEGUNDOS)
  if awk -v r="$r" -v u=$UMBRAL_REPOSO 'BEGIN {exit !(r < u)}'; then
    ok "en reposo, kwin_wayland + plasmashell gastan el $r % de un núcleo (límite $UMBRAL_REPOSO %)"
  else
    mal "en reposo, kwin_wayland + plasmashell gastan el $r % de un núcleo (límite $UMBRAL_REPOSO %)"
  fi
  # Con movimiento: el lanzador (cristal + desenfoque + deslizar) abierto y cerrado 5 veces en 10 s. Solo es un dato.
  ( for _ in 1 2 3 4 5; do
      "$Q" org.markai.Cara /Cara org.markai.Cara.Apps >/dev/null 2>&1; sleep 1   # la pantalla de aplicaciones (14/11)
      "$Q" org.markai.Cara /Cara org.markai.Cara.Apps >/dev/null 2>&1; sleep 1
    done ) &
  r=$(cpu 10); wait
  dato "abriendo y cerrando el lanzador 5 veces: $r % de un núcleo (dato, sin límite)"
  # JC 26/11: lo que cuesta el vidrio de las ventanas. Dolphin (de vidrio) abierto y movido 10 s de lado a lado por un
  # guion de KWin, con el desenfoque y sin él (se apaga solo esos 10 s y vuelve). Si con desenfoque gasta mucho más,
  # este equipo va mejor con «ligeros» (el mismo vidrio como un velo, sin desenfoque).
  if [[ -n "$Q" ]] && command -v dolphin >/dev/null; then
    G=$(mktemp -d)
    cat > "$G/mover.qml" <<'MOVER'
import QtQuick
import org.kde.kwin
Item {
    property var w: Workspace.activeWindow
    property int n: 0
    property rect g0
    Timer {
        interval: 16; repeat: true; running: true
        onTriggered: {
            if (!w) return
            if (n === 0) g0 = w.frameGeometry
            n++
            w.frameGeometry = Qt.rect(g0.x + Math.round(160 * Math.sin(n / 18)), g0.y, g0.width, g0.height)
            if (n > 600) { w.frameGeometry = g0; running = false }
        }
    }
}
MOVER
    dolphin --new-window "$HOME" >/dev/null 2>&1 & DOLPHIN=$!
    sleep 4
    mover() {   # mueve la ventana activa 10 s y dice el gasto de kwin_wayland + plasmashell
      local id
      id=$("$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.loadDeclarativeScript "$G/mover.qml" "markai-mover-$1" 2>/dev/null)
      [[ -n $id ]] && "$Q" org.kde.KWin "/Scripting/Script$id" org.kde.kwin.Script.run >/dev/null 2>&1
      cpu 10
      "$Q" org.kde.KWin /Scripting org.kde.kwin.Scripting.unloadScript "markai-mover-$1" >/dev/null 2>&1
    }
    con=$(mover con)
    if [[ " $cargados " == *" blur "* ]]; then
      kwin /Effects org.kde.kwin.Effects.unloadEffect blur >/dev/null
      sin=$(mover sin)
      kwin /Effects org.kde.kwin.Effects.loadEffect blur >/dev/null
      dato "moviendo una ventana de vidrio 10 s: $con % de un núcleo con desenfoque, $sin % sin él"
      if awk -v c="$con" -v s="$sin" 'BEGIN {exit !(c - s > 40)}'; then
        mal "el desenfoque cuesta más de 40 puntos al mover ventanas: mejor «ligeros» en este equipo (echo ligeros > ~/.config/markai-efectos)"
      else
        ok "el desenfoque de las ventanas cuesta poco en este equipo ($con % frente a $sin %)"
      fi
    else
      dato "moviendo una ventana (velo sin desenfoque) 10 s: $con % de un núcleo"
    fi
    kill "$DOLPHIN" 2>/dev/null; rm -rf "$G"
  fi
fi

echo
echo "5 · Imágenes por segundo"
if [[ $RAPIDO == 1 || -z "$Q" ]]; then
  dato "(saltado)"
else
  if [[ "$(kwin /Effects org.kde.kwin.Effects.loadEffect showfps)" == true ]]; then
    echo "           Arriba a la izquierda sale un contador 10 segundos. Mueve una ventana mientras tanto."
    sleep 10
    kwin /Effects org.kde.kwin.Effects.unloadEffect showfps >/dev/null
    if [[ -t 0 ]]; then
      read -r -p "           ¿Qué número veías al mover la ventana? (Intro si no lo viste) " fps
      if [[ "$fps" =~ ^[0-9]+$ ]]; then
        if (( fps >= 50 )); then ok "$fps imágenes por segundo moviendo una ventana (mínimo 50)"; else mal "$fps imágenes por segundo moviendo una ventana (mínimo 50)"; fi
      else dato "sin dato de imágenes por segundo"; fi
    fi
  else
    dato "el contador de imágenes (showfps) no se pudo encender aquí"
  fi
fi

echo
echo "Resultado: $pasa PASA · $falla NO PASA"
[[ $falla == 0 ]]
