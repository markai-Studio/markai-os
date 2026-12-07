#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# efi-reserva · la ruta de reserva de UEFI (EFI/BOOT/BOOTX64.EFI) con shim, el que firma Microsoft (beta 26/11), sin
# pisar nunca la de otro sistema, y Markai primero en el menú de la placa (doble arranque, 28/11).
#
# Por qué la ruta de reserva: muchos equipos arrancan por ahí (sin entrada propia en la placa, o si la borran).
# Calamares, con «installEFIFallback», copiaba ahí GRUB (firmado solo por Canonical) y con Secure Boot el equipo decía
# «Access Denied». Ese paso de Calamares va apagado y este lo deja bien: shim como BOOTX64.EFI y, a su lado, el GRUB,
# su grub.cfg y el gestor de llaves (mmx64.efi) que shim busca en su misma carpeta.
#
# Pero EFI/BOOT es de todos: con Windows u otro Linux (prueba de 28/11 con Debian), esa carpeta ya arranca su sistema.
# Solo se escribe si estaba vacía o ya era de Markai. «De Markai» = EFI/BOOT/markai.txt guarda la huella (sha256) del
# BOOTX64.EFI que puso Markai y el archivo sigue siendo ese; si otro sistema lo cambió, ya no es nuestra. Si es de
# otro, se deja tal cual estaba (también lo que haya copiado grub-install) y las actualizaciones de GRUB no la tocan
# (grub2/no_efi_extra_removable).
#
# Uso:  efi-reserva antes RAIZ                antes de «bootloader»: apunta cómo está EFI/BOOT (y la guarda)
#       efi-reserva RAIZ [ID [NOMBRE]]        después: EFI/BOOT (si toca) y la entrada NOMBRE la primera de la placa
# RAIZ: donde está montado el sistema instalado (la partición EFI, en RAIZ/boot/efi). ID: la carpeta de Markai en la
# partición EFI (markai: la misma que usan las actualizaciones de GRUB, que la sacan de GRUB_DISTRIBUTOR). NOMBRE: el
# de la entrada de la placa (Markai OS, también el de GRUB_DISTRIBUTOR). Lo lanza Calamares fuera del chroot. Sin
# partición EFI (arranque BIOS), no hace nada.
set -eu
GUARDA=${EFI_RESERVA_GUARDA:-/run/markai-efi-reserva}
SYS_EFI=${EFI_RESERVA_SYS:-/sys/firmware/efi}
MODO=despues
[ "${1:-}" = antes ] && { MODO=antes; shift; }
RAIZ=${1:?Uso: efi-reserva [antes] RAIZ [ID [NOMBRE]]}
ID=${2:-markai}
NOMBRE=${3:-Markai OS}
MARCA=markai.txt   # en EFI/BOOT: las huellas de lo que puso Markai (la placa solo mira los .efi)

# Lo primero: lo apuntado en otra instalación de esta misma sesión en vivo no vale para esta
[ "$MODO" = antes ] && rm -rf "$GUARDA"

montada() {   # ¿es un punto de montaje? (EFI_RESERVA_MONTADA: para las pruebas)
  [ "${EFI_RESERVA_MONTADA:-}" = "$1" ] && return 0
  mountpoint -q "$1" 2>/dev/null
}
ESP=""
for e in "$RAIZ/boot/efi" "$RAIZ/efi"; do
  if [ -d "$e/EFI" ] || { [ -d "$e" ] && montada "$e"; }; then ESP=$e; break; fi
done
[ -n "$ESP" ] || { echo "efi-reserva: sin partición EFI (arranque BIOS): nada que hacer"; exit 0; }

mayus() { printf '%s\n' "$1" | tr a-z A-Z; }   # printf: echo de sh entiende «\b» (\EFI\BOOT…) como borrar
huella() { { sha256sum "$1" 2>/dev/null || shasum -a 256 "$1"; } | cut -d' ' -f1; }
carpeta() {   # la carpeta EFI/$1 que haya (FAT no distingue mayúsculas; en otro sistema de archivos, la que exista)
  for c in "$ESP"/EFI/*/; do
    [ -d "$c" ] || continue
    [ "$(mayus "$(basename "$c")")" = "$(mayus "$1")" ] && { echo "${c%/}"; return; }
  done
  echo "$ESP/EFI/$1"
}
copiar() {   # de una vez: un corte no deja medio archivo con el nombre bueno
  cp "$1" "$2.nuevo" && mv -f "$2.nuevo" "$2" && cmp -s "$1" "$2"
}
BOOT=$(carpeta BOOT)
MIA=$(carpeta "$ID")

# ¿De quién es EFI/BOOT? libre (ningún BOOT*.EFI), nuestra (cada BOOT*.EFI tiene en la marca su misma huella) o
# ajena (Windows, otro Linux, otro derivado de Ubuntu con el mismo shim…)
de_quien() {
  hay=0
  for b in "$BOOT"/[Bb][Oo][Oo][Tt]*.[Ee][Ff][Ii]; do
    [ -f "$b" ] || continue
    hay=1
    [ -f "$BOOT/$MARCA" ] && grep -qxF "$(basename "$b") $(huella "$b")" "$BOOT/$MARCA" || { echo ajena; return; }
  done
  [ "$hay" = 1 ] && echo nuestra || echo libre
}

if [ "$MODO" = antes ]; then
  mkdir -p "$GUARDA/BOOT"
  estado=$(de_quien)
  [ -d "$BOOT" ] && cp -a "$BOOT/." "$GUARDA/BOOT/"
  echo "$estado" > "$GUARDA/estado"
  echo "efi-reserva: EFI/BOOT $estado (guardada en $GUARDA)"
  exit 0
fi

# Sin el «antes» (no debería pasar) solo se escribe si está libre: nunca se pisa a ciegas
estado=$(cat "$GUARDA/estado" 2>/dev/null || echo desconocida)
[ "$estado" = desconocida ] && [ "$(de_quien)" = libre ] && estado=libre

hecho=0
marca=""
for arq in x64 aa64 ia32; do
  ARQ=$(mayus "$arq")
  # solo la carpeta de Markai (ID): nunca se adopta la de otro sistema
  [ -f "$MIA/grub$arq.efi" ] || continue
  hecho=1
  case $estado in
    libre|nuestra) ;;
    *) continue ;;
  esac
  mkdir -p "$BOOT"
  if [ -f "$MIA/shim$arq.efi" ]; then
    copiar "$MIA/shim$arq.efi" "$BOOT/BOOT$ARQ.EFI"
    copiar "$MIA/grub$arq.efi" "$BOOT/grub$arq.efi"
    [ -f "$MIA/mm$arq.efi" ] && copiar "$MIA/mm$arq.efi" "$BOOT/mm$arq.efi"
    echo "efi-reserva: $BOOT/BOOT$ARQ.EFI = shim de $MIA (con grub$arq.efi al lado)"
  else
    copiar "$MIA/grub$arq.efi" "$BOOT/BOOT$ARQ.EFI"
    echo "efi-reserva: sin shim en $MIA: $BOOT/BOOT$ARQ.EFI = GRUB"
  fi
  # el GRUB firmado busca su grub.cfg (el que apunta al disco) junto a él: siempre el de esta instalación
  [ -f "$MIA/grub.cfg" ] && copiar "$MIA/grub.cfg" "$BOOT/grub.cfg"
  marca="${marca}BOOT$ARQ.EFI $(huella "$BOOT/BOOT$ARQ.EFI")
"
done
if [ -n "$marca" ]; then
  printf '%s' "$marca" > "$BOOT/$MARCA"
fi
[ "$hecho" = 1 ] || echo "efi-reserva: no encontré GRUB en $MIA: la ruta de reserva no se toca"

if [ "$estado" != libre ] && [ "$estado" != nuestra ]; then
  # De otro sistema: tal cual estaba. grub-install de Ubuntu copia ahí shim y fbx64.efi; lo nuevo se quita y lo de
  # antes vuelve, archivo por archivo
  if [ -d "$GUARDA/BOOT" ] && [ -d "$BOOT" ]; then
    for f in "$BOOT"/* "$BOOT"/.[!.]*; do
      [ -e "$f" ] || continue
      [ -e "$GUARDA/BOOT/$(basename "$f")" ] || rm -rf "$f"
    done
    for f in "$GUARDA/BOOT"/*; do
      [ -f "$f" ] || continue
      cmp -s "$f" "$BOOT/$(basename "$f")" || copiar "$f" "$BOOT/$(basename "$f")"
    done
    echo "efi-reserva: EFI/BOOT es de otro sistema (${estado}): la dejo como estaba"
  else
    echo "efi-reserva: EFI/BOOT de otro sistema o sin apuntar (${estado}): no la toco"
  fi
  # y que las actualizaciones de GRUB tampoco la pisen (el postinst de grub-efi lee esta respuesta)
  if [ -x "$RAIZ/usr/bin/debconf-set-selections" ] && [ -x "$RAIZ/usr/bin/dpkg" ]; then
    a=$(chroot "$RAIZ" dpkg --print-architecture 2>/dev/null || true)
    [ -n "$a" ] && echo "grub-efi-$a grub2/no_efi_extra_removable boolean true" \
      | chroot "$RAIZ" debconf-set-selections 2>/dev/null || true
  fi
fi
sync

# La entrada de Markai en la placa, la primera (sin esto, con Windows delante, se arrancaba Windows). grub-install
# la crea; si falta, se crea aquí. El resto del orden se respeta.
if [ "$hecho" = 1 ] && [ -d "$SYS_EFI" ] && command -v efibootmgr >/dev/null 2>&1; then
  fuente=$(findmnt -no SOURCE "$ESP" 2>/dev/null || true)
  partuuid=$(lsblk -no PARTUUID "$fuente" 2>/dev/null | head -1 || true)
  ruta=$(mayus "\\EFI\\$(basename "$MIA")\\")
  lista=$(efibootmgr 2>/dev/null || true)
  la_nuestra() {   # el número de la entrada que arranca EFI/<ID> de ESTA partición EFI (por su PARTUUID)
    printf '%s\n' "$lista" | while IFS= read -r l; do
      L=$(mayus "$l")
      printf '%s\n' "$L" | grep -q '^BOOT[0-9A-F]\{4\}' || continue
      printf '%s\n' "$L" | grep -qF "$ruta" || continue
      [ -z "$partuuid" ] || printf '%s\n' "$L" | grep -qF "$(mayus "$partuuid")" || continue
      printf '%s\n' "$l" | cut -c5-8
      break
    done
  }
  num=$(la_nuestra)
  if [ -z "$num" ] && [ -n "$fuente" ]; then
    disco=$(lsblk -no PKNAME "$fuente" 2>/dev/null | head -1 || true)
    parte=$(lsblk -no PARTN "$fuente" 2>/dev/null | head -1 || true)
    bin=""
    for b in shimx64.efi shimaa64.efi grubx64.efi grubaa64.efi; do [ -f "$MIA/$b" ] && { bin=$b; break; }; done
    if [ -n "$disco" ] && [ -n "$parte" ] && [ -n "$bin" ]; then
      efibootmgr -q -c -d "/dev/$disco" -p "$parte" -L "$NOMBRE" -l "\\EFI\\$(basename "$MIA")\\$bin" \
        && echo "efi-reserva: creada la entrada «${NOMBRE}» de la placa" || echo "efi-reserva: no pude crear la entrada de la placa"
      lista=$(efibootmgr 2>/dev/null || true)
      num=$(la_nuestra)
    fi
  fi
  orden=$(printf '%s\n' "$lista" | sed -n 's/^BootOrder: *//p' | head -1)
  if [ -n "$num" ]; then
    nuevo=$(echo "$num,$orden" | tr , '\n' | grep -v '^$' | awk '!visto[toupper($0)]++' | paste -sd, -)
    if [ "$nuevo" != "$orden" ]; then
      efibootmgr -q -o "$nuevo" && echo "efi-reserva: orden de arranque $nuevo («${NOMBRE}» primero)" \
        || echo "efi-reserva: no pude cambiar el orden de arranque"
    else
      echo "efi-reserva: «${NOMBRE}» ya es la primera de la placa"
    fi
  else
    echo "efi-reserva: no encontré la entrada «${NOMBRE}» en la placa"
  fi
fi
exit 0
