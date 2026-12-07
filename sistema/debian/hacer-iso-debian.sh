#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# hacer-iso-debian.sh · fabrica la ISO de Markai OS sobre Debian 13 + KDE con live-build (en una máquina Debian, con sudo).
# La capa de Markai va dentro del sistema en vivo: lo que se instala con Calamares ya es Markai OS, sin descargar nada.
# Uso: sudo ./hacer-iso-debian.sh [SALIDA.iso]        (PRUEBA=llave.pub añade SSH con esa llave: solo para probar)
#      Sin SALIDA: markai-os-3-pc.iso (PC) o markai-os-3-arm64.iso, en la carpeta actual.
# Antes, en esta misma máquina: instalar-voz.sh, instalar-buscador.sh y el oído (/srv/markai-carga). La IA la baja este script.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
ORIGEN="$(cd "$(dirname "$0")/../.." && pwd)"
# Procesador: el de esta máquina (arm64 en el banco de pruebas) o ARQ=amd64 para PC (preparar-carga.sh amd64 antes)
ARQ="${ARQ:-$(dpkg --print-architecture)}"
VERSION=3   # Markai OS 3 (la misma en os-release y en el instalador: marca-sistema.sh y calamares/markai/branding.desc)
SALIDA="$(realpath -m "${1:-markai-os-$VERSION-$([[ $ARQ == amd64 ]] && echo pc || echo "$ARQ").iso}")"
if [[ "$ARQ" == "$(dpkg --print-architecture)" ]]; then CARGA_DEFECTO=/srv/markai-carga; else CARGA_DEFECTO=/srv/markai-carga-$ARQ; fi
CARGA_PREVIA="${CARGA_PREVIA:-$CARGA_DEFECTO}"   # voz, buscador y modelos del oído ya preparados
TRABAJO=/srv/markai-iso
# Mercado: zona, idioma y teclado de partida (sesión en vivo e instalador). Solo aquí; se cambia por país,
# por ejemplo: ZONA=Europe/Rome IDIOMA=it_IT.UTF-8 TECLADO=it ./hacer-iso-debian.sh …
ZONA="${ZONA:-Europe/Madrid}"; IDIOMA="${IDIOMA:-es_ES.UTF-8}"; TECLADO="${TECLADO:-es}"
rm -rf "$TRABAJO" && install -d "$TRABAJO" && cd "$TRABAJO"

lb config \
  --distribution trixie --architectures "$ARQ" \
  --archive-areas "main contrib non-free non-free-firmware" \
  --bootloaders "$([[ $ARQ == amd64 ]] && echo grub-efi,syslinux || echo grub-efi)" --binary-images iso-hybrid \
  --debian-installer none \
  --iso-volume "Markai OS $VERSION" --iso-application "Markai OS $VERSION" --iso-publisher "Markai Studio" \
  --bootappend-live "boot=live components noroot quiet splash locales=$IDIOMA keyboard-layouts=$TECLADO timezone=$ZONA username=invitado user-fullname=Invitado hostname=markai" \
  --chroot-squashfs-compression-type zstd --chroot-squashfs-compression-level 6 >/dev/null

install -m 644 "$ORIGEN/sistema/debian/paquetes.list.chroot" config/package-lists/markai.list.chroot
# Arranque (sin esto el instalador no puede poner el menú en el disco): PC con BIOS antigua o UEFI, o ARM con UEFI
case "$ARQ" in
  amd64) printf '%s\n' grub-efi-amd64 grub-efi-amd64-bin grub-pc-bin efibootmgr intel-microcode amd64-microcode ;;
  arm64) printf '%s\n' grub-efi-arm64 grub-efi-arm64-bin efibootmgr ;;
esac > config/package-lists/arranque.list.chroot
printf 'ZONA=%s\nIDIOMA=%s\nTECLADO=%s\n' "$ZONA" "$IDIOMA" "$TECLADO" \
  | install -D -m 644 /dev/stdin config/includes.chroot/etc/markai/mercado   # lo lee marca-sistema.sh
# En vivo, sin administrador sin contraseña («noroot» arriba): solo el instalador se abre sin pedirla
install -D -m 755 "$ORIGEN/sistema/debian/1085-markai-instalador" config/includes.chroot/usr/lib/live/config/1085-markai-instalador

# La carga (misma forma que la de la ISO de Ubuntu: la monta instalar-desde-iso.sh). Con enlaces duros: no ocupa doble.
P=config/includes.chroot/opt/markai-instalacion
install -d "$P"/{ia,llama,voz,oido}
cp -a "$ORIGEN/agente" "$ORIGEN/sistema" "$ORIGEN/v3" "$P/"
find "$P" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$P/agente/registro" "$P/agente/trabajo" "$P/v3/pruebas" "$P/v3/cara/capturas" "$P/v3/nucleo/datos_prueba"
rm -f "$P"/v3/cara/markai-cara "$P"/v3/voz/liboido-whisper*.so   # se compilan dentro (gancho 8900), nunca los de esta máquina
# La IA (fase 1, JC 29/10): llama.cpp guarda en disco lo ya leído y la IA está lista segundos después de encender.
# Va la básica (Qwen3.5-2B, Apache-2.0, 1,3 GB); si el equipo da para más, Markai ofrece bajar la media o la alta.
# Versión fija y huella (las mismas que en agente/equipo.py). llama-server se compila dentro (gancho 8900).
IA=Qwen3.5-2B-Q4_K_M
IA_URL=https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/$IA.gguf
IA_SHA256=aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223
FUENTE=/srv/markai-fuentes/$IA.gguf
[[ -f "$FUENTE" ]] || { install -d /srv/markai-fuentes; wget -q -O "$FUENTE.parcial" "$IA_URL" && mv "$FUENTE.parcial" "$FUENTE"; }
echo "$IA_SHA256  $FUENTE" | sha256sum -c --quiet
cp -l "$FUENTE" "$P/ia/" 2>/dev/null || cp "$FUENTE" "$P/ia/"
LLAMA_VERSION=b11606
LLAMA_SHA256=626a24a61bd641985ccd7f83212b041526ae2e2d542c3f0f3b568ee9ba2ce1a3
FUENTE=/srv/markai-fuentes/llama.cpp-$LLAMA_VERSION.tar.gz
[[ -f "$FUENTE" ]] || wget -q -O "$FUENTE" "https://github.com/ggml-org/llama.cpp/archive/refs/tags/$LLAMA_VERSION.tar.gz"
echo "$LLAMA_SHA256  $FUENTE" | sha256sum -c --quiet
install -D -m 644 "$FUENTE" config/includes.chroot/opt/markai-fuentes/llama.tar.gz
# El oído: los modelos vienen de la carga; whisper-cli se compila DENTRO del sistema de la ISO (gancho 8900),
# desde su código fuente: así casa siempre con su Debian y su procesador (el de Ubuntu pedía GLIBC_2.43 y no arrancaba).
for f in modelo.bin rapido.bin vad.onnx; do cp -l "$CARGA_PREVIA/usr/lib/markai/oido/$f" "$P/oido/"; done
WHISPER_VERSION=1.9.5
WHISPER_SHA256=ff1a9053feb509ff9d7729703355541ae9690073a6b1c40eb692c962e0dc1720
FUENTE=/srv/markai-fuentes/whisper.cpp-$WHISPER_VERSION.tar.gz
[[ -f "$FUENTE" ]] || { install -d /srv/markai-fuentes; wget -q -O "$FUENTE" "https://github.com/ggml-org/whisper.cpp/archive/refs/tags/v$WHISPER_VERSION.tar.gz"; }
echo "$WHISPER_SHA256  $FUENTE" | sha256sum -c --quiet
install -D -m 644 "$FUENTE" config/includes.chroot/opt/markai-fuentes/whisper.tar.gz
W="$TRABAJO/whisper" && mkdir -p "$W" && tar xzf "$FUENTE" -C "$W" --strip-components=1   # su audio de prueba
# El detector ligero de «Markai» (sherpa-onnx, palabra clave sin entrenar, Apache-2.0, 4 MB): escucha siempre gastando
# ~1 % de un núcleo y solo despierta a Whisper cuando cree oír el nombre. El mismo modelo en todos los procesadores.
KWS=sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01
KWS_SHA256=f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a
FUENTE=/srv/markai-fuentes/$KWS.tar.bz2
[[ -f "$FUENTE" ]] || wget -q -O "$FUENTE" "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/$KWS.tar.bz2"
echo "$KWS_SHA256  $FUENTE" | sha256sum -c --quiet
install -d "$P/oido/kws"
tar xjf "$FUENTE" -C "$P/oido/kws" --strip-components=1 --wildcards "*/tokens.txt" "*/README.md" "*int8.onnx"
cp "$ORIGEN/sistema/oido/palabra-markai.txt" "$P/oido/kws/"
# v3: el detector de «Markai» por FONEMAS (sherpa-onnx zh-en 3M, Apache-2.0): 53 de 63 frente a 40 de 63 del de arriba
# y 1 falsa alarma de 70 frente a 9 (medido el 01/11, v3/voz/despertador.py). Solo la variante de bloques de 8 (~5,6 MB).
# El de arriba queda de reserva.
KWS2=sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20
KWS2_SHA256=68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6
FUENTE=/srv/markai-fuentes/$KWS2.tar.bz2
[[ -f "$FUENTE" ]] || wget -q -O "$FUENTE" "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/$KWS2.tar.bz2"
echo "$KWS2_SHA256  $FUENTE" | sha256sum -c --quiet
install -d "$P/oido/kws-fonemas"
tar xjf "$FUENTE" -C "$P/oido/kws-fonemas" --strip-components=1 --wildcards "*/tokens.txt" \
  "*/encoder-*chunk-8-*.int8.onnx" "*/joiner-*chunk-8-*.int8.onnx" "*/decoder-*chunk-8-*.onnx"
# Plantillas de frases: hassil (Home Assistant, Apache-2.0) y su lector de números, en Python puro. Versiones fijas.
install -d "$P/py"
python3 -m venv "$TRABAJO/venv"   # su propio pip (Debian no lo trae en el sistema)
"$TRABAJO/venv/bin/pip" download -q --no-deps --only-binary=:all: -d "$TRABAJO/ruedas" hassil==3.12.1 unicode-rbnf==2.4.1
for r in "$TRABAJO"/ruedas/*.whl; do python3 -m zipfile -e "$r" "$P/py/"; done
VOZ="$CARGA_PREVIA/usr/lib/markai/voz"; [[ -d "$VOZ" ]] || VOZ=/usr/lib/markai/voz   # la de esta máquina si es la misma
cp -al "$VOZ/." "$P/voz/"
[[ -d "$P/voz/py/sherpa_onnx" ]] || { echo "ERROR: a la voz le falta el detector: rehacer instalar-voz.sh / preparar-carga.sh" >&2; exit 1; }
BUSCADOR="$CARGA_PREVIA/usr/local/searxng"; [[ -d "$BUSCADOR" ]] || BUSCADOR=/usr/local/searxng
cp -al "$BUSCADOR" "$P/buscador"
find "$P/buscador" -name __pycache__ -prune -exec rm -rf {} +

# (v3: sin el efecto de KDE «la superficie» de v2; la cara de v3 se compila dentro, en el gancho 8900)

# Los dibujos de la marca del instalador, de SVG a PNG
for f in "$ORIGEN"/sistema/debian/calamares/markai/*.svg; do rsvg-convert -h 256 "$f" -o "${f%.svg}.png"; done
cp -a "$ORIGEN"/sistema/debian/calamares/markai/*.png "$P/sistema/debian/calamares/markai/"

# Al construir el sistema en vivo, se monta Markai OS dentro (el script borra la carga al terminar).
install -d config/hooks/live
cat > config/hooks/live/8900-oido.hook.chroot <<'HOOK'
#!/bin/sh
# Compila el oído (whisper.cpp), la IA (llama.cpp) y, de v3, la librería del oído y la cara, dentro del propio sistema
# de la ISO, y quita las herramientas al terminar.
set -e
# Solo para compilar la cara (v3/cara/construir.sh); para usarla basta lo que ya trae Plasma
CARA_DEV="pkg-config qt6-base-dev qt6-base-dev-tools qt6-declarative-dev liblayershellqtinterface-dev libkf6windowsystem-dev qt6-shader-baker"
apt-get install -y -q build-essential cmake $CARA_DEV >/dev/null
W=/tmp/whisper && mkdir -p $W && tar xzf /opt/markai-fuentes/whisper.tar.gz -C $W --strip-components=1
if [ "$(dpkg --print-architecture)" = amd64 ]; then
  # En PC: una versión para cada familia de procesador; al arrancar usa la mejor que tenga el equipo (también i7 viejos)
  OPCIONES="-DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_NATIVE=OFF"
else
  OPCIONES="-DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF"
fi
cmake -S $W -B $W/b -DCMAKE_BUILD_TYPE=Release $OPCIONES -DCMAKE_INSTALL_RPATH='$ORIGIN' \
  -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF -DWHISPER_SDL2=OFF >/dev/null
cmake --build $W/b -j"$(nproc)" >/dev/null
install -m 755 $W/b/bin/whisper-cli /opt/markai-instalacion/oido/
find $W/b -name "*.so*" -exec cp -a {} /opt/markai-instalacion/oido/ \;
# La IA (llama-server), igual: una versión por familia de procesador en PC; cada una en su carpeta (las dos traen ggml)
L=/tmp/llama && mkdir -p $L && tar xzf /opt/markai-fuentes/llama.tar.gz -C $L --strip-components=1
cmake -S $L -B $L/b -DCMAKE_BUILD_TYPE=Release $OPCIONES -DCMAKE_INSTALL_RPATH='$ORIGIN' \
  -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF >/dev/null
cmake --build $L/b -j"$(nproc)" --target llama-server >/dev/null
install -m 755 $L/b/bin/llama-server /opt/markai-instalacion/llama/
find $L/b -name "*.so*" -exec cp -a {} /opt/markai-instalacion/llama/ \;
# v3 · el oído: whisper.cpp y su puente en una sola librería que se queda cargada (v3/voz/compilar-oido.sh).
# Una versión por familia de procesador; al entrar, el sistema usa la mejor que tenga el equipo
# (v3/sistema/60-markai-procesador). La de reserva, liboido-whisper.so, vale para todos.
V=/opt/markai-instalacion/v3/voz   # el código de whisper sigue en $W
oido() {  # oido NOMBRE OPCIONES
  rm -rf /tmp/oido-b && MARKAI_ARCH="$2" bash $V/compilar-oido.sh $W /tmp/oido-b >/dev/null
  mv /tmp/oido-b/liboido-whisper.so "$V/liboido-whisper$1.so"
}
if [ "$(dpkg --print-architecture)" = amd64 ]; then
  oido "" "-march=x86-64-v2 -mtune=generic"
  oido -avx "-march=x86-64-v2 -mavx -mf16c -mtune=generic"          # i5/i7 de 2011-2013 (sin AVX2)
  oido -avx2 "-march=x86-64-v3 -mtune=generic"
else
  oido "" "-march=armv8-a"
  oido -dotprod "-march=armv8.2-a+dotprod+fp16"
fi
rm -rf /tmp/oido-b
# v3 · la cara (C++ y QML): el programa y su esfera compilada quedan junto a su código
sh /opt/markai-instalacion/v3/cara/construir.sh >/dev/null
rm -rf $W $L /opt/markai-fuentes
apt-get purge -y -q build-essential cmake $CARA_DEV >/dev/null && apt-get autoremove -y -q --purge >/dev/null
HOOK
chmod +x config/hooks/live/8900-oido.hook.chroot

cat > config/hooks/live/9000-markai.hook.chroot <<'HOOK'
#!/bin/sh
set -e
# Lo que KDE trae y aquí sobra (y gasta memoria que necesita la IA): su bienvenida, su tienda (las apps las
# instala el agente, con los frenos) y su aviso de actualizaciones (las pone al día el agente).
apt-get purge -y plasma-welcome plasma-discover plasma-discover-common 2>/dev/null || true
apt-get autoremove -y --purge
cp -a /opt/markai-instalacion/sistema/debian /tmp/markai-debian   # la marca, antes de que se borre la carga
bash /opt/markai-instalacion/sistema/instalar-desde-iso.sh
bash /tmp/markai-debian/marca-sistema.sh
rm -rf /tmp/markai-debian
HOOK
chmod +x config/hooks/live/9000-markai.hook.chroot

# Menú de arranque de la ISO: arranca solo a los 3 s, sin pitido, con nuestro nombre y en español.
cat > config/hooks/live/9100-arranque.hook.binary <<'HOOK'
#!/bin/sh
set -e
sed -i -e 's/Live system ([a-z0-9]* fail-safe mode)/Markai OS (modo seguro)/' -e 's/Live system ([a-z0-9]*)/Markai OS/' \
  -e 's/UEFI Firmware Settings/Ajustes del computador (UEFI)/' -e 's/Verify integrity of the boot medium/Comprobar el disco de instalación/' \
  boot/grub/grub.cfg
sed -i -e '/^insmod play/d' -e '/^play /d' boot/grub/config.cfg
sed -i '1i set timeout=3' boot/grub/config.cfg
# Si en este computador ya hay un Markai OS instalado, arranca ese por defecto y no la prueba del USB
# (JC, 01/11: tras instalar salía «invitado» porque el USB seguía puesto y volvía a arrancar la prueba).
# El paso «markai» del instalador deja /etc/markai/instalado. Con el disco cifrado GRUB no lo ve: sale la prueba,
# como antes. Solo en el arranque UEFI (el de BIOS antigua, isolinux, no sabe buscar en los discos).
if ! grep -q markai-disco boot/grub/grub.cfg; then
  python3 - boot/grub/grub.cfg <<'DISCO'
import sys
ruta = sys.argv[1]
t = open(ruta).read()
entrada = """if search --no-floppy --set=markai_disco --file /etc/markai/instalado; then
  if [ -f ($markai_disco)/boot/grub/grub.cfg ]; then
    export markai_disco
    menuentry "Markai OS (el instalado en este computador)" --id markai-disco {
      configfile ($markai_disco)/boot/grub/grub.cfg
    }
    set default=markai-disco
  fi
fi

"""
i = t.find("menuentry ")
t = t[:i] + entrada + t[i:]
open(ruta, "w").write(t)
DISCO
fi
# Otros idiomas en el mismo menú (JC, 31/10): el elegido vale para la prueba y para el instalador (zona y teclado
# incluidos). Sin preguntar a ningún servicio de internet.
python3 - boot/grub/grub.cfg <<'IDIOMAS'
import re, sys
ruta = sys.argv[1]
t = open(ruta).read()
m = re.search(r'menuentry "Markai OS" --hotkey=l \{.*?\n\}\n', t, re.S)
if m and "Markai OS · English" not in t:
    otros = [("Italiano", "it_IT.UTF-8", "it", "Europe/Rome"), ("Español (Colombia)", "es_CO.UTF-8", "latam", "America/Bogota"),
             ("English", "en_US.UTF-8", "us", "America/New_York")]
    bloque = m.group(0).replace(' --hotkey=l', '')
    nuevos = ""
    for nombre, idioma, teclado, zona in otros:
        b = re.sub(r"locales=\S+", "locales=" + idioma, bloque)
        b = re.sub(r"keyboard-layouts=\S+", "keyboard-layouts=" + teclado, b)
        b = re.sub(r"timezone=\S+", "timezone=" + zona, b)
        nuevos += b.replace('"Markai OS"', f'"Markai OS · {nombre}"')
    t = t[:m.end()] + nuevos + t[m.end():]
    open(ruta, "w").write(t)
IDIOMAS
# PC con BIOS antigua (isolinux): el mismo nombre y también arranca solo a los 3 s
if [ -d isolinux ]; then
  sed -i -e 's/Live system ([a-z0-9]* fail-safe mode)/Markai OS (modo seguro)/' -e 's/\^Live system ([a-z0-9]*)/^Markai OS/' \
    -e 's/Live system ([a-z0-9]*)/Markai OS/' -e 's/\^Utilities/^Utilidades/' -e 's/\^Back\.\./^Volver/' isolinux/*.cfg
  sed -i 's/^timeout .*/timeout 30/' isolinux/isolinux.cfg
  grep -q '^timeout' isolinux/isolinux.cfg || echo 'timeout 30' >> isolinux/isolinux.cfg
fi
HOOK
chmod +x config/hooks/live/9100-arranque.hook.binary

# Fondo del menú de arranque del USB: el del kit (negro con el logo), no el de Debian
install -D -m 644 "$ORIGEN/sistema/debian/tema/kit/so/grub/fondo_1920x1080.png" config/includes.binary/boot/grub/splash.png

# La IA (1,3 GB) va en su propia capa: así ningún archivo de la ISO pasa de 4 GB (por encima, se lee mal).
# El sistema en vivo monta las dos capas juntas y el instalador copia las dos.
install -d config/rootfs
echo 'usr/share/markai/ia' > config/rootfs/excludes
cat > config/hooks/live/9200-modelos.hook.binary <<'HOOK'
#!/bin/sh
set -e
if [ -d binary/live ]; then B=binary; C=chroot; else B=.; C=../chroot; fi
rm -rf capa-modelos && mkdir -p capa-modelos/usr/share/markai
cp -al "$C/usr/share/markai/ia" capa-modelos/usr/share/markai/
# Las carpetas de la capa, con el mismo dueño y permisos que en el sistema
for d in usr usr/share usr/share/markai usr/share/markai/ia; do
  chown --reference="$C/$d" "capa-modelos/$d"; chmod --reference="$C/$d" "capa-modelos/$d"
done
mksquashfs capa-modelos "$B/live/modelos.squashfs" -comp zstd -Xcompression-level 1 -noappend -quiet  # ya va comprimido
rm -rf capa-modelos
ls -la "$B/live/"
HOOK
chmod +x config/hooks/live/9200-modelos.hook.binary

if [[ -n "${PRUEBA:-}" ]]; then  # solo para probar en una máquina virtual: nunca en la ISO pública
  echo openssh-server > config/package-lists/prueba.list.chroot
  install -d -m 700 config/includes.chroot/etc/skel/.ssh
  install -m 600 "$PRUEBA" config/includes.chroot/etc/skel/.ssh/authorized_keys
  install -D -m 440 /dev/stdin config/includes.chroot/etc/sudoers.d/prueba <<< "invitado ALL=(ALL) NOPASSWD: ALL"
  # live-build quita las llaves del servidor SSH: en el sistema instalado se crean al arrancar (si no, no abre)
  install -D -m 644 /dev/stdin config/includes.chroot/etc/systemd/system/ssh.service.d/llaves.conf <<< $'[Service]\nExecStartPre=\nExecStartPre=/usr/bin/ssh-keygen -A\nExecStartPre=/usr/sbin/sshd -t'
fi

du -sh "$P"
# Los paquetes ya descargados se guardan entre una ISO y la siguiente (la primera tarda horas; las demás, mucho menos).
CACHE=/srv/markai-cache; [[ "$ARQ" == "$(dpkg --print-architecture)" ]] || CACHE=/srv/markai-cache-$ARQ   # una por procesador
[[ -d "$CACHE" ]] && cp -al "$CACHE" "$TRABAJO/cache"
lb build 2>&1 | tail -20

# Comprobación antes de dar la ISO por buena: todos nuestros programas arrancan en este sistema y el oído entiende.
# Si algo falla, la ISO no sale.
C="$TRABAJO/chroot"
malos=$(find "$C/usr/lib/markai" "$C/usr/local" -type f \( -perm -u+x -o -name "*.so*" \) -print0 \
  | xargs -0 file | grep ELF | cut -d: -f1 | sed "s|^$C||" \
  | while read -r f; do chroot "$C" ldd "$f" 2>&1 | grep -q "not found" && echo "$f"; done || true)
[[ -z "$malos" ]] || { echo "ERROR: no arrancan en Debian 13: $malos" >&2; exit 1; }
cp "$W/samples/jfk.wav" "$C/tmp/oido-prueba.wav"
chroot "$C" /usr/lib/markai/oido/whisper-cli -m /usr/lib/markai/oido/rapido.bin -l en -nt -f /tmp/oido-prueba.wav 2>/dev/null \
  | grep -qi "fellow americans" || { echo "ERROR: el oído no entiende la frase de prueba" >&2; exit 1; }
rm -f "$C/tmp/oido-prueba.wav"
chroot "$C" python3 -c "
import sys; sys.path.insert(0, '/usr/lib/markai/voz/py'); import sherpa_onnx, pathlib
m = pathlib.Path('/usr/lib/markai/oido/kws'); g = lambda p: str(next(m.glob(p)))
sherpa_onnx.KeywordSpotter(tokens=g('tokens.txt'), encoder=g('encoder*.int8.onnx'), decoder=g('decoder*.int8.onnx'),
  joiner=g('joiner*.int8.onnx'), keywords_file=g('palabra-markai.txt'), num_threads=1)" \
  || { echo "ERROR: el detector de «Markai» no arranca" >&2; exit 1; }
chroot "$C" sh -c "cd /usr/lib/markai/v3/voz && python3 -c 'import sys; sys.path.insert(0, \"/usr/lib/markai/voz/py\"); import despertador; d = despertador.cargar_despertador(); assert \"fonemas\" in str(d.carpeta)'" \
  || { echo "ERROR: el detector de «Markai» por fonemas de v3 no arranca" >&2; exit 1; }
# La IA: arranca con la de la ISO y contesta (puerto aparte, para no chocar con nada de esta máquina)
mountpoint -q "$C/proc" || mount -t proc proc "$C/proc"   # para que vea el procesador y elija su versión
chroot "$C" /usr/lib/markai/llama/llama-server -m /usr/share/markai/ia/$IA.gguf --host 127.0.0.1 --port 18090 -c 2048 \
  >/dev/null 2>&1 & PID_IA=$!
for _ in $(seq 120); do curl -sf http://127.0.0.1:18090/health >/dev/null && break; sleep 2; done
RESPUESTA=$(curl -sf http://127.0.0.1:18090/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"¿Cuánto es 2 más 2? Solo el número."}],"max_tokens":8,"temperature":0,"chat_template_kwargs":{"enable_thinking":false}}' || true)
kill $PID_IA 2>/dev/null; wait $PID_IA 2>/dev/null || true
umount "$C/proc" 2>/dev/null || true
python3 -c "import json,sys; sys.exit('4' not in json.loads(sys.argv[1])['choices'][0]['message']['content'])" "$RESPUESTA" 2>/dev/null \
  || { echo "ERROR: la IA no contesta bien: $RESPUESTA" >&2; exit 1; }
# v3: el núcleo, la voz y el oído se leen sin errores; la librería del oído carga; la cara existe
chroot "$C" python3 -m compileall -q /usr/lib/markai/v3 >/dev/null || { echo "ERROR: el código de v3 tiene errores" >&2; exit 1; }
chroot "$C" python3 -c "import ctypes; ctypes.CDLL('/usr/lib/markai/v3/voz/liboido-whisper.so')" \
  || { echo "ERROR: la librería del oído de v3 no carga" >&2; exit 1; }
[ -x "$C/usr/lib/markai/v3/cara/markai-cara" ] && [ -f "$C/usr/lib/markai/v3/cara/qml/esfera.frag.qsb" ] \
  || { echo "ERROR: falta la cara de v3 (markai-cara)" >&2; exit 1; }
echo "Comprobado: programas, oído, detector de «Markai», IA y piezas de v3 funcionan en Debian 13."
rm -rf "$CACHE" && cp -al "$TRABAJO/cache" "$CACHE"
mv "$TRABAJO"/*.iso "$SALIDA"
ls -lh "$SALIDA"
