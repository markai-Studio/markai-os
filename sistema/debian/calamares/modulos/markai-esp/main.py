#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paso «markai-esp» del instalador: la partición de arranque (EFI) que ya tiene el equipo, aunque en «Manual» nadie
la marque.

Doble arranque (probador, 28/11, Windows y otro Linux): en «Manual» Calamares solo avisaba «no hay partición EFI
configurada» y, si se seguía, su paso «bootloader» no instalaba GRUB (sin nada en /boot/efi se salta, con un aviso en
el registro). Markai no salía en el menú de la placa. Ahora, justo después de particionar y antes de montar: si el
equipo arranca por UEFI y nadie eligió partición EFI, se usa la que ya hay, sin formatearla: se monta en /boot/efi,
va al fstab y GRUB se instala ahí, al lado de Windows y del otro Linux.

Cuál: la del disco de «/». Si ese disco no tiene, la única de los demás discos internos. Nunca la de una memoria USB
ni la del medio del que arranca la sesión en vivo (con Ventoy el medio es /dev/mapper/ventoy, hijo de una partición;
su VTOYEFI también es FAT/EFI). Si no hay ninguna, o hay varias y no se sabe cuál, se para con un aviso claro antes de
copiar nada. La página «Tus archivos» (discos-instalador.py) dice lo mismo antes de elegir.
"""
import json
import os
import re
import subprocess

import libcalamares

# Tipo de partición EFI: GPT y MBR (0xef)
TIPOS_ESP = {"c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "0xef", "ef"}
FAT = {"vfat", "fat", "fat12", "fat16", "fat32"}
ETIQUETAS_NO = {"VTOYEFI"}   # la partición EFI de Ventoy: es de la memoria, no del equipo

AVISO_MANUAL = ("Vuelve a abrir el instalador y, en «Manual», marca la partición de arranque que quieras usar con el "
                "punto de montaje <b>/boot/efi</b> (sin formatearla), o crea una de 300 MB, FAT32, con la marca "
                "<b>boot</b>. «Borrar el disco» la crea sola.")


def _idioma():
    """Idioma de la sesión: «es», «en» o «it». Por el «locales=» del menú de arranque (/proc/cmdline); sin él, por LANG. Español si no."""
    try:
        m = re.search(r"(?:^|\s)locales=(\S+)", open("/proc/cmdline").read())
    except OSError:
        m = None
    codigo = (m.group(1) if m else os.environ.get("LANG", "")).lower()
    return "en" if codigo.startswith("en") else ("it" if codigo.startswith("it") else "es")


def _ingles():
    """¿Sesión en inglés?"""
    return _idioma() == "en"


AVISO_MANUAL_EN = ("Open the installer again and, in “Manual partitioning”, mark the startup partition you want to use with the "
                   "mount point <b>/boot/efi</b> (without formatting it), or create a 300 MB FAT32 one with the "
                   "<b>boot</b> flag. “Erase disk” creates one by itself.")


AVISO_MANUAL_IT = ("Riapri il programma di installazione e, in «Manuale», contrassegna la partizione di avvio che vuoi usare con il "
                   "punto di mount <b>/boot/efi</b> (senza formattarla), oppure creane una da 300 MB, FAT32, con il flag "
                   "<b>boot</b>. «Cancella il disco» ne crea una da solo.")

def pretty_name():
    return {"en": "Startup partition (EFI)", "it": "Partizione di avvio (EFI)"}.get(_idioma(), "Partición de arranque (EFI)")


def bloques():
    """Los dispositivos que ve el sistema (lsblk, en lista), después de que udev termine con lo recién particionado."""
    try:
        subprocess.run(["udevadm", "settle", "--timeout=20"], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        salida = subprocess.run(["lsblk", "-J", "-l", "-b", "-p", "-o",
                                 "PATH,PKNAME,TYPE,PARTTYPE,FSTYPE,UUID,PARTUUID,LABEL,RM,TRAN"],
                                capture_output=True, text=True, timeout=30).stdout
        return json.loads(salida).get("blockdevices", [])
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def medio_en_vivo():
    """El dispositivo del que arranca la sesión en vivo (/dev/sr0, /dev/sdb1, /dev/mapper/ventoy…)."""
    try:
        for linea in open("/proc/mounts"):
            dispositivo, punto = linea.split()[:2]
            if punto in ("/run/live/medium", "/lib/live/mount/medium"):
                return dispositivo
    except OSError:
        pass
    return ""


def disco(ruta, lista):
    """El disco de verdad de un dispositivo: sube por PKNAME hasta llegar a uno de tipo «disk» (Ventoy: dm → sdb1 → sdb)."""
    por_ruta = {}
    for b in lista:   # un dm con varios padres sale varias veces: vale el primero
        por_ruta.setdefault(b.get("path"), b)
    vistos = set()
    while ruta and ruta not in vistos:
        vistos.add(ruta)
        b = por_ruta.get(ruta)
        if b is None or b.get("type") in ("disk", "rom") or not b.get("pkname"):
            return ruta
        ruta = b.get("pkname")
    return ruta


def extraible(ruta_disco, lista):
    b = next((x for x in lista if x.get("path") == ruta_disco), {})
    return b.get("rm") in (True, 1, "1") or (b.get("tran") or "").lower() == "usb"


def candidatas(lista, disco_raiz=None, usb=""):
    """Las particiones EFI que puede usar Markai: ni del medio en vivo ni de Ventoy ni de memorias USB (salvo si «/»
    va en esa misma memoria)."""
    disco_usb = disco(usb, lista) if usb else None
    salen = []
    for b in lista:
        if b.get("type") != "part" or (b.get("parttype") or "").lower() not in TIPOS_ESP:
            continue
        if (b.get("fstype") or "").lower() not in FAT or (b.get("label") or "").upper() in ETIQUETAS_NO:
            continue
        d = disco(b.get("path"), lista)
        if d == disco_usb or (extraible(d, lista) and d != disco_raiz):
            continue
        salen.append((d, b))
    return salen


def elegir(particiones, lista, usb=""):
    """(ruta, fila de lsblk, motivo): «puesta» con la elegida, «falta» o «varias»."""
    raiz = next((p.get("device") for p in particiones if p.get("mountPoint") == "/"), None)
    disco_raiz = disco(raiz, lista) if raiz else None
    todas = candidatas(lista, disco_raiz, usb)
    mismas = [b for d, b in todas if d == disco_raiz]
    if mismas:
        return mismas[0]["path"], mismas[0], "puesta"
    if len(todas) == 1:
        return todas[0][1]["path"], todas[0][1], "puesta"
    return None, None, "varias" if todas else "falta"


def poner_esp(particiones, punto, lista, usb=""):
    """Devuelve (particiones, ruta elegida, motivo): «ya» si la persona eligió una, «puesta», «falta» o «varias»."""
    if any(p.get("mountPoint") == punto for p in particiones):
        return particiones, None, "ya"
    ruta, fila, motivo = elegir(particiones, lista, usb)
    if not ruta:
        return particiones, None, motivo
    nuevas = [dict(p) for p in particiones]
    actual = next((p for p in nuevas if p.get("device") == ruta), None)
    if actual is None:   # Calamares no la tenía en su lista: se añade como la deja «Instalación paralela»
        actual = {"device": ruta, "fs": "fat32", "fsName": "fat32", "uuid": fila.get("uuid") or "",
                  "partuuid": fila.get("partuuid") or "", "partlabel": "", "partattrs": 0,
                  "parttype": fila.get("parttype") or "", "features": {}, "claimed": False}
        nuevas.append(actual)
    if actual.get("mountPoint"):   # la tenía con otro punto (p. ej. /boot): no se le cambia nada a la persona
        return particiones, None, "falta"
    actual["mountPoint"] = punto
    actual["claimed"] = False   # no se formatea: es de todos los sistemas
    if (actual.get("fs") or "").lower() not in FAT:
        actual["fs"] = actual["fsName"] = "fat32"
    return nuevas, ruta, "puesta"


def para_calamares(valor):
    """Calamares solo recibe enteros de 32 bits desde Python (bp::extract<int> en pyboost/PythonHelper.cpp). Las
    marcas GPT de la partición de recuperación de Windows («partattrs», bit 63 = sin letra de unidad:
    0x8000000000000001) nos llegan como 9223372036854775809 y al devolverlas se paraba todo: «OverflowError: Python
    int too large to convert to C long» (amigo de JC, 12/12, Vivobook con Windows y Linux). Los que no caben van como
    texto en hexadecimal; ningún paso de después los lee (mount, fstab y bootloader usan device, uuid, fs y mountPoint)."""
    if isinstance(valor, dict):
        return {k: para_calamares(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [para_calamares(v) for v in valor]
    if isinstance(valor, int) and not isinstance(valor, bool) and not -2**31 <= valor < 2**31:
        return hex(valor)
    return valor


def run():
    gs = libcalamares.globalstorage
    if gs.value("firmwareType") != "efi":
        return None
    punto = gs.value("efiSystemPartition") or "/boot/efi"
    particiones = gs.value("partitions") or []
    nuevas, ruta, motivo = poner_esp(particiones, punto, bloques(), medio_en_vivo())
    if motivo == "ya":
        return None
    if motivo == "puesta":
        gs.insert("partitions", para_calamares(nuevas))
        libcalamares.utils.debug(f"markai-esp: nadie eligió partición EFI; uso la que ya hay: {ruta} en {punto}")
        return None
    if _idioma() == "it":
        if motivo == "varias":
            return ("Ci sono più partizioni di avvio (EFI)",
                    "Il disco su cui va Markai OS non ha una partizione di avvio (EFI) e sugli altri dischi ce ne sono "
                    "diverse: non so quale usare. Non è stato copiato niente del sistema.<br><br>" + AVISO_MANUAL_IT)
        return ("Manca la partizione di avvio (EFI)",
                "Questo computer si avvia con UEFI e nessun disco interno ha una partizione di avvio (EFI), quindi "
                "Markai OS non potrebbe avviarsi. Non è stato copiato niente del sistema.<br><br>" + AVISO_MANUAL_IT)
    if _ingles():
        if motivo == "varias":
            return ("There are several startup (EFI) partitions",
                    "The disk where Markai OS goes has no startup (EFI) partition, and the other disks have several: "
                    "I don't know which one to use. Nothing from the system has been copied.<br><br>" + AVISO_MANUAL_EN)
        return ("The startup partition (EFI) is missing",
                "This computer starts up with UEFI and no internal disk has a startup (EFI) partition, so "
                "Markai OS wouldn't be able to start. Nothing from the system has been copied.<br><br>" + AVISO_MANUAL_EN)
    if motivo == "varias":
        return ("Hay varias particiones de arranque (EFI)",
                "El disco donde va Markai OS no tiene partición de arranque (EFI) y en los otros discos hay varias: "
                "no sé cuál usar. No se ha copiado nada del sistema.<br><br>" + AVISO_MANUAL)
    return ("Falta la partición de arranque (EFI)",
            "Este computador arranca por UEFI y ningún disco interno tiene partición de arranque (EFI), así que "
            "Markai OS no podría arrancar. No se ha copiado nada del sistema.<br><br>" + AVISO_MANUAL)
