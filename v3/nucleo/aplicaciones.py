# SPDX-License-Identifier: GPL-3.0-or-later
"""aplicaciones · las apps que la persona puso, para desinstalarlas con el ratón (JC 03/12: «estas cosas requieren
varios caminos»: voz, clic derecho y Preferencias).

Solo MIRA el sistema (sin root ni red): `flatpak list` (las de Flathub, del sistema y de la cuenta) y lo que el agente
apuntó en su registro (frenos.INSTALADAS: también paquetes del sistema, como «gimp»). Lo que trae Markai de serie no
sale: Markai no trae apps de Flathub, y de los paquetes del sistema solo salen los que puso el agente.

Quitar NO se hace aquí: el núcleo convierte el clic en el pedido de siempre (paquetes.quitar con `freno`), que pasa por
los frenos (quitar_app: lo que puso el agente, un «sí»; lo demás, el botón) y por el brazo (_args_root). Cada fila:
    {"id": «md.obsidian.Obsidian» o «gimp», "nombre": «Obsidian», "icono": nombre o ruta del icono,
     "escritorio": [lanzadores sin .desktop], "freno": lo que se pide quitar, "de_markai": la puso el agente,
     "quitar": False si Markai no la sabe quitar (instalada solo en la cuenta: el brazo quita las del sistema)}
"""
import json
import pathlib
import re
import subprocess
import time

import catalogo
import frenos
import rutas

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}")   # un id de Flathub, un paquete o un lanzador
VIGENCIA = 20.0   # s: la lista se recuerda este rato (el inicio la pide cada vez que se abre)
_cache = {"t": 0.0, "lista": None}


def _correr(orden):
    try:
        r = subprocess.run(orden, capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.returncode, r.stdout


def _flatpaks(correr=_correr):
    """[(id, nombre, instalación «system»/«user»)] de las apps de Flathub (no los runtimes)."""
    r = correr(["flatpak", "list", "--app", "--columns=application,name,installation"])
    if not r or r[0] != 0:
        return []
    salida = []
    for linea in str(r[1] or "").splitlines():
        partes = [p.strip() for p in linea.split("\t")]
        if partes and catalogo.es_flathub(partes[0]):
            salida.append((partes[0], partes[1] if len(partes) > 1 and partes[1] else partes[0].rsplit(".", 1)[-1],
                           partes[2] if len(partes) > 2 else "system"))
    return salida


def _de_un_paquete(paquete, correr=_correr):
    """Un paquete del sistema que puso el agente → (instalado, [lanzadores], icono). Lee `dpkg-query` y `dpkg -L`."""
    r = correr(["dpkg-query", "-W", "-f", "${db:Status-Abbrev}", "--", paquete])
    if not r or r[0] != 0 or not str(r[1]).startswith("ii"):
        return False, [], ""
    r = correr(["dpkg", "-L", "--", paquete]) or (1, "")
    lanzadores = [l.strip() for l in str(r[1]).splitlines()
                  if re.fullmatch(r"/usr/share/applications/[^/]+\.desktop", l.strip())]
    icono = ""
    for l in lanzadores:
        try:
            m = re.search(r"^Icon=(.+)$", pathlib.Path(l).read_text(errors="replace"), re.M)
        except OSError:
            continue
        if m:
            icono = m.group(1).strip()
            break
    return True, [pathlib.Path(l).stem for l in lanzadores], icono or paquete


def _del_registro(app_id, nombre, registro):
    """El nombre con que el agente apuntó esta app de Flathub (si la puso él), o "". Igual que la busca el brazo
    (brazo._args_root): el id tal cual, o su nombre / la última parte del id."""
    if app_id in registro:
        return app_id
    for r in registro:
        p = catalogo.paquete_de(r)
        if p == app_id:
            return r
        if not catalogo.es_flathub(p) and rutas.normal(p) in (rutas.normal(nombre), rutas.normal(app_id.rsplit(".", 1)[-1])):
            return r
    return ""


def lista(correr=_correr, registro=None):
    """Las apps que puso la persona (o el agente), por nombre. Nunca lo de serie."""
    registro = [r for r in (frenos.apps_instaladas() if registro is None else registro) if isinstance(r, str)]
    filas, usados = [], set()
    for app_id, nombre, instalacion in _flatpaks(correr):
        suyo = _del_registro(app_id, nombre, registro)
        usados.add(suyo)
        filas.append({"id": app_id, "nombre": nombre, "icono": app_id, "escritorio": [app_id],
                      "freno": suyo or app_id, "de_markai": bool(suyo), "quitar": instalacion != "user"})
    for r in registro:
        if r in usados or catalogo.es_flathub(catalogo.paquete_de(r)) or not ID.fullmatch(r):
            continue   # una de Flathub que ya no está: no sale
        hay, lanzadores, icono = _de_un_paquete(catalogo.paquete_de(r), correr)
        if hay:
            filas.append({"id": r, "nombre": catalogo.nombre_de(r), "icono": icono, "escritorio": lanzadores,
                          "freno": r, "de_markai": True, "quitar": True})
    return sorted(filas, key=lambda f: rutas.normal(f["nombre"]))


def actual(nueva=False):
    """lista(), recordada unos segundos (el inicio la pide al abrirse). `nueva`: se vuelve a mirar."""
    if nueva or _cache["lista"] is None or time.monotonic() - _cache["t"] > VIGENCIA:
        _cache["lista"], _cache["t"] = lista(), time.monotonic()
    return _cache["lista"]


def olvidar():
    """Tras instalar o quitar algo: la próxima vez se mira de nuevo."""
    _cache["lista"] = None


def buscar(app, filas=None):
    """La fila de esta app (su id o uno de sus lanzadores, con o sin .desktop ni carpeta), o None. Lo que no está en la
    lista (lo de serie, o un nombre inventado) no se puede quitar por aquí."""
    texto = str(app or "").strip()
    if not texto or len(texto) > 300:
        return None
    texto = texto.rsplit("/", 1)[-1].removesuffix(".desktop")
    if not ID.fullmatch(texto):
        return None
    for f in (actual() if filas is None else filas):
        if texto == f["id"] or texto in f["escritorio"]:
            return f
    return None


def para_la_cara(filas, marcar=""):
    """Lo que dibuja la ventana «Aplicaciones» (sin el nombre del freno: eso es del núcleo)."""
    marcada = buscar(marcar, filas) if marcar else None
    return [{"id": f["id"], "nombre": f["nombre"], "icono": f["icono"], "quitar": f["quitar"],
             "marcada": f is marcada} for f in filas]


def quitables(filas):
    """Los lanzadores que el inicio puede ofrecer «Desinstalar…»."""
    return sorted({e for f in filas if f["quitar"] for e in f["escritorio"]})


if __name__ == "__main__":
    print(json.dumps(actual(), ensure_ascii=False, indent=1))
