# SPDX-License-Identifier: GPL-3.0-or-later
"""instalado · ¿quedó instalado (o quitado) de verdad? (JC 02/12, Asus 2912f)

JC pidió Obsidian; se instaló, pero Markai nunca se lo dijo. Regla (CORRECCIONES 02/12): toda instalación que empieza
Markai acaba con un aviso, y solo después de comprobar que quedó. Aquí solo se MIRA el sistema (sin root, sin red):
`flatpak info`, `dpkg-query` o `snap list`. True: está · False: no está · None: no se puede saber (sin la orden).

- `de_accion(herramienta, accion, args)`: lo que hay que mirar tras paquetes.instalar / quitar / instalar_oficial.
- `de_orden(orden)`: lo mismo para una orden de la terminal que instala o quita UN programa.
- `comprobar(tipo, paquete)`: mirarlo.
"""
import re
import shlex
import shutil
import subprocess

import catalogo
import terminal as terminal_mod

INSTALAN = {("paquetes", "instalar"), ("paquetes", "quitar"), ("paquetes", "instalar_oficial")}
ESPERA = 3600 + 60   # s: lo que el brazo deja a una instalación (verbos._tarea), y un margen


def nombre(paquete):
    """Lo que oye la persona: «GIMP», «Obsidian» (de «md.obsidian.Obsidian»), nunca el id técnico si se puede evitar."""
    n = catalogo.nombre_de(paquete)
    if n == paquete and catalogo.es_flathub(paquete):
        n = paquete.rsplit(".", 1)[-1]
    return n


def de_accion(herramienta, accion, args):
    """(tipo, paquete, quitar, nombre visible) o None."""
    if (herramienta, accion) not in INSTALAN:
        return None
    n = str((args or {}).get("nombre", "") or "").strip()
    if not n:
        return None
    if accion == "instalar_oficial":   # la receta se llama como su paquete de apt («google-chrome-stable»)
        import fuentes_oficiales
        receta = fuentes_oficiales.RECETAS.get(n, {})
        return ("apt", n, False, receta.get("nombre") or nombre(n))
    paquete = catalogo.paquete_de(n)
    tipo = "flatpak" if catalogo.es_flathub(paquete) else "apt"
    return (tipo, paquete, accion == "quitar", nombre(paquete))


_QUITA = {"apt": ("remove", "purge", "autoremove"), "apt-get": ("remove", "purge"), "nala": ("remove", "purge"),
          "flatpak": ("uninstall", "remove"), "snap": ("remove",)}


def de_orden(orden):
    """«flatpak install -y flathub md.obsidian.Obsidian» → ("flatpak", "md.obsidian.Obsidian", False, «Obsidian»);
    «sudo apt remove vlc» → ("apt", "vlc", True, «VLC»). None si la orden no instala ni quita UN programa."""
    hallado = terminal_mod.instala_programa(orden)
    if hallado:
        tipo, paquete = hallado
        if tipo == "deb":   # el nombre del archivo no siempre es el del paquete: no se puede mirar seguro
            return None
        return (tipo, paquete, False, nombre(paquete))
    orden = str(orden or "").strip()
    if not orden or re.search(r"[|<>`$\n;&]", orden):
        return None
    try:
        palabras = shlex.split(orden)
    except ValueError:
        return None
    while palabras and (palabras[0] in ("sudo", "pkexec") or palabras[0].startswith("-")):
        palabras = palabras[1:]
    if len(palabras) < 3 or palabras[1] not in _QUITA.get(palabras[0], ()):
        return None
    sueltas = [p for p in palabras[2:] if not p.startswith("-")]
    if len(sueltas) != 1:
        return None
    tipo = "apt" if palabras[0] in ("apt", "apt-get", "nala") else palabras[0]
    paquete = sueltas[0]
    if tipo == "apt" and not catalogo.NOMBRE_APT.fullmatch(paquete):
        return None
    return (tipo, paquete, True, nombre(paquete))


def _correr(argv):
    if not shutil.which(argv[0]):
        return None
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.returncode, p.stdout


def comprobar(tipo, paquete, correr=_correr):
    """True si está instalado, False si no, None si no se puede saber."""
    paquete = str(paquete or "")
    if tipo == "flatpak":
        r = correr(["flatpak", "info", paquete])   # en el sistema o en la cuenta
        return None if r is None else r[0] == 0
    if tipo == "apt":
        r = correr(["dpkg-query", "-W", "-f", "${db:Status-Abbrev}", "--", paquete])
        return None if r is None else (r[0] == 0 and r[1].startswith("ii"))
    if tipo == "snap":
        r = correr(["snap", "list", paquete])
        return None if r is None else r[0] == 0
    return None


def quedo(estado, quitar):
    """¿Quedó como se pidió? True / False / None (no se sabe)."""
    if estado is None:
        return None
    return (not estado) if quitar else bool(estado)
