#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# marca-sistema.sh · el nombre y la marca de Markai OS en el propio sistema (dentro del chroot de live-build).
# Debian permite derivados con otro nombre: se llama «Markai OS» y su marca no se ve (kit, regla de oro); ID_LIKE dice la base.
set -euo pipefail
ORIGEN="$(cd "$(dirname "$0")" && pwd)"

# Nombre del sistema (Ajustes › Acerca de, menú de arranque, consola). Se aparta el de Debian para que una
# actualización de base-files no lo vuelva a poner.
dpkg-divert --quiet --local --rename --add /usr/lib/os-release
cat > /usr/lib/os-release <<'OS'
PRETTY_NAME="Markai OS 3"
NAME="Markai OS"
VERSION_ID="3"
VERSION="3"
VERSION_CODENAME=trixie
ID=markai
ID_LIKE=debian
LOGO=markai
OS
ln -sf ../usr/lib/os-release /etc/os-release
# add-apt-repository (python-apt) busca la plantilla de la distribución por el ID: con ID=markai fallaba («could not
# find a distribution template for markai/resolute») y ningún PPA se podía añadir (prueba en Linux 28/11). La de la
# base (la primera de ID_LIKE) vale tal cual: mismo nombre de versión y mismos servidores.
BASE_ID=$(sed -n 's/^ID_LIKE="\{0,1\}\([a-z]*\).*/\1/p' /usr/lib/os-release)
mkdir -p /usr/share/python-apt/templates /usr/share/distro-info
ln -sf "$BASE_ID.info" /usr/share/python-apt/templates/markai.info
ln -sf "$BASE_ID.mirrors" /usr/share/python-apt/templates/markai.mirrors
ln -sf "$BASE_ID.csv" /usr/share/distro-info/markai.csv
printf 'Markai OS 3 \\n \\l\n\n' > /etc/issue
printf 'Markai OS 3\n' > /etc/issue.net

# Tema de escritorio (fondo, bloqueo, inicio de sesión, arranque): el nuestro, por encima de los de Debian
bash "$ORIGEN/tema/crear-tema.sh" /usr/share/desktop-base/markai-theme
update-alternatives --install /usr/share/desktop-base/active-theme desktop-theme /usr/share/desktop-base/markai-theme 100
update-alternatives --set desktop-theme /usr/share/desktop-base/markai-theme

# Navegador: sin las pestañas de bienvenida y de aviso de Mozilla al abrirlo por primera vez (se abrían junto a la
# ventana de Markai), sin estudios ni telemetría. YouTube puede sonar solo: «pon tal canción» la abre y suena (06/11).
# Sin la ventana de «acepta los términos» de Mozilla ni la de «¿traducir esta página?» al abrir la primera web (06/11)
POLITICAS='{"policies": {"OverrideFirstRunPage": "", "OverridePostUpdatePage": "", "DontCheckDefaultBrowser": true,
  "DisableTelemetry": true, "DisableFirefoxStudies": true, "NoDefaultBookmarks": true,
  "UserMessaging": {"WhatsNew": false, "ExtensionRecommendations": false, "FeatureRecommendations": false,
                    "UrlbarInterventions": false, "SkipOnboarding": true, "MoreFromMozilla": false},
  "SkipTermsOfUse": true,
  "Permissions": {"Autoplay": {"Allow": ["https://www.youtube.com", "https://music.youtube.com"]}},
  "Preferences": {"datareporting.policy.firstRunURL": {"Value": "", "Status": "locked"},
                  "browser.translations.automaticallyPopup": {"Value": false, "Status": "default"}}}}'
for d in /etc/firefox-esr/policies /etc/firefox/policies; do
  install -d "$d" && printf '%s\n' "$POLITICAS" > "$d/policies.json"
done

# Avisos abajo a la derecha, junto al dock (kit 3.8). Valor de serie para todas las personas (cada una puede cambiarlo).
install -D -m 644 /dev/stdin /etc/xdg/plasmanotifyrc <<'AVISOS'
[Notifications]
PopupPosition=BottomRight
AVISOS
# La cartera de KDE (el llavero donde Markai guarda las llaves de IA): sin el asistente de la primera vez. La crea y la
# abre sola pam_kwallet5 con la contraseña de entrar (libpam-kwallet5, ya en /etc/pam.d/sddm); así nunca sale la
# ventana «Introduzca la contraseña» (JC, 29/10). Con entrada automática no hay contraseña y queda cerrada: Markai no
# la toca (v3/sistema/llavero), para no sacar esa ventana.
install -D -m 644 /dev/stdin /etc/xdg/kwalletrc <<'CARTERA'
[Wallet]
First Use=false
Default Wallet=kdewallet
Close When Idle=false
CARTERA

# El acceso del escritorio en vivo: «Instalar Markai OS», no «Install Debian»
for f in /usr/share/applications/{calamares-,}install-debian.desktop /etc/skel/Desktop/{calamares-,}install-debian.desktop; do
  [[ -f "$f" ]] || continue
  # JC 15/12 (una ISO, dos idiomas): en inglés «Install Markai OS»; en español (Name[es]) como siempre; en italiano (Name[it])
  sed -i -e '/^Name\[/d' -e '/^Comment\[/d' -e 's/^Icon=.*/Icon=markai/' \
         -e 's/^Name=.*/Name=Install Markai OS\nName[es]=Instalar Markai OS\nName[it]=Installa Markai OS/' \
         -e 's/^Comment=.*/Comment=Install Markai OS on this computer\nComment[es]=Instala Markai OS en este computador\nComment[it]=Installa Markai OS su questo computer/' "$f"
done

# Instalador con nuestra marca
if [[ -d /etc/calamares ]]; then
  install -d /etc/calamares/branding/markai
  install -m 644 "$ORIGEN"/calamares/markai/{branding.desc,*.qml,*.png,*.svg,*.js,*.qss} /etc/calamares/branding/markai/
  sed -i 's/^branding: .*/branding: markai/' /etc/calamares/settings.conf
  # «Tus archivos» (corrección del 30/10: el instalador borró las fotos de JC): antes de elegir disco, qué hay en cada
  # uno y qué se pierde si se borra. Lo que hay lo mira discos-instalador.py al arrancar del USB, solo leyendo.
  install -m 755 "$ORIGEN/calamares/discos-instalador.py" /usr/lib/markai/discos-instalador
  # «Tu equipo» y «Para qué lo usarás» (fase 4): lo que ve equipo-instalador.py al arrancar del USB y lo que aplica
  # el paso «markai» al final de la instalación (controladores, programas por uso, efectos)
  install -m 755 "$ORIGEN/calamares/equipo-instalador.py" /usr/lib/markai/equipo-instalador
  install -m 755 "$ORIGEN/calamares/eleccion-instalador.py" /usr/lib/markai/eleccion-instalador
  MODULOS="$(dirname "$(ls -d /usr/lib/*/calamares/modules/partition | head -1)")"   # sin dpkg-dev en el sistema
  install -d "$MODULOS/markai" && install -m 644 "$ORIGEN"/calamares/modulos/markai/{main.py,module.desc} "$MODULOS/markai/"
  # Doble arranque (28/11): en «Manual», la partición EFI que ya hay (la de Windows y el otro Linux) aunque no se marque
  install -d "$MODULOS/markai-esp" && install -m 644 "$ORIGEN"/calamares/modulos/markai-esp/{main.py,module.desc} "$MODULOS/markai-esp/"
  printf 'qmlSearch: both\nqmlFilename: markai-equipo\nqmlLabel:\n    notes: "Tu equipo"\n    notes[en]: "Your computer"\n    notes[it]: "Il tuo computer"\n' > /etc/calamares/modules/notesqml@equipo.conf
  printf 'qmlSearch: both\nqmlFilename: markai-uso\nqmlLabel:\n    notes: "Para qué"\n    notes[en]: "What for"\n    notes[it]: "A cosa ti serve"\n' > /etc/calamares/modules/notesqml@uso.conf
  printf 'qmlSearch: both\nqmlFilename: markai-antes\nqmlLabel:\n    notes: "Tus archivos"\n    notes[en]: "Your files"\n    notes[it]: "I tuoi file"\n' > /etc/calamares/modules/notesqml@antes.conf
  # v3: «Internet» (Calamares 3.3 no trae página de wifi: la nuestra la conecta con NetworkManager y el paso
  # networkcfg la copia al sistema instalado) y «Tu IA» (la nube gratis con tu cuenta, tu llave o más tarde)
  printf 'qmlSearch: both\nqmlFilename: markai-red\nqmlLabel:\n    notes: "Internet"\n    notes[it]: "Internet"\n' > /etc/calamares/modules/notesqml@red.conf
  printf 'qmlSearch: both\nqmlFilename: markai-ia\nqmlLabel:\n    notes: "Tu IA"\n    notes[en]: "Your AI"\n    notes[it]: "La tua IA"\n' > /etc/calamares/modules/notesqml@ia.conf
  printf 'restartNowMode: user-checked\nrestartNowCommand: "systemctl -i reboot"\nnotifyOnFinished: false\nqmlSearch: both\n' \
    > /etc/calamares/modules/finishedq.conf
  # Secure Boot por la ruta de reserva (beta 26/11: el sistema instalado decía «Access Denied»): Calamares copiaba GRUB
  # (firmado solo por Canonical) como EFI/BOOT/BOOTX64.EFI. Su copia, apagada; efi-reserva pone ahí shim (firmado por
  # Microsoft) con GRUB y mmx64.efi al lado, justo después de «bootloader». Las actualizaciones de GRUB lo mantienen
  # (grub-install de Ubuntu 26.04 copia a la ruta de reserva salvo con grub2/no_efi_extra_removable, que no tocamos).
  install -m 755 "$ORIGEN/calamares/efi-reserva.sh" /usr/lib/markai/efi-reserva
  B=/etc/calamares/modules/bootloader.conf
  touch "$B"
  if grep -q '^installEFIFallback:' "$B"; then sed -i 's/^installEFIFallback:.*/installEFIFallback: false/' "$B"
  else printf 'installEFIFallback: false\n' >> "$B"; fi
  # La carpeta de Markai en la partición EFI: «markai», la misma que usan después las actualizaciones de shim y GRUB
  # (grub-install la saca de GRUB_DISTRIBUTOR="Markai OS": primera palabra en minúsculas). Con «Markai_OS» (la de la
  # marca), cada actualización dejaba otra carpeta, EFI/markai, y la de la instalación se quedaba con el shim viejo.
  if grep -q '^efiBootloaderId:' "$B"; then sed -i 's/^efiBootloaderId:.*/efiBootloaderId: "markai"/' "$B"
  else printf 'efiBootloaderId: "markai"\n' >> "$B"; fi
  # Doble arranque (28/11): EFI/BOOT solo si estaba vacía o ya era de Markai (nunca la de Windows u otro Linux): el
  # «antes» apunta de quién era antes de que grub-install la toque. Y la entrada «Markai OS», la primera de la placa.
  printf 'dontChroot: true\ntimeout: 60\nscript:\n  - "/usr/lib/markai/efi-reserva antes ${ROOT}"\n' \
    > /etc/calamares/modules/shellprocess@efiantes.conf
  printf 'dontChroot: true\ntimeout: 120\nscript:\n  - "/usr/lib/markai/efi-reserva ${ROOT} markai"\n' \
    > /etc/calamares/modules/shellprocess@efireserva.conf
  python3 - /etc/calamares/settings.conf <<'PASOS'
import re, sys
ruta = sys.argv[1]
t = open(ruta).read()
if "notesqml@antes" not in t:
    # Orden (v3): Internet primero (lo que viene después la usa), tu equipo, para qué, tu IA y, justo antes de los
    # discos, «Tus archivos». Solo en la fase que se ve.
    t = re.sub(r"(?m)^(  - partition)$", "  - notesqml@red\n  - notesqml@equipo\n  - notesqml@uso\n  - notesqml@ia\n"
               "  - notesqml@antes\n\\1", t, count=1)
    t = re.sub(r"(?m)^(  - sources-final)$", "\\1\n  - markai", t, count=1)   # con las fuentes ya puestas
    t = re.sub(r"(?m)^  - finished$", "  - finishedq", t, count=1)   # final propio: quitar el USB y reiniciar
    instancias = "".join(f"- id: {i}\n  module: notesqml\n  config: notesqml@{i}.conf\n"
                         for i in ("red", "equipo", "uso", "ia", "antes"))
    t = re.sub(r"(?m)^sequence:", "instances:\n" + instancias + "\nsequence:", t, count=1)
if "shellprocess@efireserva" not in t:
    # la ruta de reserva de UEFI con shim, justo después de instalar GRUB (efi-reserva)
    t, n = re.subn(r"(?m)^(  - bootloader)$", "\\1\n  - shellprocess@efireserva", t, count=1)
    if n != 1:
        sys.exit("ERROR: no encuentro el paso «bootloader» en settings.conf")
    instancia = "- id: efireserva\n  module: shellprocess\n  config: shellprocess@efireserva.conf\n"
    if re.search(r"(?m)^instances:\n", t):
        t = re.sub(r"(?m)^instances:\n", "instances:\n" + instancia, t, count=1)
    else:
        t = re.sub(r"(?m)^sequence:", "instances:\n" + instancia + "\nsequence:", t, count=1)
if "shellprocess@efiantes" not in t:
    # doble arranque: cómo estaba EFI/BOOT, justo antes de instalar GRUB; y la partición EFI de «Manual», antes de montar
    t, n = re.subn(r"(?m)^(  - bootloader)$", "  - shellprocess@efiantes\n\\1", t, count=1)
    t, m = re.subn(r"(?m)^(  - mount)$", "  - markai-esp\n\\1", t, count=1)
    if n != 1 or m != 1:
        sys.exit("ERROR: no encuentro los pasos «bootloader» y «mount» en settings.conf")
    t = re.sub(r"(?m)^instances:\n", "instances:\n- id: efiantes\n  module: shellprocess\n"
               "  config: shellprocess@efiantes.conf\n", t, count=1)
open(ruta, "w").write(t)
PASOS
  # Nombre del equipo de partida: «ana-markai», no el modelo de la placa (salía «prueba-virtualizationgenericplatform»).
  # Contraseña (JC, 01/11: la de Debian era «de banco»): 4 letras como mínimo y ninguna regla más. Sin libpwquality
  # (no baja de 6 y rechaza palabras de diccionario) y sin la casilla de contraseñas débiles: el mínimo siempre vale.
  python3 - /etc/calamares/modules/users.conf <<'NOMBRE'
import sys, yaml
ruta = sys.argv[1]
c = yaml.safe_load(open(ruta)) or {}
c["hostname"] = {"location": "EtcFile", "writeHostsFile": True, "template": "${first}-markai"}
c["passwordRequirements"] = {"nonempty": True, "minLength": 4, "maxLength": -1}
c["allowWeakPasswords"] = False
# JC 19/11: entrar sin contraseña es un error de seguridad. La casilla sale sin marcar y, aunque se marque, el paso
# markai (limpiar_entrada) quita la entrada automática: siempre se pide la contraseña al entrar.
c["doAutologin"] = False
c.pop("allowWeakPasswordsDefault", None)
# v3: la persona puede pedir al brazo (markai-brazo, con polkit) que instale o actualice; el grupo lo crea montar-sistema.sh
grupos = c.setdefault("defaultGroups", [])
# markai-llave-ia (auditoría 22/11): leer la llave de la IA local (/etc/markai/ia.llave)
for g in ("markai-brazo", "markai-llave-ia", "lpadmin", "sambashare"):  # el brazo; la IA; impresoras y carpetas compartidas
    if g not in grupos and not any(isinstance(x, dict) and x.get("name") == g for x in grupos):
        grupos.append(g)
open(ruta, "w").write("---\n" + yaml.safe_dump(c, allow_unicode=True, sort_keys=False, default_flow_style=False))
NOMBRE
  # Discos: nunca viene marcado borrar; la persona elige. Sin partición de intercambio: un archivo, que no estorba.
  install -D -m 644 /dev/stdin /etc/calamares/modules/partition.conf <<'DISCO'
efi:
    mountPoint: "/boot/efi"
    recommendedSize: 300MiB
    minimumSize: 32MiB
    label: "EFI"
userSwapChoices:
    - none
    - file
initialSwapChoice: file
drawNestedPartitions: false
alwaysShowPartitionLabels: true
initialPartitioningChoice: none
defaultFileSystemType: "ext4"
availableFileSystemTypes: ["ext4", "btrfs", "xfs"]
enableLuksAutomatedPartitioning: true
# Dicho a mano: con la capa por defecto, el Calamares de Ubuntu 26.04 (3.3.14) al «Borrar el disco» de un disco que ya
# tenía particiones solo creaba la EFI y dejaba el resto libre, sin sitio para el sistema (prueba del 05/11)
partitionLayout:
    - name: "Markai OS"
      filesystem: "unknown"
      mountPoint: "/"
      size: 100%
DISCO
  # Zona e idioma de partida (y con ellos el teclado): los de la sesión en vivo (sin esto proponía Nueva York, inglés de EE. UU.
  # y teclado estadounidense). La persona lo cambia en el mapa si vive en otro sitio.
  ZONA=Europe/Madrid; [[ -f /etc/markai/mercado ]] && . /etc/markai/mercado   # lo fija hacer-iso-debian.sh
  printf 'region: "%s"\nzone: "%s"\n' "${ZONA%%/*}" "${ZONA#*/}" > /etc/calamares/modules/locale.conf
  # La IA viene en su propia capa de la ISO (modelos.squashfs): el instalador también la copia.
  cat >> /etc/calamares/modules/unpackfs.conf <<'CAPA'
    -   source: "/run/live/medium/live/modelos.squashfs"
        sourcefs: "squashfs"
        destination: ""
CAPA
fi
