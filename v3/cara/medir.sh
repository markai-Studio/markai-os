#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Mide markai-cara en la sesión gráfica: tiempo hasta verse, memoria y CPU (oculta, abierta quieta, escuchando).
#   bash medir.sh        (con nucleo_falso.py y markai-cara ya en marcha, en esta carpeta)
# Los números de una máquina virtual sin tarjeta gráfica (llvmpipe) NO son los del PC de destino.
cd "$(dirname "$0")"
LOG=${CARA_LOG:-/tmp/cara.log}
PID=$(pgrep -x markai-cara | head -1)
[ -n "$PID" ] || { echo "markai-cara no está en marcha"; exit 1; }
HZ=$(getconf CLK_TCK)
cpu() { awk '{print $14+$15}' /proc/$PID/stat; }
# % de un núcleo durante $1 segundos
medir_cpu() { local a b; a=$(cpu); sleep "$1"; b=$(cpu); awk -v a="$a" -v b="$b" -v hz="$HZ" -v s="$1" 'BEGIN{printf "%.2f", 100*(b-a)/hz/s}'; }
mem() { awk '/^Rss|^Pss:/{printf "%s %d MB  ", $1, $2/1024}' /proc/$PID/smaps_rollup; echo; }

./markai-cara --ocultar 2>/dev/null; sleep 1
echo "== Memoria (oculta)"; mem
echo "== CPU oculta, 60 s: $(medir_cpu 60) % de un núcleo"

echo "== Mostrar: de la orden (atajo) al primer fotograma, 20 veces"
for i in $(seq 20); do
  t=$(date +%s%3N)
  ./markai-cara --mostrar 2>/dev/null
  sleep 0.8
  l=$(grep "visible en" "$LOG" | tail -1)
  ms=$(echo "$l" | sed -E 's/.*visible en ([0-9]+) ms \(pedida ([0-9]+).*/\1 \2/')
  set -- $ms
  echo $(( $2 + $1 - t ))
  ./markai-cara --ocultar 2>/dev/null
  sleep 0.8
done | sort -n | awk '{a[NR]=$1} END {printf "   mediana %d ms · peor %d ms · mejor %d ms\n", a[int((NR+1)/2)], a[NR], a[1]}'

./markai-cara --mostrar 2>/dev/null; sleep 1.5
echo "== CPU abierta y quieta, 20 s: $(medir_cpu 20) %"
python3 nucleo_falso.py escena escucho; sleep 0.5
echo "== CPU escuchando (borde que late, esfera con ticks), 5 s: $(medir_cpu 5) %"
python3 nucleo_falso.py mandar '{"tipo":"estado","estado":"pienso"}'; sleep 0.5
echo "== CPU pensando (líquido y satélites), 5 s: $(medir_cpu 5) %"
python3 nucleo_falso.py mandar '{"tipo":"estado","estado":"reposo"}'
./markai-cara --ocultar 2>/dev/null; sleep 1
echo "== Memoria tras usarla"; mem
echo "== CPU oculta otra vez, 30 s: $(medir_cpu 30) %"
