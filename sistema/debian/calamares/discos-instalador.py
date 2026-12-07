#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""discos-instalador.py · antes de instalar, mira qué hay en los discos del ordenador y lo deja para el instalador.

Lo lanza 1085-markai-instalador al arrancar del USB (como root). Escribe discos.js junto a la página «Tus archivos»
del instalador: cada disco con su tamaño, lo que tiene ocupado y si lleva Windows u otro sistema.
Corrección del 30/10: el instalador borró 230 GB de fotos de JC. Ahora, antes de tocar un disco, se dice bien grande
qué hay en él.

Doble arranque (28/11): también dice si el equipo arranca por UEFI y qué disco tiene ya partición de arranque (EFI),
para avisar antes de «Manual» (Markai usa la que hay; si no hay ninguna, hay que crearla).

Solo lee: cada partición se monta en modo lectura y sin reparar nada (ni el diario de ext4 ni el de NTFS), y se
desmonta al momento. Si algo no se puede montar, cuenta solo su tamaño.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

TIPOS_ESP = {"c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "0xef", "ef"}

DESTINO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/etc/calamares/branding/markai/discos.js")
# Opciones de montaje que no escriben nada en el disco, ni siquiera para reparar
SOLO_LEER = {
    "ext2": ["-o", "ro,noload"], "ext3": ["-o", "ro,noload"], "ext4": ["-o", "ro,noload"],
    "xfs": ["-o", "ro,norecovery"], "btrfs": ["-o", "ro,rescue=nologreplay"],
    "ntfs": ["-t", "ntfs-3g", "-o", "ro"], "ntfs3": ["-t", "ntfs-3g", "-o", "ro"],
    "vfat": ["-o", "ro"], "exfat": ["-o", "ro"], "hfsplus": ["-o", "ro"], "apfs": None,
}


def salida(orden, espera=20):
    try:
        return subprocess.run(orden, capture_output=True, text=True, timeout=espera).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def medio_en_vivo():
    """El disco del que arranca el USB (no se ofrece ni se cuenta)."""
    for linea in open("/proc/mounts"):
        dispositivo, punto = linea.split()[:2]
        if punto in ("/run/live/medium", "/lib/live/mount/medium"):
            return dispositivo
    return ""


def mirar_particion(p):
    """Lo ocupado y qué sistema o archivos personales hay. Nada se escribe."""
    opciones = SOLO_LEER.get(p.get("fstype") or "")
    if opciones is None:
        return 0, None
    with tempfile.TemporaryDirectory(prefix="markai-disco-", dir="/run") as punto:
        if subprocess.run(["mount", *opciones, p["path"], punto], capture_output=True, timeout=20).returncode:
            return 0, None
        try:
            v = os.statvfs(punto)
            ocupado = (v.f_blocks - v.f_bfree) * v.f_frsize
            raiz = pathlib.Path(punto)
            if (raiz / "Windows/System32").is_dir():
                sistema = "Windows"
            elif (raiz / "etc/os-release").is_file():
                nombre = dict(l.split("=", 1) for l in (raiz / "etc/os-release").read_text(errors="replace").splitlines() if "=" in l)
                sistema = nombre.get("NAME", "Linux").strip('"')
            elif (raiz / "System/Library/CoreServices").is_dir():
                sistema = "macOS"
            elif (raiz / "Users").is_dir() or (raiz / "home").is_dir():
                sistema = "archivos personales"
            else:
                sistema = None
        finally:
            subprocess.run(["umount", punto], capture_output=True, timeout=20)
    return ocupado, sistema


def rutas_dentro(d):
    """El disco y todo lo que cuelga de él (particiones y, con Ventoy, el /dev/mapper/ventoy de su partición)."""
    yield d.get("path")
    for h in d.get("children") or []:
        yield from rutas_dentro(h)


def describir(arbol, usb, mirar=mirar_particion):
    """Los discos del equipo para «Tus archivos»: ni el medio en vivo (aunque cuelgue de una partición, Ventoy) ni
    discos pequeños. «efi»: la partición de arranque que Markai usaría (nunca la VTOYEFI de Ventoy)."""
    discos = []
    for d in arbol.get("blockdevices", []):
        if d.get("type") != "disk" or d.get("size", 0) < 4 * 1024**3:
            continue
        if usb and usb in set(rutas_dentro(d)):
            continue
        hijos = d.get("children") or []
        ocupado, sistemas = 0, []
        efi = next((h["name"] for h in hijos if (h.get("parttype") or "").lower() in TIPOS_ESP
                    and (h.get("fstype") or "") == "vfat" and (h.get("label") or "").upper() != "VTOYEFI"), "")
        for p in hijos:
            usado, sistema = mirar(p)
            ocupado += usado
            if sistema and sistema not in sistemas:
                sistemas.append(sistema)
        discos.append({
            "nombre": (d.get("model") or "").strip() or d["name"],
            "tamano_gb": round(d["size"] / 1000**3),
            "ocupado_gb": round(ocupado / 1000**3, 1),
            "sistemas": sistemas,
            "particiones": len(hijos),
            "extraible": d.get("rm") in (True, 1, "1") or d.get("tran") == "usb",
            "efi": efi,
        })
    return discos


def main():
    usb = medio_en_vivo()
    arbol = json.loads(salida(["lsblk", "-J", "-b", "-o",
                               "NAME,PATH,TYPE,SIZE,FSTYPE,RM,TRAN,MODEL,PKNAME,PARTTYPE,LABEL"]) or "{}")
    discos = describir(arbol, usb)
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(".pragma library\n// Lo escribe discos-instalador.py al arrancar del USB.\nvar discos = "
                       + json.dumps(discos, ensure_ascii=False) + ";\nvar uefi = "
                       + json.dumps(os.path.isdir("/sys/firmware/efi")) + ";\n")


if __name__ == "__main__":
    main()
