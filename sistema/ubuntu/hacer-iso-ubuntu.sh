#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# hacer-iso-ubuntu.sh · PRUEBA de base (JC, 04/11): Markai OS sobre Kubuntu 26.04 (Plasma 6.6), con nuestro arranque,
# nuestro instalador y nuestra marca. Se mira pantalla por pantalla que «Ubuntu» no salga por ningún lado.
# Con live-build de Debian apuntando al archivo de Ubuntu. Desde el 06/11 lleva el agente (v3, escrito: sin voz ni oído),
# su IA local (llama.cpp + la básica) y su brazo; la nube gratis se elige en el instalador.
# Uso: sudo ./hacer-iso-ubuntu.sh [SALIDA.iso]   (PRUEBA=llave.pub añade SSH con esa llave: solo para probar)
# Auditoría 22/11: una ISO con PRUEBA (llave SSH de pruebas y sudo sin contraseña) se llama SIEMPRE
# …-PRUEBA-NO-PUBLICAR.iso, lleva la marca /etc/markai/PRUEBA-NO-PUBLICAR, su disco dice «PRUEBA-NO-PUBLICAR» y la
# comprobación final la borra si acabara con otro nombre. Y una ISO sin PRUEBA no puede llamarse así ni llevar nada de eso.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
ORIGEN="$(cd "$(dirname "$0")/../.." && pwd)"
ARQ="${ARQ:-$(dpkg --print-architecture)}"
VERSION=1   # Markai OS 1 (JC, 04/11: «la llamaremos primera versión»)
BASE=resolute   # Ubuntu 26.04 LTS
SALIDA="$(realpath -m "${1:-markai-os-$VERSION-$ARQ.iso}")"
MARCA_PRUEBA=PRUEBA-NO-PUBLICAR
if [[ -n "${PRUEBA:-}" ]]; then   # el nombre lo grita, lo pida quien lo pida
  [[ $(basename "$SALIDA") == *"$MARCA_PRUEBA"* ]] || SALIDA="${SALIDA%.iso}-$MARCA_PRUEBA.iso"
  echo "OJO: ISO DE PRUEBA (SSH con llave de pruebas y sudo sin contraseña). Sale como $SALIDA. NO SE PUBLICA." >&2
elif [[ $(basename "$SALIDA") == *"$MARCA_PRUEBA"* ]]; then
  echo "ERROR: sin PRUEBA, el nombre no puede llevar $MARCA_PRUEBA" >&2; exit 1
fi
TRABAJO=/srv/markai-iso-ubuntu
# LLAVE DE RESERVA de las actualizaciones (JC 26/11): la ISO de verdad lleva las dos llaves públicas (la principal y la
# de reserva; montar-sistema.sh las pone). TODO (JC): falta sistema/actualizacion/firma-reserva.pem, la pública de la
# llave que JC genera en sus USB. Hasta que esté, solo sale una ISO de PRUEBA (con aviso); la de la beta, no.
RESERVA_PEM="$ORIGEN/sistema/actualizacion/firma-reserva.pem"
if [[ ! -f $RESERVA_PEM ]]; then
  if [[ -z "${PRUEBA:-}" ]]; then
    echo "ERROR: falta la llave de reserva de las actualizaciones ($RESERVA_PEM). La ISO de la beta no sale sin ella:" >&2
    echo "       JC genera el par en sus USB y se añade aquí la parte PÚBLICA. (Para probar: PRUEBA=llave.pub)" >&2
    exit 1
  fi
  echo "OJO: ISO sin la llave de reserva de las actualizaciones ($RESERVA_PEM): solo vale para probar." >&2
elif ! grep -qx -- '-----BEGIN PUBLIC KEY-----' "$RESERVA_PEM" || grep -q 'PRIVATE KEY' "$RESERVA_PEM" \
    || cmp -s "$RESERVA_PEM" "$ORIGEN/sistema/actualizacion/firma-actualizaciones.pem"; then
  echo "ERROR: $RESERVA_PEM no es una llave pública de reserva (solo la pública, y distinta de la principal)" >&2; exit 1
fi
# (hasta aquí, la llave de reserva)
ZONA="${ZONA:-America/Bogota}"; IDIOMA="${IDIOMA:-es_CO.UTF-8}"; TECLADO="${TECLADO:-latam}"   # primero Colombia (JC, 04/11)
if [[ $ARQ == amd64 ]]; then ESPEJO=http://archive.ubuntu.com/ubuntu; SEGURIDAD=http://security.ubuntu.com/ubuntu
else ESPEJO=http://ports.ubuntu.com/ubuntu-ports; SEGURIDAD=$ESPEJO; fi
# debootstrap de Debian no conoce aún esta versión de Ubuntu: es igual que las anteriores
[[ -e /usr/share/debootstrap/scripts/$BASE ]] || ln -s gutsy /usr/share/debootstrap/scripts/$BASE
rm -rf "$TRABAJO" && install -d "$TRABAJO" && cd "$TRABAJO"

lb config \
  --mode debian --distribution "$BASE" --architectures "$ARQ" \
  --archive-areas "main restricted universe multiverse" \
  --mirror-bootstrap "$ESPEJO" --mirror-chroot "$ESPEJO" --mirror-binary "$ESPEJO" \
  --mirror-chroot-security "$SEGURIDAD" --mirror-binary-security "$SEGURIDAD" \
  --keyring-packages ubuntu-keyring \
  --debootstrap-options "--keyring=/usr/share/keyrings/ubuntu-archive-keyring.gpg" \
  --linux-flavours generic --initramfs live-boot \
  --bootloaders grub-efi --binary-images iso-hybrid --debian-installer none --firmware-chroot false \
  --iso-volume "Markai OS $VERSION" --iso-application "Markai OS $VERSION" --iso-publisher "Markai Studio" \
  --bootappend-live "boot=live components noroot noeject quiet splash locales=$IDIOMA keyboard-layouts=$TECLADO timezone=$ZONA username=invitado user-fullname=Invitado hostname=markai" \
  --chroot-squashfs-compression-type zstd --chroot-squashfs-compression-level 6 >/dev/null

# Lo que la persona ve: Plasma 6.6 y lo básico. (13/11: la comprobación de internet de NetworkManager, que sin ella
# Plasma decía «conectado, sin internet» en el Asus teniendo internet; y onnxruntime para el detector de voz del oído.) Sin snap (lo de Ubuntu que no queremos) ni sus avisos de «Ubuntu Pro».
# JC 23/11: fonts-crosextra-carlito, la letra de las cartas, cotizaciones y cuentas de cobro (v3/nucleo/plantillas.py;
# mide igual que Calibri). Va entre hplip y unattended-upgrades: así la pone también la actualización.
# JC 24/11: rsync (la copia de seguridad a la memoria USB, v3/nucleo/copias.py) y kdeconnect (el celular,
# v3/nucleo/celular.py), también entre hplip y unattended-upgrades.
# JC 25/11: syncthing (MPL-2.0, universe; «mis cosas en todos mis equipos», v3/nucleo/equipos.py), también ahí: así la
# actualización por USB lo instala con apt.
# Revisión 26/11, ¿y el repositorio oficial apt.syncthing.net (parches más rápidos que universe)? Mirado: su único canal
# estable es «stable-v2» (Syncthing 2.x; no queda canal 1.x). La 2.0 rompe cosas: base de datos nueva (SQLite, con una
# migración larga al primer arranque), quita opciones de la línea de órdenes, cambia cómo se resuelven los conflictos
# (un borrado puede ganar) y olvida los borrados a los 6 meses. Con un pin de apt solo para syncthing, las
# actualizaciones automáticas nos meterían ese salto sin probar y Mis equipos podría dejar de funcionar sin avisar; y
# sería una llave de fuera más con poder de root en apt. Por ahora se queda la 1.29.5 de universe: escucha solo en la
# red de casa (nada de anuncio global ni relevos) y su panel no tiene puerto. Cuando Ubuntu traiga la 2.x, o la
# probemos aquí entera, se vuelve a mirar.
# JC 26/11: el vidrio en las ventanas de los programas. qt6-style-kvantum y qt5-style-kvantum (Kvantum, GPL-3.0+,
# universe; traen el estilo para Qt 6 y Qt 5 en qt-style-kvantum) con el tema propio (tema/kvantum); breeze-gtk-theme
# (LGPL-2.1+) y kde-config-gtk-style (GPL-2.0-only o GPL-3.0-only) para que GTK (Firefox) siga los mismos colores. También entre hplip y
# unattended-upgrades: la actualización por USB los pone (Kvantum es opcional allí: sin internet sigue con Breeze).
cat > config/package-lists/markai.list.chroot <<'PAQ'
kde-plasma-desktop
sddm
sddm-theme-breeze
plasma-nm
plasma-pa
plasma-widgets-addons
libpam-kwallet5
libsecret-tools
libnotify-bin
kde-spectacle
gstreamer1.0-libav
haruna
cups
ipp-usb
print-manager
printer-driver-escpr
printer-driver-hpcups
hplip
printer-driver-brlaser
cups-browsed
sane-airscan
sane-utils
skanpage
img2pdf
poppler-utils
qpdf
python3-pil
libheif-examples
libreoffice-writer
libreoffice-calc
libreoffice-impress
libreoffice-kf6
libreoffice-l10n-es
fonts-crosextra-carlito
hunspell-es
kio-extras
udisks2
power-profiles-daemon
qml6-module-qtmultimedia
openssl
rsync
kdeconnect
syncthing
qt6-style-kvantum
qt5-style-kvantum
breeze-gtk-theme
breeze-icon-theme
kde-config-gtk-style
unattended-upgrades
samba
avahi-utils
acl
dolphin
konsole
kate
ark
gwenview
okular
kcalc
calamares
calamares-settings-debian
live-boot
live-config
live-config-systemd
desktop-base
plymouth
plymouth-themes
libvulkan1
mesa-vulkan-drivers
pipewire
pipewire-pulse
wireplumber
network-manager
network-manager-config-connectivity-ubuntu
python3-onnxruntime
flatpak
bubblewrap
curl
python3-pip
pipx
software-properties-common
ubuntu-drivers-common
mokutil
pciutils
sudo
polkitd
locales
language-pack-es
language-pack-kde-es
language-pack-en
language-pack-kde-en
language-pack-it
language-pack-kde-it
xdg-user-dirs
console-setup
keyboard-configuration
linux-firmware
librsvg2-bin
python3
python3-yaml
python3-apt
python3-gi
usbutils
ntfs-3g
exfatprogs
systemd-zram-generator
util-linux-extra
x11-xkb-utils
PAQ
case "$ARQ" in
  amd64) printf '%s\n' grub-efi-amd64 grub-efi-amd64-bin grub-pc-bin efibootmgr shim-signed intel-microcode amd64-microcode ;;
  arm64) printf '%s\n' grub-efi-arm64 grub-efi-arm64-bin efibootmgr ;;
esac > config/package-lists/arranque.list.chroot
# Doble arranque (28/11): os-prober pone en el menú de Markai a Windows y a los otros Linux (venía solo como recomendado)
echo os-prober >> config/package-lists/arranque.list.chroot
install -D -m 644 /dev/stdin config/archives/sin-snap.pref.chroot <<'PIN'
Package: snapd budgie-* ubuntu-pro-client ubuntu-advantage-tools ubuntu-release-upgrader-core update-notifier* apport* whoopsie
Pin: release *
Pin-Priority: -1
PIN
# KERNEL=7.0.0-42 fija el kernel de la ISO (solo al fabricar; el sistema instalado se actualiza normal). Para cuando
# Ubuntu publica un kernel a medias: el 06/11 salió linux-image-generic 7.0.0-43 sin sus módulos y no se podía fabricar
if [[ -n "${KERNEL:-}" ]]; then
  printf 'Package: linux-generic linux-image-generic linux-headers-generic\nPin: version %s.*\nPin-Priority: 1001\n' "$KERNEL" \
    > config/archives/kernel.pref.chroot
fi
# Navegador: el Firefox de Ubuntu es un snap; el de verdad viene del repositorio de Mozilla (firmado, amd64 y arm64).
# Se queda también en el sistema instalado para que se actualice solo
MOZ=packages.mozilla.org
curl -fsSL "https://$MOZ/apt/repo-signing-key.gpg" -o /tmp/mozilla.asc
gpg --show-keys --with-colons /tmp/mozilla.asc | grep -q '^fpr:.*35BAA0B33E9EB396F59CA838C0BA5CE6DC6315A3:' \
  || { echo "ERROR: la llave de Mozilla no es la esperada" >&2; exit 1; }
install -D -m 644 /tmp/mozilla.asc config/includes.chroot/etc/apt/keyrings/$MOZ.asc
install -D -m 644 /tmp/mozilla.asc config/archives/mozilla.key.chroot
echo "deb https://$MOZ/apt mozilla main" > config/archives/mozilla.list.chroot
install -D -m 644 /dev/stdin config/includes.chroot/etc/apt/sources.list.d/mozilla.sources <<MOZ
Types: deb
URIs: https://$MOZ/apt
Suites: mozilla
Components: main
Signed-By: /etc/apt/keyrings/$MOZ.asc
MOZ
printf 'Package: *\nPin: origin %s\nPin-Priority: 1000\n' $MOZ | tee config/archives/mozilla.pref.chroot \
  | install -D -m 644 /dev/stdin config/includes.chroot/etc/apt/preferences.d/mozilla
printf '%s\n' firefox firefox-l10n-es-mx firefox-l10n-it > config/package-lists/navegador.list.chroot
printf 'ZONA=%s\nIDIOMA=%s\nTECLADO=%s\n' "$ZONA" "$IDIOMA" "$TECLADO" \
  | install -D -m 644 /dev/stdin config/includes.chroot/etc/markai/mercado
# 12/12: la ISO dice qué actualización ya trae (VERSION_CANAL=1.2), para que un equipo recién instalado no ofrezca
# enseguida una que ya lleva dentro. Mismo formato que escribe plantilla.sh: «VERSION COMMIT».
if [[ -n "${VERSION_CANAL:-}" ]]; then
  [[ $VERSION_CANAL =~ ^[0-9]{1,6}(\.[0-9]{1,6}){1,3}$ ]] || { echo "ERROR: VERSION_CANAL rara: $VERSION_CANAL" >&2; exit 1; }
  install -D -m 644 /dev/stdin config/includes.chroot/etc/markai/actualizacion <<<"$VERSION_CANAL iso"
fi
# JC 16/11 (Fase 1): parches de seguridad solos, en el equipo instalado (en la sesión de prueba no: bajaría a la RAM).
# 50unattended-upgrades de Ubuntu ya solo deja el origen de seguridad; aquí se encienden las dos tareas diarias.
install -D -m 644 /dev/stdin config/includes.chroot/etc/apt/apt.conf.d/20auto-upgrades <<'AUTO'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
AUTO
# Firefox (de Mozilla) también se parchea solo (auditoría 22/11: unattended-upgrades solo cogía lo de Ubuntu)
install -D -m 644 "$ORIGEN/sistema/ubuntu/52markai-mozilla" config/includes.chroot/etc/apt/apt.conf.d/52markai-mozilla
for s in apt-daily apt-daily-upgrade; do
  install -D -m 644 /dev/stdin config/includes.chroot/etc/systemd/system/$s.service.d/markai.conf <<'VIVO'
[Unit]
ConditionKernelCommandLine=!boot=live
VIVO
done
# Beta pública (25/11): la licencia (GPL-3.0-or-later), la del arte (CC BY-SA 4.0), los créditos con la oferta de
# las fuentes y la política de marca, a la vista en el sistema
for f in LICENSE LICENSE-ARTE CREDITOS.md MARCA.md; do
  install -D -m 644 "$ORIGEN/$f" "config/includes.chroot/usr/share/doc/markai/$f"
done
install -D -m 755 "$ORIGEN/sistema/debian/1085-markai-instalador" config/includes.chroot/usr/lib/live/config/1085-markai-instalador
# Ubuntu deja el cable sin gestionar si no se le dice que la red la lleva NetworkManager (sin esto, sin internet)
install -D -m 600 /dev/stdin config/includes.chroot/etc/netplan/01-network-manager-all.yaml <<'RED'
network:
  version: 2
  renderer: NetworkManager
RED

# La marca y el instalador: los mismos de la versión Debian
P=config/includes.chroot/opt/markai-marca
install -d "$P"
cp -a "$ORIGEN/sistema/debian" "$P/"
find "$P" -name __pycache__ -prune -exec rm -rf {} +
for f in "$P"/debian/calamares/markai/*.svg; do rsvg-convert -h 256 "$f" -o "${f%.svg}.png"; done

# El agente (JC, 06/11: «lo más importante»): el núcleo, la barra (cara), el brazo y la IA local. Sin voz ni oído:
# Markai OS 1 es escrito (JC, 04/11). Lo monta sistema/montar-sistema.sh dentro de la ISO (gancho 9000).
A=config/includes.chroot/opt/markai-instalacion
# Quitar fondos sin internet (JC 19/11): u2netp va en el repositorio (v3/sistema/modelos, Apache-2.0, 4,4 MB); su
# huella, fija aquí y en fondo.py (es la del .onnx que publica rembg, md5 8e83ca70e441ab06c318d82300c84806)
FONDO_SHA256=309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8
echo "$FONDO_SHA256  $ORIGEN/v3/sistema/modelos/u2netp.onnx" | sha256sum -c --quiet
# La palabra «Markai» (JC 20/11; encendida de fábrica desde el 27/11): los rasgos de openWakeWord v0.5.1 (Apache-2.0, 2,4 MB) y nuestro
# clasificador (markai.npz), en el repositorio; corren con python3-onnxruntime (ya en la lista). Huellas fijas:
( cd "$ORIGEN/v3/sistema/modelos" && sha256sum -c --quiet ) <<'HUELLAS'
ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f  oww-melspectrogram.onnx
70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f  oww-embedding.onnx
HUELLAS
[ -s "$ORIGEN/v3/sistema/modelos/markai.npz" ] || { echo "ERROR: falta el modelo de la palabra «Markai»" >&2; exit 1; }
install -d "$A"/{ia,llama,agente}
cp -a "$ORIGEN/sistema" "$ORIGEN/v3" "$A/"
cp -a "$ORIGEN/agente/equipo.py" "$A/agente/"   # qué IA y qué efectos da el equipo
find "$A" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$A/v3/pruebas" "$A/v3/cara/capturas" "$A/v3/nucleo/datos_prueba" "$A/sistema/debian" \
  "$A/v3/sistema/palabra_entreno"   # lo de entrenar «Markai» no viaja: solo el modelo
rm -f "$A"/v3/cara/markai-cara "$A"/v3/dock/markai-dock "$A"/v3/voz/liboido-whisper*.so   # se compilan dentro (gancho 8900)
# La IA básica (Qwen3.5-2B, Apache-2.0, 1,3 GB) y llama.cpp: mismas versiones y huellas que la ISO de Debian
IA=Qwen3.5-2B-Q4_K_M
IA_URL=https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/$IA.gguf
IA_SHA256=aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223
FUENTE=/srv/markai-fuentes/$IA.gguf
[[ -f "$FUENTE" ]] || { install -d /srv/markai-fuentes; wget -q -O "$FUENTE.parcial" "$IA_URL" && mv "$FUENTE.parcial" "$FUENTE"; }
echo "$IA_SHA256  $FUENTE" | sha256sum -c --quiet
cp -l "$FUENTE" "$A/ia/" 2>/dev/null || cp "$FUENTE" "$A/ia/"
LLAMA_VERSION=b11606
LLAMA_SHA256=626a24a61bd641985ccd7f83212b041526ae2e2d542c3f0f3b568ee9ba2ce1a3
FUENTE=/srv/markai-fuentes/llama.cpp-$LLAMA_VERSION.tar.gz
[[ -f "$FUENTE" ]] || wget -q -O "$FUENTE" "https://github.com/ggml-org/llama.cpp/archive/refs/tags/$LLAMA_VERSION.tar.gz"
echo "$LLAMA_SHA256  $FUENTE" | sha256sum -c --quiet
install -D -m 644 "$FUENTE" config/includes.chroot/opt/markai-fuentes/llama.tar.gz
# El dictado sin internet (beta, 25/11): Canary-180M-Flash de NVIDIA (CC-BY-4.0) con sherpa-onnx 1.13.8 (Apache-2.0,
# con su onnxruntime, MIT). Mismas descargas y huellas que el banco de voz (sistema/voz-banco/markai-medir-voz.sh),
# fijas en v3/sistema/dictado_local.py, que baja (si no están en /srv/markai-fuentes), comprueba y saca solo los 5
# archivos que usa (239 MB). Licencias: v3/sistema/modelos/LICENCIA-{canary,sherpa-onnx}.txt. Solo x86-64: la de ARM
# no se ha medido (sin él, el dictado sigue con la nube).
if [[ $ARQ == amd64 ]]; then
  install -d /srv/markai-fuentes
  python3 -I "$ORIGEN/v3/sistema/dictado_local.py" fabricar /srv/markai-fuentes "$A/dictado"
  python3 -I "$ORIGEN/v3/sistema/dictado_local.py" comprobar "$A/dictado"
  # La voz sin internet «rápida» (JC 26/11): Piper es_ES-davefx-medium reentrenada (cadena CC0), de la revisión fijada
  # de Hugging Face, con los datos del español de espeak-ng; modelo.onnx y tokens.txt para sherpa-onnx se arman aquí
  # siempre igual (huellas fijas en v3/sistema/voz_local.py). La natural (Kokoro) NO va: se baja en equipos modernos.
  # Licencias: v3/sistema/modelos/LICENCIA-{piper-es_ES-davefx,espeak-ng,kokoro}.txt.
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" fabricar /srv/markai-fuentes "$A/voz-piper"
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" comprobar "$A/voz-piper"
  # JC 15/12: la rápida en inglés, Kristin (dominio público; LICENCIA-piper-en_US-kristin.txt). Sus fuentes aparte: su
  # MODEL_CARD se llama igual que la de davefx
  install -d /srv/markai-fuentes/en
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" fabricar /srv/markai-fuentes/en "$A/voz-piper-en" rapida_en
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" comprobar "$A/voz-piper-en" rapida_en
  # y la rápida en italiano, Serena (CC-BY-4.0; LICENCIA-piper-it_IT-serena.txt), con sus fuentes aparte
  install -d /srv/markai-fuentes/it
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" fabricar /srv/markai-fuentes/it "$A/voz-piper-it" rapida_it
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" comprobar "$A/voz-piper-it" rapida_it
else
  echo "AVISO: sin dictado ni voz sin internet en $ARQ (solo x86-64): el dictado irá por la nube" >&2
fi

install -d config/hooks/live
cat > config/hooks/live/8900-agente.hook.chroot <<'HOOK'
#!/bin/sh
# Compila la IA (llama.cpp) y la barra del agente (la cara, C++ y QML) dentro del propio sistema de la ISO, y quita
# las herramientas al terminar.
set -e
CARA_DEV="pkg-config qt6-base-dev qt6-base-dev-tools qt6-declarative-dev liblayershellqtinterface-dev libkf6windowsystem-dev qt6-shader-baker"
# Vulkan: la IA usa la tarjeta de video si sirve (NVIDIA, AMD, Intel modernas; ia → tarjeta_util), si no, el procesador
VULKAN_DEV="libvulkan-dev glslc spirv-headers"
# Al terminar se quitan solo las herramientas que no estaban: alguna (qt6-base-dev-tools) la usa también el escritorio,
# y quitarla se llevaba Plasma entero (06/11)
NUEVAS=""
for p in build-essential cmake $CARA_DEV $VULKAN_DEV; do dpkg-query -W -f '${Status}' $p 2>/dev/null | grep -q "ok installed" || NUEVAS="$NUEVAS $p"; done
apt-get install -y -q build-essential cmake $CARA_DEV $VULKAN_DEV >/dev/null
# Una versión para cada familia de procesador; al arrancar usa la mejor que tenga el equipo. También en ARM: con la
# genérica, la IA leía a 37 palabras por segundo en la máquina de pruebas y se rendía a los 30 s (06/11)
OPCIONES="-DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_NATIVE=OFF -DGGML_VULKAN=ON"
# Sin la página web de llama.cpp (no se usa; b11606 la descargaba incompleta y rompía la ISO, 18/11)
L=/tmp/llama && mkdir -p $L && tar xzf /opt/markai-fuentes/llama.tar.gz -C $L --strip-components=1
cmake -S $L -B $L/b -DCMAKE_BUILD_TYPE=Release $OPCIONES -DCMAKE_INSTALL_RPATH='$ORIGIN' \
  -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DLLAMA_CURL=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF >/dev/null
cmake --build $L/b -j"$(nproc)" --target llama-server >/dev/null
install -m 755 $L/b/bin/llama-server /opt/markai-instalacion/llama/
find $L/b -name "*.so*" -exec cp -a {} /opt/markai-instalacion/llama/ \;
sh /opt/markai-instalacion/v3/cara/construir.sh >/dev/null
sh /opt/markai-instalacion/v3/dock/construir.sh >/dev/null
rm -rf $L /opt/markai-fuentes
[ -z "$NUEVAS" ] || apt-mark auto $NUEVAS >/dev/null
apt-get autoremove -y -q --purge >/dev/null
dpkg-query -W -f '${Status}' plasma-workspace | grep -q "ok installed" || { echo "ERROR: se fue el escritorio" >&2; exit 1; }
HOOK
chmod +x config/hooks/live/8900-agente.hook.chroot

cat > config/hooks/live/9000-markai.hook.chroot <<HOOK
#!/bin/sh
set -e
apt-get purge -y plasma-welcome plasma-discover plasma-discover-common 2>/dev/null || true
apt-get autoremove -y --purge
M=/opt/markai-marca/debian
# Somos Markai OS sobre Ubuntu (no sobre Debian): solo cambian la base y la versión
sed -i -e 's/^VERSION_CODENAME=.*/VERSION_CODENAME=$BASE/' -e 's/^ID_LIKE=.*/ID_LIKE="ubuntu debian"/' \
  -e 's/Markai OS 3/Markai OS $VERSION/g' -e 's/^VERSION_ID=.*/VERSION_ID="$VERSION"/' -e 's/^VERSION=.*/VERSION="$VERSION"/' \$M/marca-sistema.sh
sed -i 's/Markai OS 3/Markai OS $VERSION/g' \$M/calamares/markai/branding.desc
# El navegador aquí es «firefox» (de Mozilla), no «firefox-esr» como en Debian: el dock y el navegador por defecto
grep -rl 'firefox-esr.desktop' \$M | xargs -r sed -i 's/firefox-esr\.desktop/firefox.desktop/g'
mkdir -p /usr/lib/markai
bash \$M/marca-sistema.sh
# El agente: la IA local y el núcleo, la barra y el brazo de v3, sin voz ni oído
I=/opt/markai-instalacion
install -d /usr/lib/markai/llama /usr/share/markai/ia
cp -a \$I/llama/. /usr/lib/markai/llama/ && cp -a \$I/ia/. /usr/share/markai/ia/
chmod -R a+rX /usr/lib/markai/llama /usr/share/markai/ia
# el dictado sin internet (25/11): de root y solo de lectura para todos
if [ -d \$I/dictado ]; then
  install -d /usr/lib/markai/dictado && cp -a \$I/dictado/. /usr/lib/markai/dictado/
  chown -R root:root /usr/lib/markai/dictado && chmod -R a+rX,go-w /usr/lib/markai/dictado
fi
# la voz sin internet (JC 26/11, davefx): igual, de root y solo de lectura
if [ -d \$I/voz-piper ]; then
  install -d /usr/lib/markai/voz/piper && cp -a \$I/voz-piper/. /usr/lib/markai/voz/piper/
  [ -d \$I/voz-piper-en ] && install -d /usr/lib/markai/voz/piper-en && cp -a \$I/voz-piper-en/. /usr/lib/markai/voz/piper-en/
  [ -d \$I/voz-piper-it ] && install -d /usr/lib/markai/voz/piper-it && cp -a \$I/voz-piper-it/. /usr/lib/markai/voz/piper-it/
  chown -R root:root /usr/lib/markai/voz && chmod -R a+rX,go-w /usr/lib/markai/voz
fi
MARKAI_SIN_VOZ=1 MARKAI_MODELO= bash \$I/sistema/montar-sistema.sh
# Las carpetas de cada persona en español (Asus 17/11: el equipo instalado salió con Downloads, Documents…). Las crea
# xdg-user-dirs al entrar por primera vez, traduciendo con el idioma de ese momento; si no lo tiene o no está
# instalado, los programas inventan las suyas en inglés. Por eso: los nombres en español por defecto, y la persona
# nueva (la del instalador y la de la sesión en vivo) ya nace con sus carpetas y su user-dirs.dirs. Solo toca
# /etc/skel: a quien ya tiene su carpeta personal no se le cambia ni se le renombra nada.
bash \$I/sistema/carpetas-es.sh "$IDIOMA"
# JC 20/11: al reiniciar volvían a abrirse las ventanas ya cerradas (3-4 de Descargas): el escritorio empieza limpio
bash \$I/sistema/sesion-vacia.sh
rm -rf \$I
# Al terminar, el instalador quita lo de la sesión en vivo; Ubuntu no tiene live-task-*, y con «remove» la instalación
# fallaba al final. «try_remove» quita lo que haya y sigue
sed -i 's/^  - remove:/  - try_remove:/' /etc/calamares/modules/packages.conf
# Teclado: el instalador lo adivina por el idioma y para es_CO pone el de España. Que use el de la sesión (latam)
printf 'guessLayout: false\n' > /etc/calamares/modules/keyboard.conf
# …y la sesión no se lo dice a Xwayland (donde corre el instalador): el lanzador lo pone antes de abrirlo
mv /usr/bin/calamares-install-debian /usr/lib/markai/calamares-install-debian
cat > /usr/bin/calamares-install-debian <<'LANZA'
#!/bin/sh
T=\$(sed -n 's/.*keyboard-layouts=\([^ ]*\).*/\1/p' /proc/cmdline)
[ -n "\$T" ] && setxkbmap -layout "\$T" 2>/dev/null
exec /usr/lib/markai/calamares-install-debian "\$@"
LANZA
chmod 755 /usr/bin/calamares-install-debian
# El paso final del instalador de Debian escribe las fuentes de Debian 13 en el sistema instalado (y entonces no se
# puede actualizar nada). El nuestro escribe las de Ubuntu 26.04, en el mismo formato que trae Ubuntu
cat > /usr/share/calamares/helpers/calamares-sources-final <<'FUENTES'
#!/bin/sh
CHROOT=\$(mount | grep proc | grep calamares | awk '{print \$3}' | sed -e "s#/proc##g")
[ -n "\$CHROOT" ] || exit 1
printf '# Las fuentes de Markai OS están en /etc/apt/sources.list.d/ubuntu.sources\n' > "\$CHROOT/etc/apt/sources.list"
cat > "\$CHROOT/etc/apt/sources.list.d/ubuntu.sources" <<FIN
Types: deb
URIs: $ESPEJO
Suites: $BASE $BASE-updates $BASE-backports
Components: main restricted universe multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

Types: deb
URIs: $SEGURIDAD
Suites: $BASE-security
Components: main restricted universe multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
FIN
FUENTES
chmod 755 /usr/share/calamares/helpers/calamares-sources-final
# lsb-release decide el nombre en el menú de arranque del disco (GRUB_DISTRIBUTOR) y en «Acerca de»
dpkg-divert --quiet --local --rename --add /etc/lsb-release
printf 'DISTRIB_ID=MarkaiOS\nDISTRIB_RELEASE=$VERSION\nDISTRIB_CODENAME=$BASE\nDISTRIB_DESCRIPTION="Markai OS $VERSION"\n' > /etc/lsb-release
printf 'GRUB_DISTRIBUTOR="Markai OS"\n' > /etc/default/grub.d/90-markai.cfg 2>/dev/null || { mkdir -p /etc/default/grub.d && printf 'GRUB_DISTRIBUTOR="Markai OS"\n' > /etc/default/grub.d/90-markai.cfg; }
# Sin los mensajes de Ubuntu al entrar en la consola
rm -f /etc/update-motd.d/10-help-text /etc/update-motd.d/50-motd-news /etc/update-motd.d/91-release-upgrade /etc/update-motd.d/91-contract-ua-esm-status 2>/dev/null || true
# y el aviso legal de la consola («The programs included with the Ubuntu system…»), con el nuestro
printf 'Markai OS es software libre; cada programa lleva su licencia en /usr/share/doc/*/copyright.\nSe entrega sin ninguna garantía, en la medida en que la ley lo permita.\n\n' > /etc/legal
rm -rf /opt/markai-marca
HOOK
chmod +x config/hooks/live/9000-markai.hook.chroot

# La oferta de las fuentes (GPL, CREDITOS.md): qué paquete y qué versión lleva esta ISO, con su paquete fuente,
# para pedirlo a Ubuntu (apt-get source / launchpad.net). Después de 9000: ya sin lo que se purga
cat > config/hooks/live/9050-paquetes.hook.chroot <<'HOOK'
#!/bin/sh
set -e
install -d /usr/share/doc/markai
dpkg-query -W -f='${db:Status-Abbrev}\t${Package}\t${Version}\t${source:Package}\t${source:Version}\n' \
  | awk -F'\t' '$1 ~ /^ii/ {printf "%s %s (fuente: %s %s)\n", $2, $3, $4, $5}' | sort > /usr/share/doc/markai/paquetes.txt
HOOK
chmod +x config/hooks/live/9050-paquetes.hook.chroot

# Menú de arranque de la ISO con nuestro nombre (el mismo arreglo que en Debian)
cat > config/hooks/live/9100-arranque.hook.binary <<'HOOK'
#!/bin/sh
set -e
sed -i -e 's/Live system ([a-z0-9]* fail-safe mode)/Markai OS (modo seguro)/' -e 's/Live system ([a-z0-9]*)/Markai OS/' \
  -e 's/UEFI Firmware Settings/Ajustes del computador (UEFI)/' -e 's/Verify integrity of the boot medium/Comprobar el disco de instalación/' \
  -e "s/submenu 'Utilities\.\.\.' --hotkey=u/submenu 'Herramientas' --hotkey=h/" \
  boot/grub/grub.cfg
! grep -q 'Utilities' boot/grub/grub.cfg || { echo "ERROR: el menú de arranque sigue con «Utilities»" >&2; exit 1; }
# JC 15/12: una sola ISO para los tres idiomas (español, inglés e italiano). Lo primero que se ve es elegir «Español» o «English»; cada uno arranca
# con su idioma, su teclado y su hora (de ahí los toman la sesión en vivo, el instalador y el sistema instalado).
# Sale de la entrada «Markai OS» que hace live-build (con los de español de Colombia, los de serie).
awk '
  /^menuentry "Markai OS" / { dentro = 1; bloque = ""; }
  dentro { bloque = bloque $0 "\n"; if ($0 ~ /^}/) {
      es = bloque; sub(/"Markai OS"/, "\"Español\"", es); printf "%s", es
      en = bloque; sub(/"Markai OS" --hotkey=l/, "\"English\" --hotkey=e", en)
      sub(/locales=[^ ]*/, "locales=en_US.UTF-8", en); sub(/keyboard-layouts=[^ ]*/, "keyboard-layouts=us", en)
      sub(/timezone=[^ ]*/, "timezone=America/New_York", en); sub(/user-fullname=[^ ]*/, "user-fullname=Guest", en)
      printf "%s", en
      it = bloque; sub(/"Markai OS" --hotkey=l/, "\"Italiano\" --hotkey=i", it)
      sub(/locales=[^ ]*/, "locales=it_IT.UTF-8", it); sub(/keyboard-layouts=[^ ]*/, "keyboard-layouts=it", it)
      sub(/timezone=[^ ]*/, "timezone=Europe/Rome", it); sub(/user-fullname=[^ ]*/, "user-fullname=Ospite", it)
      printf "%s", it; dentro = 0 }
    next }
  { print }' boot/grub/grub.cfg > boot/grub/grub.cfg.nuevo && mv boot/grub/grub.cfg.nuevo boot/grub/grub.cfg
grep -q '^menuentry "Español"' boot/grub/grub.cfg && grep -q '^menuentry "English"' boot/grub/grub.cfg \
  && grep -A1 '^menuentry "Italiano"' boot/grub/grub.cfg | grep -q 'locales=it_IT.UTF-8 keyboard-layouts=it timezone=Europe/Rome' \
  && grep -A1 '^menuentry "English"' boot/grub/grub.cfg | grep -q 'locales=en_US.UTF-8 keyboard-layouts=us timezone=America/New_York' \
  || { echo "ERROR: el menú de arranque no ofrece «Español», «English» e «Italiano»" >&2; exit 1; }
sed -i -e '/^insmod play/d' -e '/^play /d' boot/grub/config.cfg
# 10 s (antes 3): que dé tiempo a leer y elegir el idioma; sin tocar nada, español
sed -i '1i set timeout=10' boot/grub/config.cfg
# Nítido (JC, 06/11: «el nombre al inicio se ve pixelado»): live-build forzaba 800×600 y estiraba un fondo de
# 1920×1080, y el núcleo heredaba esos 800×600 (gfxpayload=keep), así que la esfera del arranque también salía
# grande y borrosa. Ahora: la resolución de la pantalla, fondo negro y el logo a su tamaño, sin estirar.
sed -i 's/set gfxmode=800x600/set gfxmode=auto/' boot/grub/config.cfg
rm -f boot/grub/splash.png
sed -i 's|if \[ -e /boot/grub/splash.png \]; then|if [ -e /boot/grub/live-theme/logo.png ]; then|' boot/grub/grub.cfg
LETRA="Unifont Regular 16"
if command -v grub-mkfont >/dev/null && [ -f /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf ]; then
  grub-mkfont -s 20 -o boot/grub/live-theme/markai.pf2 /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf && LETRA="DejaVu Sans Regular 20"
  # GRUB no carga solo las letras del tema: sin esto, el menú salía con la de serie
  printf 'loadfont /boot/grub/live-theme/markai.pf2\n' >> boot/grub/theme.cfg
fi
cat > boot/grub/live-theme/theme.txt <<TEMA
desktop-color: "#000000"
title-text: ""
message-font: "$LETRA"
terminal-font: "Unifont Regular 16"
+ image { left = 50%-240 top = 50%-190 file = "logo.png" }
+ boot_menu {
  left = 50%-170 width = 340 top = 50%-10 height = 185
  item_font = "$LETRA" selected_item_font = "$LETRA"
  item_color = "#7d838e" selected_item_color = "#ffffff"
  item_height = 30 item_padding = 6 item_spacing = 4 icon_width = 0 icon_height = 0 item_icon_space = 0
  scrollbar = false
}
+ progress_bar {
  id = "__timeout__" left = 50%-120 width = 240 top = 50%+195 height = 2
  fg_color = "#7FB0E8" bg_color = "#1b1f27" border_color = "#000000" text = ""
}
TEMA
# La ficha del disco (la leen algunos programas al ver la memoria USB): decía «Debian GNU/Linux 1 "Resolute"»
[ -f .disk/info ] && printf 'Markai OS %s\n' "$(date -u +%Y%m%d)" > .disk/info
HOOK
chmod +x config/hooks/live/9100-arranque.hook.binary
install -D -m 644 "$ORIGEN/sistema/debian/tema/kit/so/grub/fondo_1920x1080.png" config/includes.binary/boot/grub/splash.png
install -D -m 644 "$ORIGEN/sistema/debian/tema/kit/so/grub/logo.png" config/includes.binary/boot/grub/live-theme/logo.png

# La IA (1,3 GB) va en su propia capa: así ningún archivo de la ISO pasa de 4 GB. El instalador copia las dos.
# El dictado sin internet (239 MB, 25/11) y la voz sin internet (davefx, ~64 MB, 26/11) van también en esa capa.
install -d config/rootfs
printf '%s\n' usr/share/markai/ia usr/lib/markai/dictado usr/lib/markai/voz > config/rootfs/excludes
cat > config/hooks/live/9200-modelos.hook.binary <<'HOOK'
#!/bin/sh
set -e
if [ -d binary/live ]; then B=binary; C=chroot; else B=.; C=../chroot; fi
rm -rf capa-modelos && mkdir -p capa-modelos/usr/share/markai
cp -al "$C/usr/share/markai/ia" capa-modelos/usr/share/markai/
if [ -d "$C/usr/lib/markai/dictado" ]; then
  mkdir -p capa-modelos/usr/lib/markai && cp -al "$C/usr/lib/markai/dictado" capa-modelos/usr/lib/markai/
fi
if [ -d "$C/usr/lib/markai/voz" ]; then
  mkdir -p capa-modelos/usr/lib/markai && cp -al "$C/usr/lib/markai/voz" capa-modelos/usr/lib/markai/
fi
for d in usr usr/share usr/share/markai usr/share/markai/ia usr/lib usr/lib/markai usr/lib/markai/dictado usr/lib/markai/voz; do
  [ -e "capa-modelos/$d" ] || continue
  chown --reference="$C/$d" "capa-modelos/$d"; chmod --reference="$C/$d" "capa-modelos/$d"
done
mksquashfs capa-modelos "$B/live/modelos.squashfs" -comp zstd -Xcompression-level 1 -noappend -quiet  # ya va comprimido
rm -rf capa-modelos
HOOK
chmod +x config/hooks/live/9200-modelos.hook.binary

if [[ -n "${PRUEBA:-}" ]]; then  # solo para probar en una máquina virtual: nunca en la ISO pública
  echo openssh-server > config/package-lists/prueba.list.chroot
  install -d -m 700 config/includes.chroot/etc/skel/.ssh
  install -m 600 "$PRUEBA" config/includes.chroot/etc/skel/.ssh/authorized_keys
  install -D -m 440 /dev/stdin config/includes.chroot/etc/sudoers.d/prueba <<< "invitado ALL=(ALL) NOPASSWD: ALL"
  install -D -m 644 /dev/stdin config/includes.chroot/etc/systemd/system/ssh.service.d/llaves.conf <<< $'[Service]\nExecStartPre=\nExecStartPre=/usr/bin/ssh-keygen -A\nExecStartPre=/usr/sbin/sshd -t'
  # la marca, a la vista de quien mire el sistema o el disco (y la comprobación final la busca)
  install -D -m 644 /dev/stdin config/includes.chroot/etc/markai/$MARCA_PRUEBA <<< "ISO de pruebas: SSH con llave de pruebas y sudo sin contraseña. No se publica ni se instala a nadie."
  sed -i "s/printf 'Markai OS %s/printf 'Markai OS $MARCA_PRUEBA %s/" config/hooks/live/9100-arranque.hook.binary
  grep -q "Markai OS $MARCA_PRUEBA" config/hooks/live/9100-arranque.hook.binary || { echo "ERROR: la marca de prueba no llegó al disco" >&2; exit 1; }
fi

CACHE=/srv/markai-cache-ubuntu-$ARQ
[[ -d "$CACHE" ]] && cp -al "$CACHE" "$TRABAJO/cache"
lb build 2>&1 | tail -25
ISO=$(ls "$TRABAJO"/*.iso | head -1)
rm -rf "$CACHE" && cp -al "$TRABAJO/cache" "$CACHE"
mv "$ISO" "$SALIDA"

# Comprobación: «Ubuntu» no puede salir en lo que la persona ve
C="$TRABAJO/chroot"
# Auditoría 22/11: una ISO con la llave SSH de pruebas o el sudo sin contraseña, solo con el nombre de prueba
if [[ -e "$C/etc/sudoers.d/prueba" || -e "$C/etc/skel/.ssh/authorized_keys" || -e "$C/etc/markai/$MARCA_PRUEBA" ]]; then
  if [[ $(basename "$SALIDA") != *"$MARCA_PRUEBA"* || -z "${PRUEBA:-}" ]]; then
    rm -f "$SALIDA"; echo "ERROR: la ISO lleva cosas de prueba (SSH, sudo sin contraseña) y no se llama $MARCA_PRUEBA: borrada" >&2; exit 1
  fi
elif [[ -n "${PRUEBA:-}" ]]; then
  echo "ERROR: se pidió PRUEBA y la ISO no lleva su marca" >&2; exit 1
fi
grep -vh "^ID_LIKE=" "$C/etc/os-release" "$C/etc/lsb-release" "$C/etc/issue" | grep -qi ubuntu && { echo "ERROR: el nombre de Ubuntu sigue a la vista" >&2; exit 1; }
# Beta pública (25/11): la licencia, los créditos (con la oferta de las fuentes), la marca y la lista de paquetes
for f in LICENSE LICENSE-ARTE CREDITOS.md MARCA.md; do
  cmp -s "$C/usr/share/doc/markai/$f" "$ORIGEN/$f" || { echo "ERROR: falta /usr/share/doc/markai/$f (o no es el del proyecto)" >&2; exit 1; }
done
grep -q '^plasma-workspace ' "$C/usr/share/doc/markai/paquetes.txt" 2>/dev/null \
  || { echo "ERROR: falta la lista de paquetes para pedir sus fuentes (/usr/share/doc/markai/paquetes.txt)" >&2; exit 1; }
grep -q 'branding: markai' "$C/etc/calamares/settings.conf" || { echo "ERROR: el instalador no lleva nuestra marca" >&2; exit 1; }
grep -qiE "debian|ubuntu" "$TRABAJO/binary/.disk/info" 2>/dev/null && { echo "ERROR: la ficha del disco dice Debian o Ubuntu" >&2; exit 1; }
[[ ! -e "$C/usr/bin/snap" ]] || { echo "ERROR: se coló snap" >&2; exit 1; }
[[ -e "$C/usr/share/applications/firefox.desktop" ]] && chroot "$C" dpkg-query -W -f='${Version}' firefox | grep -qv snap \
  || { echo "ERROR: falta el navegador (o es el de snap)" >&2; exit 1; }
grep -q ubuntu.sources "$C/usr/share/calamares/helpers/calamares-sources-final" || { echo "ERROR: el sistema instalado tendría las fuentes de Debian" >&2; exit 1; }
[[ ! -e "$C/etc/sddm.conf.d/50-ubuntu-budgie.conf" ]] || { echo "ERROR: se coló la pantalla de entrar de Budgie" >&2; exit 1; }
# JC 19/11: el equipo instalado pide la contraseña al entrar (la casilla del instalador sin marcar; el paso markai la
# quita igual si se marca). La sesión en vivo sí entra sola (live-config, solo en memoria).
# Secure Boot por la ruta de reserva (beta 26/11): EFI/BOOT/BOOTX64.EFI tiene que ser shim, no GRUB
grep -qx 'efiBootloaderId: "markai"' "$C/etc/calamares/modules/bootloader.conf" \
  && grep -q 'efi-reserva ${ROOT} markai"' "$C/etc/calamares/modules/shellprocess@efireserva.conf" \
  && grep -qx 'GRUB_DISTRIBUTOR="Markai OS"' "$C/etc/default/grub.d/markai.cfg" \
  || { echo "ERROR: la carpeta EFI del instalador no es la de las actualizaciones de GRUB (markai)" >&2; exit 1; }
grep -qx 'installEFIFallback: false' "$C/etc/calamares/modules/bootloader.conf" \
  || { echo "ERROR: Calamares pondría GRUB en la ruta de reserva de UEFI (Access Denied con Secure Boot)" >&2; exit 1; }
[ -x "$C/usr/lib/markai/efi-reserva" ] && grep -q -- '- shellprocess@efireserva' "$C/etc/calamares/settings.conf" \
  && grep -q 'efi-reserva' "$C/etc/calamares/modules/shellprocess@efireserva.conf" \
  || { echo "ERROR: falta el paso efi-reserva del instalador (shim en EFI/BOOT)" >&2; exit 1; }
# Doble arranque (28/11): en «Manual», la partición EFI que ya hay; EFI/BOOT de otro sistema, intacta; Markai primero en
# la placa; y Windows y los otros Linux en el menú de GRUB (os-prober encendido)
grep -q -- '- markai-esp' "$C/etc/calamares/settings.conf" && ls "$C"/usr/lib/*/calamares/modules/markai-esp/main.py >/dev/null 2>&1 \
  && grep -q 'efi-reserva antes' "$C/etc/calamares/modules/shellprocess@efiantes.conf" \
  && grep -q -- '- shellprocess@efiantes' "$C/etc/calamares/settings.conf" \
  || { echo "ERROR: faltan los pasos de doble arranque del instalador (markai-esp, efiantes)" >&2; exit 1; }
python3 - "$C/etc/calamares/settings.conf" <<'ORDEN' || { echo "ERROR: los pasos de arranque del instalador van en mal orden" >&2; exit 1; }
import sys
pasos = [l.strip()[2:] for l in open(sys.argv[1]) if l.startswith("  - ")]
ex =pasos[pasos.index("summary") + 1:]
assert ex.index("partition") < ex.index("markai-esp") < ex.index("mount"), ex
assert ex.index("shellprocess@efiantes") + 1 == ex.index("bootloader") == ex.index("shellprocess@efireserva") - 1, ex
ORDEN
[ -x "$C/usr/bin/os-prober" ] && grep -qx 'GRUB_DISABLE_OS_PROBER=false' "$C/etc/default/grub.d/markai.cfg" \
  && ! grep -rqs '^GRUB_DISABLE_OS_PROBER=true' "$C/etc/default/grub" "$C"/etc/default/grub.d/ \
  || { echo "ERROR: el menú de arranque no mostraría Windows ni los otros Linux (os-prober)" >&2; exit 1; }
grep -q geoip "$C/usr/lib/live/config/1085-markai-instalador" && { echo "ERROR: el instalador buscaría la zona por internet" >&2; exit 1; }
# Revisión 29/11 (cuentas «solo trabajo»): la terminal y Alt+F2, solo para root y el grupo sudo (terminal-solo-admin.sh)
grep -qx 'root sudo 0*750 /usr/bin/konsole' "$C/var/lib/dpkg/statoverride" \
  && grep -Eq '^root sudo 0*640 /usr/lib/[^ ]*/krunner_shell\.so$' "$C/var/lib/dpkg/statoverride" \
  && grep -Eq '^root sudo 0*640 /usr/lib/[^ ]*/konsolepart\.so$' "$C/var/lib/dpkg/statoverride" \
  || { echo "ERROR: las cuentas que no son de administrador podrían abrir una terminal" >&2; exit 1; }
grep -q '^doAutologin: false' "$C/etc/calamares/modules/users.conf" || { echo "ERROR: el instalador dejaría entrar sin contraseña" >&2; exit 1; }
grep -q 'def sin_entrada_automatica' "$C"/usr/lib/*/calamares/modules/markai/main.py 2>/dev/null \
  || { echo "ERROR: el paso markai del instalador no quita la entrada automática" >&2; exit 1; }
# El agente: sus programas abren en este sistema, su código se lee sin errores y la IA contesta
malos=$(find "$C/usr/lib/markai" -type f \( -perm -u+x -o -name "*.so*" \) -print0 | xargs -0 file | grep ELF | cut -d: -f1 \
  | sed "s|^$C||" | while read -r f; do chroot "$C" ldd "$f" 2>&1 | grep -q "not found" && echo "$f"; done || true)
[[ -z "$malos" ]] || { echo "ERROR: no arrancan: $malos" >&2; exit 1; }
chroot "$C" python3 -m compileall -q /usr/lib/markai/v3 /usr/lib/markai-v3/brazo >/dev/null || { echo "ERROR: el código del agente tiene errores" >&2; exit 1; }
# la IA local del sistema (sin .py: compileall no la mira) y equipo.py, que es el mismo en los tres sitios
chroot "$C" python3 -c 'import py_compile, sys; [py_compile.compile(f, cfile="/tmp/markai-prueba.pyc", doraise=True) for f in sys.argv[1:]]' \
  /usr/lib/markai/ia /usr/lib/markai/equipo.py >/dev/null && rm -f "$C/tmp/markai-prueba.pyc" \
  || { echo "ERROR: la IA local (ia o equipo.py) tiene errores" >&2; exit 1; }
cmp -s "$C/usr/lib/markai/equipo.py" "$ORIGEN/v3/nucleo/equipo.py" && cmp -s "$ORIGEN/agente/equipo.py" "$ORIGEN/v3/nucleo/equipo.py" \
  && cmp -s "$C/usr/lib/markai/v3/nucleo/equipo.py" "$ORIGEN/v3/nucleo/equipo.py" \
  || { echo "ERROR: equipo.py no es el mismo en el sistema, en agente/ y en v3/nucleo/" >&2; exit 1; }
chroot "$C" python3 -I -c 'import sys; sys.path.insert(0, "/usr/lib/markai-v3/brazo"); import reglas; sys.exit("ia.mejorar" not in reglas.VERBOS)' \
  || { echo "ERROR: el brazo no sabe bajar una IA (ia.mejorar)" >&2; exit 1; }
chroot "$C" /usr/lib/markai/ia hilos | grep -qE '^[0-9]+$' || { echo "ERROR: la IA local (ia hilos) no arranca" >&2; exit 1; }
# la IA ve la tarjeta de video (revisión 17/11: con PrivateDevices=yes nunca la usaba)
grep -q '^SupplementaryGroups=.*render' "$C/etc/systemd/system/markai-ia.service" && ! grep -q '^PrivateDevices=yes' "$C/etc/systemd/system/markai-ia.service" \
  || { echo "ERROR: el servicio de la IA no vería la tarjeta de video" >&2; exit 1; }
[ -x "$C/usr/lib/markai/v3/cara/markai-cara" ] && [ -f "$C/usr/lib/markai/v3/cara/qml/esfera.frag.qsb" ] \
  || { echo "ERROR: falta la barra del agente (markai-cara)" >&2; exit 1; }
# los protectores de pantalla de diseño (JC 22/11): sin sus vídeos salen solo con la imagen; sin el .qsb, Onde va en vídeo
[ -f "$C/usr/lib/markai/v3/cara/qml/protectores/risonanza-768.mp4" ] && [ -f "$C/usr/lib/markai/v3/cara/qml/ProtectorOnde.qml" ] \
  || { echo "ERROR: faltan los protectores de pantalla (v3/cara/qml/protectores)" >&2; exit 1; }
[ -f "$C/usr/lib/markai/v3/cara/qml/onde.frag.qsb" ] || echo "AVISO: sin onde.frag.qsb, el protector Onde irá con su vídeo" >&2
chroot "$C" /usr/lib/markai/v3/dock/markai-dock --probar >/dev/null 2>&1 \
  || { echo "ERROR: el dock (markai-dock) no carga" >&2; exit 1; }
# la pantalla a su tamaño (JC 20/11: «todo se ve muy grande»): la revisión de escala, activa para todas las personas
[ -L "$C/etc/systemd/user/graphical-session.target.wants/markai-escala.service" ] \
  || { echo "ERROR: no está activa la revisión de la escala de la pantalla (markai-escala)" >&2; exit 1; }
# y su foto de antes de KWin (revisión 20/11): cuelga de la unidad de KWin de Plasma. Sin esa unidad no se rompe nada
# (la escala hace como antes), pero una pantalla configurada a mitad de sesión podría cambiarse al entrar: se avisa
[ -L "$C/etc/systemd/user/plasma-kwin_wayland.service.wants/markai-escala-antes.service" ] \
  || { echo "ERROR: no está activa la foto de pantallas de antes de KWin (markai-escala-antes)" >&2; exit 1; }
[ -e "$C/usr/lib/systemd/user/plasma-kwin_wayland.service" ] \
  || echo "AVISO: no hay plasma-kwin_wayland.service en la imagen: markai-escala-antes no correrá" >&2
# cada programa que lanza un servicio de Markai (y el resumen, que lo programa el brazo) tiene que estar dentro
# (26/11: sin comillas ni «;» al final; markai-foco.service la nombra dentro de «sh -c '…'» y salía «markai-cara'»)
faltan=$(for f in $(grep -ho "/usr/lib/markai[^ '\";]*" "$C"/usr/lib/systemd/user/markai-*.service) /usr/lib/markai/v3/sistema/resumen /usr/lib/markai/v3/sistema/alarma /usr/lib/markai/v3/sistema/rutina; do
  [ -e "$C$f" ] || echo "$f"; done)
[[ -z "$faltan" ]] || { echo "ERROR: faltan programas: $faltan" >&2; exit 1; }
mountpoint -q "$C/proc" || mount -t proc proc "$C/proc"   # onnxruntime lee /proc/cpuinfo al cargar
# la palabra «Markai» carga dentro (onnxruntime de Ubuntu + los modelos) y oye su propio «no» (un segundo de silencio)
chroot "$C" python3 -c "import sys; sys.path.insert(0, '/usr/lib/markai/v3/sistema'); import palabra; p = palabra.Palabra.cargar(); sys.exit(p is None or p.oir(bytes(32000)))" \
  || { echo "ERROR: la palabra «Markai» no carga" >&2; exit 1; }
# y el oído (el dictado) importa entero dentro: le faltaba palabra.py y markai-dictado se caía al arrancar
chroot "$C" python3 -c "import importlib.machinery as m, importlib.util as u; c = m.SourceFileLoader('oido', '/usr/lib/markai/v3/sistema/oido'); c.exec_module(u.module_from_spec(u.spec_from_loader('oido', c)))" \
  || { echo "ERROR: el oído (markai-dictado) no arranca" >&2; exit 1; }
# el dictado sin internet (25/11): sus huellas dentro, sus licencias, y Canary carga y oye 1 s de silencio sin
# «Illegal instruction» (en esta máquina; en el Asus lo midió el banco de voz). Su puerta en cada sesión y la bajada
# para los equipos que no lo traigan, activas
if [[ $ARQ == amd64 ]]; then
  python3 -I "$ORIGEN/v3/sistema/dictado_local.py" comprobar "$C/usr/lib/markai/dictado" \
    || { echo "ERROR: el dictado sin internet no cuadra con sus huellas" >&2; exit 1; }
  chroot "$C" python3 /usr/lib/markai/v3/sistema/dictado_local.py --probar >/dev/null \
    || { echo "ERROR: el dictado sin internet (Canary) no carga" >&2; exit 1; }
  # la voz sin internet (JC 26/11, davefx): sus huellas (y nada vetado, como la ald de «lessac») y que diga una frase
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" comprobar "$C/usr/lib/markai/voz/piper" \
    || { echo "ERROR: la voz sin internet no cuadra con sus huellas" >&2; exit 1; }
  chroot "$C" python3 /usr/lib/markai/v3/sistema/voz_local.py --probar >/dev/null \
    || { echo "ERROR: la voz sin internet (Piper davefx) no habla" >&2; exit 1; }
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" comprobar "$C/usr/lib/markai/voz/piper-en" rapida_en \
    || { echo "ERROR: la voz en inglés (Kristin) no cuadra con sus huellas" >&2; exit 1; }
  chroot "$C" env MARKAI_IDIOMA=en python3 /usr/lib/markai/v3/sistema/voz_local.py --probar >/dev/null \
    || { echo "ERROR: la voz en inglés (Piper Kristin) no habla" >&2; exit 1; }
  python3 -I "$ORIGEN/v3/sistema/voz_local.py" comprobar "$C/usr/lib/markai/voz/piper-it" rapida_it \
    || { echo "ERROR: la voz en italiano (Serena) no cuadra con sus huellas" >&2; exit 1; }
  chroot "$C" env MARKAI_IDIOMA=it python3 /usr/lib/markai/v3/sistema/voz_local.py --probar >/dev/null \
    || { echo "ERROR: la voz en italiano (Piper Serena) no habla" >&2; exit 1; }
fi
# la natural (Kokoro) no va en la ISO (se baja en equipos modernos) y nada vetado por su huella en ningún sitio de la voz
[ ! -e "$C/usr/lib/markai/voz/kokoro" ] \
  || { echo "ERROR: la voz natural (Kokoro) no va en la ISO: se baja en los equipos que dan para ella" >&2; exit 1; }
if [ -d "$C/usr/lib/markai/voz" ]; then
  vetadas=$(python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import voz_local as v; print(" ".join(v.vetadas(sys.argv[2])))' \
    "$ORIGEN/v3/sistema" "$C/usr/lib/markai/voz")
  [ -z "$vetadas" ] || { echo "ERROR: va dentro una voz vetada (licencia de investigación o rota): $vetadas" >&2; exit 1; }
fi
[ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-piper-es_ES-davefx.txt" ] && [ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-espeak-ng.txt" ] \
  && [ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-kokoro.txt" ] \
  && [ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-piper-en_US-kristin.txt" ] \
  && [ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-piper-it_IT-serena.txt" ] \
  || { echo "ERROR: faltan las licencias de la voz sin internet" >&2; exit 1; }
[ -L "$C/etc/systemd/system/timers.target.wants/markai-voz-natural-bajar.timer" ] \
  || { echo "ERROR: no está activa la bajada de la voz natural" >&2; exit 1; }
[ -L "$C/etc/systemd/user/sockets.target.wants/markai-voz-local.socket" ] \
  || { echo "ERROR: no está activa la voz sin internet (su socket)" >&2; exit 1; }
grep -qx 'usr/lib/markai/voz' "$TRABAJO/config/rootfs/excludes" \
  || { echo "ERROR: la voz sin internet no va en la capa de los modelos" >&2; exit 1; }
[ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-canary.txt" ] && [ -f "$C/usr/lib/markai/v3/sistema/modelos/LICENCIA-sherpa-onnx.txt" ] \
  || { echo "ERROR: faltan las licencias del dictado sin internet" >&2; exit 1; }
[ -L "$C/etc/systemd/user/sockets.target.wants/markai-dictado-local.socket" ] && [ -L "$C/etc/systemd/system/timers.target.wants/markai-dictado-bajar.timer" ] \
  || { echo "ERROR: no está activo el dictado sin internet (su socket o su bajada)" >&2; exit 1; }
grep -qx 'usr/lib/markai/dictado' "$TRABAJO/config/rootfs/excludes" \
  || { echo "ERROR: el dictado sin internet no va en la capa de los modelos" >&2; exit 1; }
# los programas del sistema que usa el agente (llavero, avisos, capturas, sonido, música, temporizadores)
faltan=$(for p in secret-tool notify-send spectacle pw-play pw-record wpctl gdbus busctl xdg-open systemd-run lspci lpstat lpadmin \
  lpinfo net avahi-browse bluetoothctl setfacl soffice scanimage img2pdf pdftotext qpdf udisksctl kscreen-doctor \
  powerprofilesctl unattended-upgrade rsync kdeconnect-cli syncthing; do
  chroot "$C" sh -c "command -v $p" >/dev/null || echo "$p"; done)
[[ -z "$faltan" ]] || { echo "ERROR: al agente le faltan: $faltan" >&2; exit 1; }
# JC 25/11: el ecosistema (los botones de Markai en el celular; Syncthing de cada persona, sin activar y escondido)
[ -x "$C/usr/lib/markai/v3/sistema/celular-boton" ] && [ -f "$C/usr/lib/systemd/user/markai-equipos.service" ] \
  && [ ! -e "$C/etc/systemd/user/default.target.wants/markai-equipos.service" ] \
  && [ ! -e "$C/usr/share/applications/syncthing-ui.desktop" ] && [ ! -e "$C/usr/share/applications/syncthing-start.desktop" ] \
  || { echo "ERROR: el celular o mis equipos no quedaron como deben (botones, servicio sin activar, lanzadores escondidos)" >&2; exit 1; }
# Revisión 26/11: el celular no puede abrir aquí la ventana para editar los comandos de KDE Connect (kdeconnect-app)
[ ! -e "$C/usr/bin/kdeconnect-app" ] && [ ! -e "$C/usr/share/applications/org.kde.kdeconnect.app.desktop" ] \
  || { echo "ERROR: kdeconnect-app sigue a mano del celular (plugin «Ejecutar orden», setup)" >&2; exit 1; }
# Asus 26/11: lo apartado con dpkg-divert, fuera de las carpetas que se leen solas (systemd-xdg-autostart-generator
# arrancaba KDE Connect desde «….desktop.markai-apagado» en /etc/xdg/autostart)
[ -z "$(find "$C/etc/xdg/autostart" "$C/usr/share/applications" "$C/usr/share/dbus-1/services" -name '*.markai-*' 2>/dev/null)" ] \
  && [ -e "$C/usr/share/markai/desviados/org.kde.kdeconnect.daemon.desktop.markai-apagado" ] \
  || { echo "ERROR: lo apartado con dpkg-divert sigue en una carpeta que se lee sola (autostart, applications, D-Bus)" >&2; exit 1; }
[ -f "$TRABAJO/binary/live/modelos.squashfs" ] || { echo "ERROR: falta la capa de la IA" >&2; exit 1; }
if [[ $IDIOMA == es* ]]; then   # las carpetas de la persona, en español (Asus 17/11)
  chroot "$C" sh -c "command -v xdg-user-dirs-update" >/dev/null || { echo "ERROR: falta xdg-user-dirs" >&2; exit 1; }
  grep -q '^DOWNLOAD=Descargas$' "$C/etc/xdg/user-dirs.defaults" && [ -d "$C/etc/skel/Descargas" ] \
    && grep -qF 'XDG_DOWNLOAD_DIR="$HOME/Descargas"' "$C/etc/skel/.config/user-dirs.dirs" && [ ! -e "$C/etc/skel/Desktop" ] \
    || { echo "ERROR: las carpetas de la persona no saldrían en español" >&2; exit 1; }
fi
# JC 26/11: el vidrio en todo el sistema (barra de arriba, ventanas, menús, avisos): el estilo Kvantum con los dos temas
# de Markai, por defecto para cada persona nueva, la barra de título al 66 % y GTK en oscuro con Breeze
ls "$C"/usr/lib/*/qt6/plugins/styles/libkvantum.so >/dev/null 2>&1 && ls "$C"/usr/lib/*/qt5/plugins/styles/libkvantum.so >/dev/null 2>&1 \
  && [ -f "$C/usr/share/Kvantum/Markai/Markai.kvconfig" ] && [ -f "$C/usr/share/Kvantum/Markai/Markai.svg" ] \
  && [ -f "$C/usr/share/Kvantum/MarkaiLigero/MarkaiLigero.kvconfig" ] && [ -f "$C/usr/share/Kvantum/MarkaiLigero/MarkaiLigero.svg" ] \
  && grep -qx 'theme=Markai' "$C/etc/skel/.config/Kvantum/kvantum.kvconfig" && grep -qx 'widgetStyle=kvantum' "$C/etc/xdg/kdeglobals" \
  && grep -qx 'BackgroundNormal=10,13,23,168' "$C/etc/xdg/kdeglobals" && grep -qx 'gtk-theme-name=Breeze' "$C/etc/xdg/gtk-3.0/settings.ini" \
  && [ -d "$C/usr/share/themes/Breeze/gtk-3.0" ] && grep -q '"Version": "3.2"' "$C/usr/share/plasma/desktoptheme/markai/metadata.json" \
  || { echo "ERROR: el vidrio de Markai no quedó en todo el sistema (Kvantum, sus temas, la barra de título o GTK)" >&2; exit 1; }
# JC 30/11: el cristal claro (el botón «Claro» de Apariencia) y los iconos propios de Preferencias
[ -f "$C/usr/share/Kvantum/MarkaiClaro/MarkaiClaro.kvconfig" ] && [ -f "$C/usr/share/Kvantum/MarkaiClaroLigero/MarkaiClaroLigero.svg" ] \
  && [ -f "$C/usr/share/color-schemes/MarkaiClaro.colors" ] && [ -f "$C/usr/share/plasma/desktoptheme/markai-claro/translucent/widgets/panel-background.svg" ] \
  && [ -f "$C/usr/share/plasma/look-and-feel/org.markai.os.claro/contents/defaults" ] \
  && grep -qx 'DefaultLightLookAndFeel=org.markai.os.claro' "$C/etc/xdg/kdeglobals" \
  && [ -f "$C/usr/share/icons/markai/preferences/preferences-system-bluetooth.svg" ] && grep -qx 'Directories=apps,places,preferences,devices,status' "$C/usr/share/icons/markai/index.theme" \
  || { echo "ERROR: el cristal claro o los iconos propios de Markai no quedaron en el sistema" >&2; exit 1; }
grep -q '^loginMode=emptySession$' "$C/etc/xdg/ksmserverrc" || { echo "ERROR: el escritorio volvería a abrir las ventanas de la vez anterior" >&2; exit 1; }
grep -q modelos.squashfs "$C/etc/calamares/modules/unpackfs.conf" || { echo "ERROR: el instalador no copiaría la IA" >&2; exit 1; }
# Auditoría 22/11: Firefox con parches solos, actualizaciones solo firmadas, aviso semanal, IA con llave, brazo que mira
grep -q 'site=packages.mozilla.org' "$C/etc/apt/apt.conf.d/52markai-mozilla" || { echo "ERROR: Firefox no se parchearía solo" >&2; exit 1; }
[ -f "$C/usr/share/markai/firma/actualizaciones.pem" ] && [ -x "$C/usr/sbin/markai-actualizar" ] \
  || { echo "ERROR: faltan la llave pública de las actualizaciones o markai-actualizar" >&2; exit 1; }
# JC 26/11: y la de reserva, la misma que la del repositorio (sin ella, solo en una ISO de PRUEBA)
if [[ -f $RESERVA_PEM ]] || [[ -z "${PRUEBA:-}" ]]; then
  cmp -s "$C/usr/share/markai/firma/reserva.pem" "$RESERVA_PEM" \
    || { echo "ERROR: falta la llave de reserva de las actualizaciones en el sistema (o no es la del repositorio)" >&2; exit 1; }
fi
chroot "$C" sh -c "command -v openssl" >/dev/null || { echo "ERROR: falta openssl (comprueba las firmas)" >&2; exit 1; }
[ -L "$C/etc/systemd/user/graphical-session.target.wants/markai-actualizaciones.timer" ] \
  || { echo "ERROR: no está activo el aviso semanal de actualizaciones" >&2; exit 1; }
chroot "$C" getent group markai-llave-ia >/dev/null && grep -q 'ia llave' "$C/etc/systemd/system/markai-ia.service" \
  || { echo "ERROR: la IA local no tendría llave" >&2; exit 1; }
grep -q 'ExecStart=/usr/bin/python3 -s -E /usr/lib/markai/v3/nucleo/nucleo.py' "$C/usr/lib/systemd/user/markai-nucleo.service" \
  && grep -q '^CapabilityBoundingSet=CAP_SYS_PTRACE$' "$C/usr/lib/systemd/system/markai-brazo.service" \
  || { echo "ERROR: el brazo no podría comprobar que lo llama el núcleo de verdad" >&2; exit 1; }
mountpoint -q "$C/proc" || mount -t proc proc "$C/proc"
chroot "$C" /usr/lib/markai/llama/llama-server -m /usr/share/markai/ia/$IA.gguf --host 127.0.0.1 --port 18090 -c 2048 \
  >/dev/null 2>&1 & PID_IA=$!
for _ in $(seq 300); do curl -sf http://127.0.0.1:18090/health >/dev/null && break; sleep 2; done
RESPUESTA=$(curl -sf http://127.0.0.1:18090/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"¿Cuánto es 2 más 2? Solo el número."}],"max_tokens":8,"temperature":0,"chat_template_kwargs":{"enable_thinking":false}}' || true)
kill $PID_IA 2>/dev/null; wait $PID_IA 2>/dev/null || true
umount "$C/proc" 2>/dev/null || true
python3 -c "import json,sys; sys.exit('4' not in json.loads(sys.argv[1])['choices'][0]['message']['content'])" "$RESPUESTA" 2>/dev/null \
  || { echo "ERROR: la IA no contesta bien: $RESPUESTA" >&2; exit 1; }
echo "Comprobado: Markai OS $VERSION sobre Ubuntu 26.04 ($(chroot "$C" dpkg-query -W -f='${Version}' plasma-workspace)) en $SALIDA"
