# SPDX-License-Identifier: GPL-3.0-or-later
"""guardia_oido · que el oído nunca se quede apagado (amigo de JC 27/11: tras bajar la IA de 5,7 GB, Markai dejó de
escucharlo: ni el micro ni la palabra «Markai»).

Cambiar de IA reinicia llama-server y carga un modelo grande: unos minutos con la memoria apretada. Si en ese rato al
oído (markai-dictado.service) o al dictado sin internet (markai-dictado-local.socket) les pasa algo (el sistema mata
uno por falta de memoria, systemd deja de rearrancarlo tras varios fallos seguidos), antes nadie los levantaba.

El núcleo, que es quien sabe si el oído está conectado, mira cada poco: si el oído no está y su servicio no está en
marcha, lo levanta (borra el «fallido» de systemd y lo arranca). Solo son servicios de la sesión de la persona
(systemctl --user): nada de root, nada que no sea Markai. Fuera de Markai OS (sin esas unidades) no hace nada.
"""
import os
import pathlib
import shutil
import subprocess

OIDO = "markai-dictado.service"
DICTADO_LOCAL = ("markai-dictado-local.socket", "markai-dictado-local.service")
UNIDADES = pathlib.Path(os.environ.get("MARKAI_UNIDADES_USUARIO", "/usr/lib/systemd/user"))
CADA_S = 30.0          # cada cuánto se mira
FUERA_S = 30.0         # cuánto tiene que faltar el oído antes de levantarlo
ENTRE_INTENTOS_S = 120.0


def _correr(*argv):
    try:
        r = subprocess.run(["systemctl", "--user", *argv], capture_output=True, text=True, timeout=15)
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def en_markai(unidades=UNIDADES):
    """¿Está el oído de Markai instalado como servicio de la sesión?"""
    return bool(shutil.which("systemctl")) and (pathlib.Path(unidades) / OIDO).is_file()


def levantar(correr=_correr):
    """Levanta lo que esté caído (el oído y la puerta del dictado sin internet). → lista de lo levantado.
    Lo que ya está en marcha no se toca (ni se reinicia)."""
    levantadas = []
    for unidad in (DICTADO_LOCAL[0], OIDO):
        codigo, estado = correr("is-active", unidad)
        if codigo == 0 and estado == "active":
            continue
        if unidad == DICTADO_LOCAL[0]:
            correr("reset-failed", *DICTADO_LOCAL)
        else:
            correr("reset-failed", unidad)
        if correr("start", unidad)[0] == 0:
            levantadas.append(unidad)
    return levantadas


class Guardia:
    """Decide cuándo levantar el oído: falta más de FUERA_S y no se intentó hace menos de ENTRE_INTENTOS_S.
    `ahora` es el reloj monotónico del núcleo (así se prueba sin esperar)."""

    def __init__(self, fuera=FUERA_S, entre=ENTRE_INTENTOS_S):
        self.fuera, self.entre = fuera, entre
        self.falta_desde = None
        self.ultimo_intento = None

    def mirar(self, conectado, ahora, forzar=False):
        """True si toca levantarlo ahora. forzar: justo tras cambiar de IA (no espera FUERA_S, sí el respiro)."""
        if conectado:
            self.falta_desde = None
            return False
        if self.falta_desde is None:
            self.falta_desde = ahora
        if not forzar and ahora - self.falta_desde < self.fuera:
            return False
        if self.ultimo_intento is not None and ahora - self.ultimo_intento < self.entre:
            return False
        self.ultimo_intento = ahora
        return True
