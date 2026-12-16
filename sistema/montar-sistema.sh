#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# montar-sistema.sh · convierte el sistema base en Markai OS v3: el agente pasa a ser parte del sistema.
# Se usa igual en la máquina de pruebas (sudo ./montar-sistema.sh) y al fabricar la ISO (lo llama instalar-desde-iso.sh).
# No descarga nada: usa lo que ya hay en la carpeta del proyecto y en el equipo.
#
# v3 (01/11): el agente vive en la sesión de cada persona (servicios systemd --user: núcleo, cara, oído y voz) y lo
# del sistema va aparte (la IA local y el brazo). Fuera lo de v2 que corría siempre: el panel del navegador
# (servidor.py + web), escuchar, la pantalla al hablar (piel/agua y el efecto de KDE), decir, el saludo y la
# bienvenida de v2 y el agente del sistema (markai.service). Se quedan la IA local, la voz, el oído y sus modelos.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }

ORIGEN="$(cd "$(dirname "$0")/.." && pwd)"
PROGRAMA=/usr/lib/markai
V3="$PROGRAMA/v3"
DATOS=/var/lib/markai
# Dentro del instalador o de la fábrica (chroot) no se arranca nada: /run puede ser el de otro sistema.
EN_MARCHA=0; [[ -d /run/systemd/system ]] && ! systemd-detect-virt --chroot -q && EN_MARCHA=1
avisar() { echo "AVISO: $*" >&2; }
# Markai OS 1 es escrito (JC, 04/11): MARKAI_SIN_VOZ=1 deja fuera la voz y el oído (ni servicios ni avisos)
SIN_VOZ="${MARKAI_SIN_VOZ:-0}"

# 1 · Usuario propio de Markai para lo del sistema (la IA elige con él su configuración), sin permisos ni entrada
getent group markai >/dev/null || groupadd --system markai
# La llave de la IA local (auditoría 22/11): la leen el servicio y las personas de este grupo (v3/sistema/ia llave)
# (Asus 23/11: nunca «markai-ia», que es el usuario dinámico de markai-ia.service; systemd-sysusers lo recrea al arrancar)
if grep -q '^markai-ia:' /etc/group; then groupdel markai-ia; fi
install -D -m 644 /dev/stdin /usr/lib/sysusers.d/markai.conf <<<'g markai-llave-ia -'
getent group markai-llave-ia >/dev/null || groupadd --system markai-llave-ia
id markai >/dev/null 2>&1 || useradd --system --gid markai --home-dir "$DATOS" --shell /usr/sbin/nologin markai

# 2 · Lo de v2 que v3 ya no usa: fuera (en una máquina que ya tenía v2; en la ISO nueva no está)
if [[ $EN_MARCHA == 1 ]]; then systemctl disable --now markai.service markai-personas.service 2>/dev/null || true; fi
rm -f /etc/systemd/system/{markai,markai-personas}.service /etc/systemd/system/markai.service.d/motor.conf
rmdir /etc/systemd/system/markai.service.d 2>/dev/null || true
rm -f /etc/xdg/autostart/markai-{saludo,escucha,brazo}.desktop /usr/share/applications/markai.desktop
rm -f /etc/dconf/db/local.d/00-markai && { command -v dconf >/dev/null && dconf update || true; }
rm -rf "$PROGRAMA"/{web,piel,plantillas} /usr/share/kwin/effects/markai-superficie
rm -f "$PROGRAMA"/{agente,frenos,herramientas,fechas,rutas,servidor,idioma}.py \
      "$PROGRAMA"/{saludo,bienvenida,personas,escuchar,decir,pantalla,brazo}
[[ -L "/etc/skel/Markai OS" ]] && rm -f "/etc/skel/Markai OS"   # la carpeta de trabajo del agente de v2

# 3 · Lo del sistema que se queda (de root: Markai no lo puede cambiar)
install -d -m 755 "$PROGRAMA"
install -m 644 "$ORIGEN/agente/equipo.py" "$PROGRAMA/"            # qué IA y qué efectos da el equipo
install -m 755 "$ORIGEN"/sistema/{markai-apps,efectos,esfera-estado,touchpad} "$PROGRAMA/"
install -m 755 "$ORIGEN/v3/sistema/ia" "$PROGRAMA/ia"             # la IA local, con hilos = núcleos físicos − 1
install -m 755 "$ORIGEN/v3/sistema/abrir" "$PROGRAMA/abrir"       # la esfera del dock abre la barra de v3
# Actualizaciones solo firmadas por Markai Studio (auditoría 22/11): la llave pública y quien la comprueba
install -D -m 644 "$ORIGEN/sistema/actualizacion/firma-actualizaciones.pem" /usr/share/markai/firma/actualizaciones.pem
# y la de reserva (JC 26/11: vale cualquiera de las dos; sirve para cambiar la principal si se pierde). TODO: hasta que JC
# añada firma-reserva.pem, no está (hacer-iso-ubuntu.sh no deja salir la ISO de la beta sin ella)
if [[ -f $ORIGEN/sistema/actualizacion/firma-reserva.pem ]]; then
  install -D -m 644 "$ORIGEN/sistema/actualizacion/firma-reserva.pem" /usr/share/markai/firma/reserva.pem
fi
install -m 755 "$ORIGEN/sistema/actualizacion/markai-actualizar" /usr/sbin/markai-actualizar
# Beta pública (25/11): dónde se buscan las actualizaciones de Markai por internet. De fábrica «[por decidir]» (el canal
# apagado); si ya hay una (puesta por una actualización o por una empresa), no se pisa
[[ -f /etc/markai/actualizaciones.conf ]] \
  || install -D -m 644 "$ORIGEN/sistema/actualizacion/actualizaciones.conf" /etc/markai/actualizaciones.conf
install -d -m 2770 -o markai -g markai "$DATOS"
install -m 644 "$ORIGEN"/sistema/markai-{instalar,quitar}@.service "$ORIGEN"/sistema/markai-{actualizar,controladores}.service /etc/systemd/system/
install -d -m 755 /etc/polkit-1/rules.d && install -m 644 "$ORIGEN/sistema/50-markai.rules" /etc/polkit-1/rules.d/
install -D -m 644 "$ORIGEN/sistema/wireplumber-markai.conf" /etc/wireplumber/wireplumber.conf.d/50-markai-virtio.conf
if [[ ! -f "$DATOS/config.json" ]]; then
  # Con llama.cpp (la IA de la ISO) se deja vacío: la elige «ia elegir» según el equipo hasta que la persona escoja otra
  MODELO="${MARKAI_MODELO-$(cd "$PROGRAMA" && python3 -c "from equipo import revisar; p = revisar()['propuesta']; print(p['modelo'] if p else '')")}"
  printf '{"modelo": "%s"}\n' "$MODELO" > "$DATOS/config.json"
  chown markai:markai "$DATOS/config.json"
fi

# 4 · El agente v3: núcleo, voz y oído (Python), los textos y lo de sistema (saludo, llavero)
rm -rf "$V3" && install -d -m 755 "$V3"/{nucleo,voz,idiomas,sistema,cara}
copiar_py() {  # programas de una pieza, sin sus pruebas ni sus dobles falsos
  find "$1" -maxdepth 1 -type f -name '*.py' ! -name 'prueba_*' ! -name 'test_*' ! -name 'dobles.py' \
    ! -name 'medir*.py' ! -name 'nucleo_falso.py' -exec install -m 644 {} "$2/" \;
}
copiar_py "$ORIGEN/v3/nucleo" "$V3/nucleo"
copiar_py "$ORIGEN/v3/voz" "$V3/voz"
install -m 644 "$ORIGEN"/v3/idiomas/*.json "$V3/idiomas/"
install -m 644 "$ORIGEN/v3/CONTRATO.md" "$V3/"
# foco (JC 24/11): un clic fuera cierra la barra también con una barra de antes (con la de ahora, ni arranca)
install -m 755 "$ORIGEN"/v3/sistema/{saludo,llavero,oido,resumen,alarma,actualizaciones,escala,foco,copias,novedades,rutina} "$V3/sistema/"
# el detector de voz del oído (JC 13/11): Silero VAD, MIT, 2,3 MB
install -m 644 "$ORIGEN/v3/sistema/vad.py" "$V3/sistema/"
# JC 25/11: los botones de Markai en el celular (lista cerrada: v3/nucleo/celular.py BOTONES)
install -m 755 "$ORIGEN/v3/sistema/celular-boton" "$V3/sistema/"
# JC 26/11: la guía de Markai (abre la guía desde cualquier menú; su lanzador, más abajo)
install -m 755 "$ORIGEN/v3/sistema/guia" "$V3/sistema/"
install -m 755 "$ORIGEN/v3/sistema/protector" "$V3/sistema/"   # JC 02/12: «Protector de pantalla» en Preferencias
install -m 755 "$ORIGEN/v3/sistema/aplicaciones" "$V3/sistema/"   # JC 03/12: «Aplicaciones» en Preferencias (desinstalar)
install -D -m 644 "$ORIGEN/v3/sistema/modelos/silero_vad.onnx" "$V3/sistema/modelos/silero_vad.onnx"
install -m 644 "$ORIGEN/v3/sistema/modelos/LICENCIA-silero-vad.txt" "$V3/sistema/modelos/"
# la palabra «Markai» (JC 20/11; encendida de fábrica desde el 27/11): palabra.py, los rasgos de openWakeWord y nuestro clasificador
# (el oído la importa; sin ella el dictado sigue, pero la palabra no se ofrece). prueba_instalador.py vigila esta lista
install -m 644 "$ORIGEN/v3/sistema/palabra.py" "$V3/sistema/"
install -m 644 "$ORIGEN"/v3/sistema/modelos/{oww-melspectrogram.onnx,oww-embedding.onnx,markai.npz,LICENCIA-openwakeword.txt} "$V3/sistema/modelos/"
# el dictado sin internet (beta, 25/11): el oído lo importa. El modelo (Canary, 239 MB) no va aquí: lo pone la ISO en
# /usr/lib/markai/dictado o lo baja markai-dictado-bajar tras una actualización; aquí solo el programa y sus licencias
install -m 644 "$ORIGEN/v3/sistema/dictado_local.py" "$V3/sistema/"
install -m 644 "$ORIGEN"/v3/sistema/modelos/{LICENCIA-canary.txt,LICENCIA-sherpa-onnx.txt} "$V3/sistema/modelos/"
# la voz sin internet (JC 26/11): Markai lo dice todo hablado. La rápida (Piper davefx, ~64 MB) la pone la ISO en
# /usr/lib/markai/voz/piper o la baja markai-dictado-bajar; la natural (Kokoro) la baja markai-voz-natural-bajar solo en
# equipos modernos. Aquí, el programa y sus licencias
install -m 644 "$ORIGEN/v3/sistema/voz_local.py" "$V3/sistema/"
install -m 644 "$ORIGEN"/v3/sistema/modelos/{LICENCIA-piper-es_ES-davefx.txt,LICENCIA-piper-en_US-kristin.txt,LICENCIA-piper-it_IT-serena.txt,LICENCIA-espeak-ng.txt,LICENCIA-kokoro.txt} "$V3/sistema/modelos/"
# quitar el fondo de una foto sin internet (JC 19/11): U²-Net pequeño, Apache-2.0, 4,4 MB (fondo.py mira su huella)
install -m 644 "$ORIGEN"/v3/sistema/modelos/{u2netp.onnx,LICENCIA-u2netp.txt} "$V3/sistema/modelos/"
for f in "$ORIGEN"/v3/voz/*.txt; do [[ -f "$f" ]] && install -m 644 "$f" "$V3/voz/"; done
# El oído: su librería (whisper + puente) la compila la fábrica de la ISO (gancho 8900), una por familia de procesador
if [[ $SIN_VOZ != 1 ]]; then
  ls "$ORIGEN"/v3/voz/liboido-whisper*.so >/dev/null 2>&1 && install -m 644 "$ORIGEN"/v3/voz/liboido-whisper*.so "$V3/voz/" \
    || avisar "falta liboido-whisper.so (v3/voz/compilar-oido.sh): el oído no arrancará"
fi
# Las frases grabadas («¿Sí?», «Listo»…): si no vienen hechas, se fabrican aquí con la voz del sistema (segundos)
install -d "$V3/voz/grabadas"
if ls "$ORIGEN"/v3/voz/grabadas/*.wav >/dev/null 2>&1; then
  install -m 644 "$ORIGEN"/v3/voz/grabadas/* "$V3/voz/grabadas/"
elif [[ $SIN_VOZ != 1 && -d "$PROGRAMA/voz/kokoro" ]]; then
  (cd "$V3/voz" && python3 hacer_grabadas.py "$V3/voz/grabadas" >/dev/null) || avisar "no se pudieron fabricar las frases grabadas"
fi
# La cara: programa en C++ ya compilado (gancho 8900 de la fábrica); en la máquina de pruebas, se compila si se puede
if [[ ! -x "$ORIGEN/v3/cara/markai-cara" ]] && command -v g++ >/dev/null && [[ -x /usr/lib/qt6/libexec/moc ]]; then
  sh "$ORIGEN/v3/cara/construir.sh" >/dev/null
fi
if [[ -x "$ORIGEN/v3/cara/markai-cara" ]]; then
  install -m 755 "$ORIGEN/v3/cara/markai-cara" "$V3/cara/"
  install -d "$V3/cara/qml" && install -m 644 "$ORIGEN"/v3/cara/qml/*.qml "$ORIGEN"/v3/cara/qml/*.js "$ORIGEN"/v3/cara/qml/*.qsb "$V3/cara/qml/"
  # los protectores de pantalla de diseño (JC 22/11): bucles H.264 e imágenes fijas
  install -d "$V3/cara/qml/protectores" && install -m 644 "$ORIGEN"/v3/cara/qml/protectores/* "$V3/cara/qml/protectores/"
  ln -sf "$V3/cara/markai-cara" /usr/bin/markai-cara
else
  avisar "falta markai-cara compilado (v3/cara/construir.sh): no habrá barra"
fi
# El dock (opción B, 07/11): igual que la cara
if [[ ! -x "$ORIGEN/v3/dock/markai-dock" ]] && command -v g++ >/dev/null && [[ -x /usr/lib/qt6/libexec/moc ]]; then
  sh "$ORIGEN/v3/dock/construir.sh" >/dev/null
fi
if [[ -x "$ORIGEN/v3/dock/markai-dock" ]]; then
  install -D -m 755 "$ORIGEN/v3/dock/markai-dock" "$V3/dock/markai-dock"
  install -d "$V3/dock/qml" && install -m 644 "$ORIGEN"/v3/dock/qml/*.qml "$ORIGEN"/v3/dock/qml/*.js "$ORIGEN"/v3/dock/qml/*.qsb "$V3/dock/qml/"
  # el vidrio de Markai (JC 24/11), el mismo de la barra: aunque el dock se hubiera construido antes de tenerlo
  install -m 644 "$ORIGEN/v3/cara/qml/Vidrio.qml" "$V3/dock/qml/Vidrio.qml"
  # y sus colores en claro y en oscuro (lupa 30/11: sin Tema.qml, ni Vidrio.qml ni Dock.qml cargan)
  install -m 644 "$ORIGEN/v3/cara/qml/Tema.qml" "$V3/dock/qml/Tema.qml"
  install -m 644 "$ORIGEN/v3/dock/markai-dock.desktop" /usr/share/applications/markai-dock.desktop
  # la papelera en el dock (JC 19/11): un lanzador propio que abre trash:/ (también sale en la lista de aplicaciones)
  install -m 644 "$ORIGEN/v3/dock/markai-papelera.desktop" /usr/share/applications/markai-papelera.desktop
else
  avisar "falta markai-dock compilado (v3/dock/construir.sh): no habrá dock"
fi
chmod -R a+rX "$V3"

# 5 · Servicios de la sesión de cada persona (systemd --user), activados para todas
U=/usr/lib/systemd/user
install -m 644 "$ORIGEN"/v3/sistema/markai-{nucleo,cara,saludo,llavero,dictado,actualizaciones,escala,escala-antes,copias,foco,novedades,dictado-local,voz-local}.service \
  "$ORIGEN"/v3/sistema/markai-{nucleo,dictado-local,voz-local}.socket "$ORIGEN"/v3/sistema/markai-{actualizaciones,copias,novedades}.timer \
  "$ORIGEN"/v3/sistema/markai-{copias,novedades,vidrio}.path "$ORIGEN/v3/sistema/markai-vidrio.service" "$U/"   # JC 24/11: el aviso suave de la copia; 25/11: Markai por internet y el dictado sin internet
install -m 644 "$ORIGEN/v3/dock/markai-dock.service" "$U/"
# JC 25/11: Syncthing de cada persona (mis equipos). No se activa: lo arranca el núcleo cuando ella lo pide
install -m 644 "$ORIGEN/v3/sistema/markai-equipos.service" "$U/"
UNIDADES="markai-nucleo.socket markai-nucleo.service markai-cara.service markai-saludo.service markai-llavero.service markai-dictado.service markai-dock.service markai-escala.service markai-escala-antes.service markai-actualizaciones.timer markai-copias.timer markai-copias.path markai-foco.service markai-novedades.timer markai-novedades.path markai-vidrio.path markai-dictado-local.socket markai-voz-local.socket"
for s in markai-oido markai-voz; do   # los escribe la pieza de voz (v3/voz)
  [[ $SIN_VOZ == 1 ]] && continue
  if [[ -f "$ORIGEN/v3/voz/$s.service" ]]; then install -m 644 "$ORIGEN/v3/voz/$s.service" "$U/"; UNIDADES+=" $s.service"
  else avisar "falta v3/voz/$s.service"; fi
done
systemctl --global enable $UNIDADES
install -D -m 644 "$ORIGEN/v3/sistema/org.markai.Cara.service" /usr/share/dbus-1/services/org.markai.Cara.service
install -D -m 755 "$ORIGEN/v3/sistema/60-markai-procesador" /usr/lib/systemd/user-environment-generators/60-markai-procesador
install -m 644 "$ORIGEN/v3/sistema/markai-cara.desktop" /usr/share/applications/markai.desktop
# El botón de arriba a la izquierda: el modo agente (JC 14/11); no sale en la lista de aplicaciones
install -m 644 "$ORIGEN/v3/sistema/markai-agente.desktop" /usr/share/applications/markai-agente.desktop
# JC 26/11: «Guía de Markai» en el inicio (su icono, markai-guia, viene con el tema de iconos de Markai)
install -m 644 "$ORIGEN/v3/sistema/markai-guia.desktop" /usr/share/applications/markai-guia.desktop
# JC 02/12: «Protector de pantalla» en Preferencias > Aspecto, junto a «Fondo de escritorio» (app externa de systemsettings)
install -D -m 644 "$ORIGEN/v3/sistema/markai-protector.desktop" /usr/share/plasma/systemsettings/externalmodules/markai-protector.desktop
# JC 03/12 («varios caminos»): «Aplicaciones» en Preferencias (desinstalar con el ratón) y lo que abre el «Desinstalar…»
# del dock (markai-aplicaciones:<app>, sin icono en la lista de aplicaciones)
install -D -m 644 "$ORIGEN/v3/sistema/markai-aplicaciones.desktop" /usr/share/plasma/systemsettings/externalmodules/markai-aplicaciones.desktop
install -m 644 "$ORIGEN/v3/sistema/markai-aplicaciones-abrir.desktop" /usr/share/applications/markai-aplicaciones-abrir.desktop
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications 2>/dev/null || true
# clic derecho en una imagen: «Poner como fondo de escritorio» (JC 30/11)
install -D -m 755 "$ORIGEN/v3/sistema/markai-fondo.desktop" /usr/share/kio/servicemenus/markai-fondo.desktop
# Sonido: cada salida nueva al 80 % (Markai «se oía bajito»). El micrófono sin eco (v3/voz/pipewire-eco.conf) aún no:
# falta medir lo que gasta en el PC viejo.
[[ -f "$ORIGEN/v3/voz/wireplumber-volumen.conf" ]] && \
  install -D -m 644 "$ORIGEN/v3/voz/wireplumber-volumen.conf" /usr/share/wireplumber/wireplumber.conf.d/60-markai-volumen.conf
# Wifi: las redes se guardan para el sistema, con su clave fuera de la cartera de KDE (Asus, 07/11: la red conectada
# en la sesión en vivo tenía la clave en la cartera; el instalador no la veía, volvía a pedirla y fallaba; y en el
# equipo instalado sin contraseña al entrar, la cartera saca su asistente). Equipo de una persona: es lo práctico.
install -D -m 644 /dev/stdin /etc/xdg/plasma-nm <<'NM'
[General]
SystemConnectionsByDefault=true
NM
# Carpetas compartidas (el técnico, 07/11: «comparte descargas con el computador de al lado»): Samba trae las
# «usershares» apagadas (máximo 0). Solo las de cada persona, solo lectura salvo que ella diga otra cosa.
if [[ -f /etc/samba/smb.conf ]] && ! grep -q "^ *usershare max shares" /etc/samba/smb.conf; then
  sed -i 's/^#   usershare max shares = 100/   usershare max shares = 100\n   usershare owner only = yes/' /etc/samba/smb.conf
fi
# El indexador de KDE (baloo) leía el contenido de todos los archivos al entrar por primera vez: en un portátil de 2
# núcleos le quita el procesador a la IA del equipo. Solo los nombres (Dolphin sigue buscando rápido; revisión 08/11)
install -D -m 644 /dev/stdin /etc/xdg/baloofilerc <<'BALOO'
[General]
only basic indexing=true
BALOO
# Portapapeles (JC 30/11): Klipper no guarda su historial en el disco (lo copiado, a veces una contraseña, no queda
# escrito). Y el reproductor (Haruna, viene en la ISO) abre por defecto el audio y el vídeo: ya hay uno aunque no
# haya internet al instalar. Los dos van también en la actualización (RUTAS_SISTEMA de plantilla.sh).
install -D -m 644 "$ORIGEN/sistema/xdg/klipperrc" /etc/xdg/klipperrc
install -D -m 644 "$ORIGEN/sistema/xdg/mimeapps.list" /etc/xdg/mimeapps.list
# 2912e: Firefox sin Pocket ni patrocinados (reemplaza el de marca-sistema.sh, que es de Markai; uno de otra mano no se pisa),
# LibreOffice sin el consejo del día, «Poner como fondo» en «Abrir con» (Gwenview), Preferencias sin lo técnico de KDE y
# sin el Centro de información. También en la actualización (RUTAS_SISTEMA de plantilla.sh).
for d in /etc/firefox /etc/firefox-esr; do
  [[ $d == /etc/firefox || -d $d ]] || continue
  if [[ ! -f $d/policies/policies.json ]] || grep -q 'datareporting.policy.firstRunURL' "$d/policies/policies.json"; then
    install -D -m 644 "$ORIGEN/sistema/xdg/firefox-policies.json" "$d/policies/policies.json"
  fi
done
install -D -m 644 "$ORIGEN/sistema/xdg/libreoffice-markai.xcd" /etc/libreoffice/registry/markai.xcd
install -D -m 644 "$ORIGEN/v3/sistema/markai-fondo-abrir.desktop" /usr/share/applications/markai-fondo.desktop
install -D -m 644 "$ORIGEN/sistema/xdg/kinfocenter.desktop" /usr/local/share/applications/org.kde.kinfocenter.desktop
python3 "$ORIGEN/sistema/efectos" --ocultar-sistema /etc/xdg/kdeglobals >/dev/null
# KDE Connect (el celular) no arranca solo al entrar (revisión 24/11): anunciaba el equipo y escuchaba en 1714-1764 en
# cualquier red, también en la de un café. Lo arranca Markai cuando la persona pide algo del celular
# (v3/nucleo/celular.py). Con dpkg-divert, el arranque automático y la activación por D-Bus (la del applet de la barra)
# quedan apartados aunque el paquete se actualice; en su sitio, un aviso con Hidden=true.
# Asus 26/11: apartar con dpkg-divert AL LADO del original no bastaba: systemd-xdg-autostart-generator también leía
# «org.kde.kdeconnect.daemon.desktop.markai-apagado» en /etc/xdg/autostart y KDE Connect arrancaba igual al entrar. Lo
# apartado va FUERA de las carpetas que se leen solas (autostart, applications, servicios de D-Bus): a DESVIADOS. Si ya
# estaba apartado al lado (las versiones de antes), se mueve ahí y el desvío se apunta otra vez (sin volver a su sitio).
DESVIADOS=/usr/share/markai/desviados
apartar() {   # apartar RUTA SUFIJO
  local f=$1 nuevo="$DESVIADOS/${1##*/}.$2" ahora
  ahora=$(dpkg-divert --truename "$f") || return 1
  [[ $ahora == "$nuevo" ]] && return 0
  mkdir -p "$DESVIADOS" || return 1
  if [[ $ahora == "$f" ]]; then
    dpkg-divert --local --rename --divert "$nuevo" --add "$f" >/dev/null
  else   # el desvío de antes, al lado del original: el apartado se mueve a DESVIADOS (el original nunca vuelve)
    if [[ -e $ahora || -L $ahora ]]; then mv -f "$ahora" "$nuevo" || return 1; fi
    dpkg-divert --local --no-rename --remove "$f" >/dev/null \
      && dpkg-divert --local --no-rename --divert "$nuevo" --add "$f" >/dev/null
  fi
}
for f in /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop /usr/share/dbus-1/services/org.kde.kdeconnect.service; do
  apartar "$f" markai-apagado
done
install -D -m 644 /dev/stdin /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop <<'KDEC'
# Markai OS: KDE Connect solo arranca cuando la persona lo pide a Markai (el original: /usr/share/markai/desviados)
[Desktop Entry]
Type=Application
Name=KDE Connect
Exec=/usr/bin/kdeconnectd
Hidden=true
X-GNOME-Autostart-enabled=false
KDEC
# Revisión 26/11: el celular podía abrir en este equipo la ventana de KDE Connect para editar los comandos (el plugin
# «Ejecutar orden» lanza kdeconnect-app cuando el celular pide «setup»). Markai no usa esa app (los botones los escribe
# v3/nucleo/celular.py): apartada con dpkg-divert, con su lanzador, aunque el paquete se actualice.
for f in /usr/bin/kdeconnect-app /usr/share/applications/org.kde.kdeconnect.app.desktop; do
  apartar "$f" markai-apagado
done
# Syncthing («mis cosas en todos mis equipos», JC 25/11) lo maneja Markai hablando: sus lanzadores («Start Syncthing»,
# su panel web) no salen en la lista de aplicaciones. Con dpkg-divert, aunque el paquete se actualice.
for f in /usr/share/applications/syncthing-start.desktop /usr/share/applications/syncthing-ui.desktop; do
  apartar "$f" markai-escondido
done
# Cuentas «solo trabajo» (revisión 29/11): en las cuentas que no son de administrador, ni Konsole, ni la terminal de
# Dolphin y Kate, ni órdenes con Alt+F2 (dpkg-statoverride: solo root y el grupo sudo; sobrevive a las actualizaciones
# de los paquetes). Lo que no cierra está dicho en sistema/terminal-solo-admin.sh y en el nivel de la cuenta.
bash "$ORIGEN/sistema/terminal-solo-admin.sh" || avisar "no pude dejar la terminal solo para el administrador"
# cups-browsed no hace falta (las impresoras de red se agregan con lpadmin «everywhere») y tuvo fallos graves en 2024:
# si llega como recomendado de otro paquete, no arranca (revisión 08/11)
if [[ -e /usr/lib/systemd/system/cups-browsed.service ]]; then systemctl mask cups-browsed.service; fi

# 6 · La tecla Super (Windows) abre y cierra la barra, en vez del menú de inicio. Para todas las personas: valor de
# serie de KWin en /etc/xdg (quien la cambie en Ajustes se queda con la suya). Se fusiona, no se pisa el archivo.
python3 - /etc/xdg/kwinrc <<'SUPER'
import configparser, sys
ruta = sys.argv[1]
c = configparser.ConfigParser(interpolation=None, strict=False)
c.optionxform = str
c.read(ruta)
if not c.has_section("ModifierOnlyShortcuts"):
    c.add_section("ModifierOnlyShortcuts")
c.set("ModifierOnlyShortcuts", "Meta", "org.markai.Cara,/Cara,org.markai.Cara,Alternar")
with open(ruta, "w") as f:
    c.write(f, space_around_delimiters=False)
SUPER

# 7 · Servicios del sistema: la IA local (llama.cpp) y el brazo (acciones con permisos, v3/brazo)
# El dictado sin internet (25/11): si el equipo no lo trae, se baja una vez (usuario de usar y tirar, sin privilegios). Con el
# modelo ya en /usr/lib/markai/dictado (la ISO) el servicio ni arranca. Solo el temporizador se activa. La misma unidad
# baja la voz sin internet (JC 26/11) si falta /usr/lib/markai/voz/piper. La voz natural (Kokoro), su propia unidad: solo
# en equipos modernos (AVX2 y ≥ 4 núcleos), una vez y con su huella.
install -m 644 "$ORIGEN"/v3/sistema/markai-{dictado-bajar,voz-natural-bajar}.{service,timer} /etc/systemd/system/
SISTEMA="markai-dictado-bajar.timer markai-voz-natural-bajar.timer"
if [[ -x "$PROGRAMA/llama/llama-server" ]]; then
  install -m 644 "$ORIGEN"/sistema/{markai-ia,markai-ia-bajar@}.service /etc/systemd/system/
  # Cede la CPU a la voz y al escritorio (peso bajo, nice 10, disco al final)
  [[ -f "$ORIGEN/v3/voz/markai-ia-ceder.conf" ]] && install -D -m 644 "$ORIGEN/v3/voz/markai-ia-ceder.conf" /etc/systemd/system/markai-ia.service.d/ceder.conf
  SISTEMA+=" markai-ia.service"
fi
B="$ORIGEN/v3/brazo"
if [[ -f "$B/instalar/markai-brazo.service" ]]; then
  # Lo mismo que v3/brazo/instalar/instalar.sh, sin recargar systemd ni D-Bus (aquí puede no haber nada en marcha).
  # El brazo no se activa: lo arranca D-Bus la primera vez que el núcleo lo llama.
  install -d -m 0755 /usr/lib/markai-v3/brazo
  install -m 0644 "$B"/{fichas,reglas,verbos,sistema,canal,formas_root,fuentes_oficiales}.py /usr/lib/markai-v3/brazo/
  install -m 0755 "$B/servicio.py" /usr/lib/markai-v3/brazo/servicio.py
  install -D -m 0644 "$B/instalar/markai-brazo.service" /usr/lib/systemd/system/markai-brazo.service
  install -D -m 0644 "$B/instalar/org.markai.Brazo.service" /usr/share/dbus-1/system-services/org.markai.Brazo.service
  install -D -m 0644 "$B/instalar/org.markai.Brazo.conf" /usr/share/dbus-1/system.d/org.markai.Brazo.conf
  install -D -m 0644 "$B/instalar/org.markai.brazo.policy" /usr/share/polkit-1/actions/org.markai.brazo.policy
  install -D -m 0644 "$B/instalar/50-markai-brazo.rules" /etc/polkit-1/rules.d/50-markai-brazo.rules
  # Quién puede pedirle cosas: las personas del grupo markai-brazo (el instalador mete en él a la persona que crea;
  # el invitado de la sesión en vivo no está: en la prueba del USB Markai no cambia el sistema)
  getent group markai-brazo >/dev/null || groupadd --system markai-brazo
  install -d -m 0755 -o root -g root /etc/markai/cuentas   # JC 29/11: el nivel de las cuentas estándar (lo escribe el brazo)
  [[ $EN_MARCHA == 1 ]] && { systemctl daemon-reload; systemctl reload dbus || true; }
else
  avisar "falta v3/brazo/instalar/markai-brazo.service: Markai no podrá instalar ni actualizar nada"
fi
if [[ -n "$SISTEMA" ]]; then
  if [[ $EN_MARCHA == 1 ]]; then
    systemctl daemon-reload && systemctl enable $SISTEMA && systemctl restart $SISTEMA   # restart: coge la versión nueva
  else
    systemctl enable $SISTEMA   # dentro del instalador no hay systemd en marcha: arrancará al encender
  fi
fi
echo "Markai OS v3 montado. Programa en $V3 · servicios de sesión: $UNIDADES · del sistema:${SISTEMA:- ninguno}."
