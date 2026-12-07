#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# instalar-prueba-disco.sh DISCO · SOLO PARA PROBAR en una máquina virtual: instala el sistema en vivo de la ISO en
# DISCO sin clics (hace a mano lo esencial de Calamares: particiones, copiar las dos capas, arranque, usuario).
# Sirve para medir el sistema instalado (velocidad, memoria). El instalador de verdad (Calamares) lo prueba JC.
# BORRA EL DISCO entero. Uso, desde la sesión en vivo: sudo bash instalar-prueba-disco.sh /dev/vdb  [llave.pub]
set -euo pipefail
DISCO="$1"; LLAVE="${2:-}"
[[ $EUID -eq 0 ]] || { echo "Hay que lanzarlo con sudo." >&2; exit 1; }
[[ -b "$DISCO" ]] || { echo "No existe el disco $DISCO" >&2; exit 1; }
grep -q "$DISCO" /proc/mounts && { echo "$DISCO está en uso" >&2; exit 1; }
MEDIO=/run/live/medium/live
T=/mnt/markai-destino

# 1 · Particiones: arranque EFI (512 MB) + sistema (el resto)
wipefs -a "$DISCO"
sfdisk "$DISCO" <<'TABLA'
label: gpt
size=512MiB, type=U
type=L
TABLA
partprobe "$DISCO" 2>/dev/null || true; udevadm settle  # que el sistema vea las particiones nuevas antes de formatear
P1="${DISCO}1"; P2="${DISCO}2"
[[ -b "$P1" ]] || { P1="${DISCO}p1"; P2="${DISCO}p2"; }
mkfs.vfat -F 32 -n EFI "$P1"
mkfs.ext4 -F -L markai "$P2"

# 2 · Copiar las dos capas (sistema y IA), como hace el módulo unpackfs de Calamares
mkdir -p "$T" && mount "$P2" "$T"
for capa in filesystem modelos; do
  unsquashfs -f -d "$T" "$MEDIO/$capa.squashfs" >/dev/null
done
mkdir -p "$T/boot/efi" && mount "$P1" "$T/boot/efi"
install -m 644 "$MEDIO"/vmlinuz-* "$T/boot/" && install -m 644 "$MEDIO"/initrd.img-* "$T/boot/"

# 3 · Montajes, fstab, nombre y quitar lo que solo sirve en vivo
for d in dev dev/pts proc sys sys/firmware/efi/efivars run; do mkdir -p "$T/$d"; mount --bind "/$d" "$T/$d" 2>/dev/null || true; done
cat > "$T/etc/fstab" <<FSTAB
UUID=$(blkid -s UUID -o value "$P2") / ext4 errors=remount-ro 0 1
UUID=$(blkid -s UUID -o value "$P1") /boot/efi vfat umask=0077 0 1
FSTAB
echo markai-prueba > "$T/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 markai-prueba\n' > "$T/etc/hosts"
chroot "$T" apt-get purge -y -q live-boot live-boot-initramfs-tools live-config live-config-systemd calamares 2>/dev/null || true

# 4 · Persona de prueba (sin contraseña conocida; se entra con la llave) y arranque
chroot "$T" useradd -m -s /bin/bash -G sudo,audio,video,netdev,plugdev prueba
chroot "$T" passwd -l prueba
echo "prueba ALL=(ALL) NOPASSWD:ALL" > "$T/etc/sudoers.d/prueba" && chmod 440 "$T/etc/sudoers.d/prueba"
if [[ -n "$LLAVE" ]]; then
  install -d -m 700 -o 1000 -g 1000 "$T/home/prueba/.ssh"
  install -m 600 -o 1000 -g 1000 "$LLAVE" "$T/home/prueba/.ssh/authorized_keys"
fi
install -d "$T/etc/sddm.conf.d"
printf '[Autologin]\nUser=prueba\nSession=plasma\n' > "$T/etc/sddm.conf.d/prueba.conf"
chroot "$T" ssh-keygen -A >/dev/null 2>&1 || true   # la ISO viene sin llaves de máquina (cada equipo, las suyas)
chroot "$T" update-initramfs -u -k all >/dev/null
chroot "$T" grub-install --target=arm64-efi --efi-directory=/boot/efi --removable --no-nvram >/dev/null
chroot "$T" update-grub >/dev/null 2>&1

# 5 · Desmontar
sync
for d in run sys/firmware/efi/efivars sys proc dev/pts dev boot/efi; do umount "$T/$d" 2>/dev/null || true; done
umount "$T"
echo "Instalado en $DISCO. Apaga, quita la ISO y arranca desde el disco."
