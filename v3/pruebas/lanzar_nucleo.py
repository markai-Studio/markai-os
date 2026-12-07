# SPDX-License-Identifier: GPL-3.0-or-later
"""Lanzador de pruebas del núcleo real (v3/nucleo/nucleo.py).

No toca el código del núcleo. Arranca el mismo núcleo, por el mismo socket,
pero con dobles en sus tres fronteras con el mundo, leídos de los ganchos
de prueba (ver comun.py):
  - MARKAI_PROVEEDORES   → la lista de IAs (falsas) en vez del llavero y Groq/Gemini de verdad;
  - MARKAI_BRAZO_SOCKET  → el brazo falso que apunta cada «permiso» y cada «hacer»
                           (en el sistema real será markai-brazo por D-Bus);
  - MARKAI_PRUEBA_BLOQUEO → un archivo con «yes»/«no» en vez de LockedHint de logind.
Si una variable no está, se usa lo del núcleo tal cual.
Cuando el núcleo acepte estos ganchos por sí mismo, este archivo sobra.
"""

import asyncio
import json
import logging
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "nucleo"))

import brazo as B          # noqa: E402
import frenos              # noqa: E402
import nucleo as N         # noqa: E402
import puente as P         # noqa: E402


class BrazoSocket(B.Brazo):
    """Habla con el brazo falso por un socket Unix (una línea JSON por mensaje)."""

    def __init__(self, ruta):
        self.ruta = ruta

    async def _pedir(self, mensaje):
        lector, escritor = await asyncio.open_unix_connection(self.ruta)
        try:
            escritor.write((json.dumps(mensaje, ensure_ascii=False) + "\n").encode())
            await escritor.drain()
            linea = await asyncio.wait_for(lector.readline(), 30)
            if not linea:
                # el brazo se cayó a mitad: como un error de D-Bus («NoReply»)
                raise ConnectionResetError("el brazo cerró sin contestar")
            return json.loads(linea)
        finally:
            escritor.close()

    async def permiso(self, verbo, args):
        r = await self._pedir({"tipo": "permiso", "verbo": verbo, "args": args})
        return r.get("permiso")

    async def hacer(self, verbo, args, ficha=None):
        r = await self._pedir({"tipo": "hacer", "verbo": verbo, "args": args, "permiso": ficha})
        r.setdefault("texto", "")
        return r


def proveedores_de_prueba():
    crudo = os.environ.get("MARKAI_PROVEEDORES")
    if not crudo:
        return None
    lista = []
    for p in json.loads(crudo):
        lista.append(P.Proveedor(nombre=p["nombre"], url=p["base_url"], modelos=[p.get("modelo") or "falso"],
                                 llave=p["nombre"] if p.get("llave") else None, local=bool(p.get("local"))))
    return lista


async def llave_de_prueba(nombre):
    return "llave-de-prueba"


def bloqueo_de_prueba():
    ruta = os.environ.get("MARKAI_PRUEBA_BLOQUEO")
    if not ruta:
        return None

    async def bloqueada():
        try:
            with open(ruta) as f:
                return f.read().strip() == "yes"
        except OSError:
            return False
    return bloqueada


async def principal():
    lista = proveedores_de_prueba()
    puente = P.Puente(proveedores=lista, leer_llave=llave_de_prueba, datos=frenos.DATOS) if lista is not None else None
    brazo = BrazoSocket(os.environ["MARKAI_BRAZO_SOCKET"]) if os.environ.get("MARKAI_BRAZO_SOCKET") else None
    nucleo = N.Nucleo(puente=puente, brazo=brazo, bloqueada=bloqueo_de_prueba())
    servidor = await nucleo.servir(N.ruta_socket())
    N._avisar_systemd("READY=1")
    await N.atender_hasta_parar(nucleo, servidor)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(principal())
