#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# compilar-oido.sh · fabrica `liboido-whisper.so`: whisper.cpp + el puente `oido_whisper.c`, en una sola librería
# que el oído carga una vez (el modelo se queda en memoria). Sin cmake: solo g++/gcc, que es lo que hay en el
# banco de pruebas. En la ISO se puede hacer igual o con cmake (ver el informe de v3/voz).
#
# Uso: compilar-oido.sh <carpeta-fuente-whisper.cpp> <carpeta-destino>
#   MARKAI_ARCH="-march=..." cambia las instrucciones del procesador (por defecto, las del equipo que compila).
#   En un PC viejo sin AVX2 (i7-3537U) se compila en ESE equipo o con  MARKAI_ARCH="-march=ivybridge".
set -euo pipefail
W="$(cd "$1" && pwd)"
DESTINO="$2"
AQUI="$(cd "$(dirname "$0")" && pwd)"
OBJ="$(mktemp -d)"; trap 'rm -rf "$OBJ"' EXIT
mkdir -p "$DESTINO"

case "$(uname -m)" in
  aarch64) ARCH_DIR=arm;  ARCH="${MARKAI_ARCH:--mcpu=native}" ;;
  x86_64)  ARCH_DIR=x86;  ARCH="${MARKAI_ARCH:--march=native}" ;;
  *) echo "procesador no previsto: $(uname -m)" >&2; exit 1 ;;
esac

VERSION="$(for c in MAJOR MINOR PATCH; do sed -n "s/^set(WHISPER_VERSION_$c \([0-9]*\))/\1/p" "$W/CMakeLists.txt"; done | paste -sd.)"
sed -e "s/@GGML_VERSION@/${VERSION:-0}/" -e "s/@GGML_BUILD_COMMIT@/markai/" \
    "$W/ggml/src/ggml-version.h.in" > "$OBJ/ggml-version.h"

DEF="-D_GNU_SOURCE -D_XOPEN_SOURCE=600 -DNDEBUG -DGGML_SCHED_MAX_COPIES=4 -DGGML_USE_CPU -DGGML_USE_OPENMP
     -DGGML_USE_LLAMAFILE -DGGML_USE_CPU_REPACK -DWHISPER_VERSION=\"$VERSION\""
INC="-I$OBJ -I$W/include -I$W/ggml/include -I$W/ggml/src -I$W/ggml/src/ggml-cpu -I$W/src"
OPT="-O3 -fPIC -fopenmp -fvisibility=hidden $ARCH -Wno-unused-result"

S=$W/ggml/src
FUENTES=(
  $S/ggml.c $S/ggml.cpp $S/ggml-alloc.c $S/ggml-backend.cpp $S/ggml-backend-meta.cpp $S/ggml-opt.cpp
  $S/ggml-threading.cpp $S/ggml-quants.c $S/gguf.cpp $S/ggml-backend-reg.cpp $S/ggml-backend-dl.cpp
  $S/ggml-cpu/ggml-cpu.c $S/ggml-cpu/ggml-cpu.cpp $S/ggml-cpu/repack.cpp $S/ggml-cpu/hbm.cpp
  $S/ggml-cpu/quants.c $S/ggml-cpu/traits.cpp $S/ggml-cpu/binary-ops.cpp $S/ggml-cpu/unary-ops.cpp
  $S/ggml-cpu/vec.cpp $S/ggml-cpu/ops.cpp $S/ggml-cpu/llamafile/sgemm.cpp
  $S/ggml-cpu/arch/$ARCH_DIR/quants.c $S/ggml-cpu/arch/$ARCH_DIR/repack.cpp
  $W/src/whisper.cpp $W/src/aneforge/whisper-aneforge.cpp "$AQUI/oido_whisper.c"
)
for f in "$S"/ggml-cpu/amx/*.cpp "$S"/ggml-cpu/tiled/*.cpp; do [[ -f "$f" ]] && FUENTES+=("$f"); done

pids=()
for f in "${FUENTES[@]}"; do
  o="$OBJ/$(echo "$f" | md5sum | cut -c1-12).o"
  if [[ "$f" == *.c ]]; then
    gcc -std=gnu11 $OPT $DEF $INC -c "$f" -o "$o" &
  else
    g++ -std=gnu++17 $OPT $DEF $INC -c "$f" -o "$o" &
  fi
  pids+=($!)
  if (( ${#pids[@]} >= $(nproc) )); then wait "${pids[0]}"; pids=("${pids[@]:1}"); fi
done
for p in "${pids[@]}"; do wait "$p"; done
# Solo se exportan las tres funciones del puente.
cat > "$OBJ/exporta.map" <<'MAPA'
{ global: markai_cargar; markai_oir; markai_soltar; local: *; };
MAPA
g++ -shared -fopenmp -Wl,--version-script="$OBJ/exporta.map" -o "$DESTINO/liboido-whisper.so" "$OBJ"/*.o -lm -lpthread
echo "hecho: $DESTINO/liboido-whisper.so (whisper.cpp $VERSION)"
