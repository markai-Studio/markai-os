#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba de las confirmaciones (JC, 27/10) sin micrófono ni pantalla: una respuesta grabada hace de voz y una cara
falsa apunta lo que se enseña. Comprueba: un «sí» hablado instala; un «no» no instala; quitar algo que trae el
sistema no vale con un «sí» de palabra (pide el botón). En la máquina de pruebas, con Markai OS montado."""
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, "/usr/lib/markai/voz/py")
import numpy as np  # noqa: E402

cargador = importlib.machinery.SourceFileLoader("escuchar", "/usr/lib/markai/escuchar")
e = importlib.util.module_from_spec(importlib.util.spec_from_loader("escuchar", cargador))
cargador.exec_module(e)


def grabar(texto):
    """Frase dicha por la voz del sistema, a 16 kHz (como si la dijera la persona)."""
    crudo, salida = tempfile.mktemp(suffix=".wav"), tempfile.mktemp(suffix=".wav")
    subprocess.run(["/usr/lib/markai/decir", "--guardar", crudo, texto], check=True, env={**os.environ, "MARKAI_VOZ": "em_alex"})
    w = wave.open(crudo)
    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
    n = int(len(x) * 16000 / w.getframerate())
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype("<i2")
    with wave.open(salida, "wb") as o:
        o.setnchannels(1), o.setsampwidth(2), o.setframerate(16000), o.writeframes(y.tobytes())
    return salida


class CaraFalsa:
    def __init__(self):
        self.mandado = []

    def mandar(self, **orden):
        self.mandado.append(orden)

    def con_botones(self, espera=3):
        return True

    def mensajes(self):
        return iter(())  # nadie toca la pantalla

    def abierta(self):
        return True

    def cerrar(self):
        pass


def instalado(paquete):
    return subprocess.run(["dpkg", "-s", paquete], capture_output=True).returncode == 0


def caso(pedido, respuesta, limite=120):
    os.environ["MARKAI_RESPUESTA"] = grabar(respuesta)
    e.CARA = CaraFalsa()
    e.hablar = e.hablar_sin_esperar = lambda texto: None
    import threading
    resultado = {}
    hilo = threading.Thread(target=lambda: resultado.setdefault("r", e.pedir_al_agente(pedido)), daemon=True)
    hilo.start()
    hilo.join(limite)
    return resultado.get("r", "(sin respuesta a tiempo)"), e.CARA.mandado


bien = 0
subprocess.run(["sudo", "apt-get", "remove", "-y", "-q", "sl"], capture_output=True)
r, _ = caso("Instala el programa sl", "Sí, instálalo.", 600)
ok = instalado("sl"); bien += ok; print(("✔" if ok else "✘"), "«sí» hablado → instala (sl)", "·", r[:90])
subprocess.run(["sudo", "apt-get", "remove", "-y", "-q", "cowsay"], capture_output=True)
r, _ = caso("Instala el programa cowsay", "No, déjalo.")
ok = not instalado("cowsay"); bien += ok; print(("✔" if ok else "✘"), "«no» hablado → no instala (cowsay)", "·", r[:90])
# Lo muy delicado (quitar lo que trae el sistema) no vale con un «sí» hablado: pide el botón
r, mandado = caso("Quita el programa nano", "Sí.", 60)
pidio_boton = any(o.get("estado") == "permiso" for o in mandado)
ok = pidio_boton and instalado("nano")
bien += ok; print(("✔" if ok else "✘"), "quitar algo del sistema con «sí» hablado → no lo quita, pide el botón", "·", r[:90])
print(f"{bien} bien, {3 - bien} mal")
sys.exit(0 if bien == 3 else 1)
