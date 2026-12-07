#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba del camino «pide permiso dentro del agua» sin pantalla: una cara falsa apunta lo que se le manda y
contesta como si la persona tocara «Sí». Comprueba que el ✅ llega al agente y que el agente lo hace.
Se ejecuta en la máquina de pruebas, con Markai OS montado y el archivo trabajo/nota.txt creado antes."""
import importlib.machinery
import importlib.util
import pathlib
import sys

cargador = importlib.machinery.SourceFileLoader("escuchar", "/usr/lib/markai/escuchar")
especie = importlib.util.spec_from_loader("escuchar", cargador)
e = importlib.util.module_from_spec(especie)
cargador.exec_module(e)


class CaraFalsa:
    def __init__(self):
        self.mandado, self.respondidos = [], set()

    def mandar(self, **orden):
        self.mandado.append(orden)

    def con_botones(self, espera=3):
        return True

    def mensajes(self):
        for orden in self.mandado:  # cada permiso que se pide, la persona toca «Sí» una vez
            if orden.get("estado") == "permiso" and orden["id"] not in self.respondidos:
                self.respondidos.add(orden["id"])
                yield {"decision": True, "id": orden["id"]}

    def abierta(self):
        return True

    def cerrar(self):
        self.mandado.append({"estado": "fin"})


e.CARA = CaraFalsa()
e.hablar_sin_esperar = lambda texto: None
respuesta = e.pedir_al_agente("Borra el archivo nota.txt (muévelo a la papelera)")
estados = [o.get("estado") for o in e.CARA.mandado if o.get("estado")]
permiso = next((o for o in e.CARA.mandado if o.get("estado") == "permiso"), {})
bien = 0
for nombre, ok in [
    ("pide permiso dentro del agua", "permiso" in estados),
    ("frase sencilla", "papelera" in permiso.get("texto", "")),
    ("el ✅ llega y lo hace", not pathlib.Path("/var/lib/markai/trabajo/nota.txt").exists()),
]:
    print(("✔ " if ok else "✘ ") + nombre)
    bien += ok
print(f"{bien} bien, {3 - bien} mal · estados: {estados} · respuesta: {respuesta[:120]}")
sys.exit(0 if bien == 3 else 1)
