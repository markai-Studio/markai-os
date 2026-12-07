# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 30/11 (JC, tras la actualización 2911): tres fallos del registro real.

1. Llavero: «llavero cerrado: sin las llaves de gemini, groq» al entrar, y el aviso decía «vuelve a conectar la llave»:
   JC creyó que se habían borrado y las volvió a escribir. Ahora: se espera a que la cartera se abra sola al entrar;
   si sigue cerrada, se dice claro («Tu llavero está cerrado y no veo tus llaves de Groq y Gemini. Ábrelo con tu
   contraseña») y se ofrece abrirla (Secret Service, Unlock: la ventana del sistema pide la contraseña). Las llaves que
   faltaban se vuelven a leer en cuanto se abre (antes, «sin llave» hasta reiniciar).
2. Voz sin internet muda: PipeWire 1.6 no lee «-» sin --raw («Format not recognised»).
3. «La voz del equipo no habló (sin su puerta)» en casi cada pedido: al dormirse, el servicio borraba el archivo de su
   puerta (systemd seguía escuchando sin archivo) y «systemctl start» no lo devolvía.
Uso: python3 -m unittest prueba_asus3011   (desde v3/nucleo)
"""
import asyncio
import io
import json
import os
import pathlib
import re
import shutil
import stat
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
import frases
import nucleo as nucleo_mod
import puente
import voz_equipo
import voz_nube
from prueba_nucleo import Base
import prueba_voz_equipo as pve

V3 = pathlib.Path(__file__).resolve().parents[1]


def secuencia(*estados):
    """Un estado_llavero falso que va dando estos estados (y repite el último)."""
    lista = list(estados)

    async def estado():
        return lista.pop(0) if len(lista) > 1 else lista[0]
    return estado


# ───────────────────────── 1. el llavero ─────────────────────────
class ElLlavero(unittest.IsolatedAsyncioTestCase):
    async def test_espera_a_que_se_abra_al_entrar(self):
        """La cartera se abre sola unos segundos después de entrar: no se da por cerrada a la primera."""
        r = await puente.esperar_llavero(5, 0.01, secuencia("no_hay", "cerrado", "abierto"))
        self.assertEqual(r, "abierto")
        r = await puente.esperar_llavero(0.05, 0.01, secuencia("cerrado"))
        self.assertEqual(r, "cerrado", "si no se abre, se dice cerrado (sin quedarse esperando siempre)")

    async def test_abrir_pide_su_ventana_al_sistema(self):
        llamadas, abierto = [], []

        async def busctl(*argv, espera=5):
            llamadas.append(argv)
            if "ReadAlias" in argv:
                return 0, json.dumps({"type": "o", "data": ["/org/freedesktop/secrets/collection/kdewallet"]})
            if "Unlock" in argv:
                return 0, json.dumps({"type": "aoo", "data": [[], "/org/freedesktop/secrets/prompt/p1"]})
            if "Prompt" in argv:
                abierto.append(True)   # la persona escribe su contraseña en la ventana del sistema
            return 0, ""

        async def estado():
            return "abierto" if abierto else "cerrado"
        self.assertTrue(await puente.abrir_llavero(2, 0.01, busctl, estado))
        unlock = next(a for a in llamadas if "Unlock" in a)
        self.assertEqual(unlock[-1], "/org/freedesktop/secrets/collection/kdewallet", "la cartera de verdad")
        self.assertTrue(any("org.freedesktop.Secret.Prompt" in a and "/org/freedesktop/secrets/prompt/p1" in a
                            for a in llamadas), "enseña la ventana del sistema")

    async def test_abrir_sin_ventana_o_sin_contestar(self):
        async def falla(*argv, espera=5):
            return 1, ""
        self.assertFalse(await puente.abrir_llavero(0.05, 0.01, falla, secuencia("cerrado")))

        async def sin_contraseña(*argv, espera=5):
            if "Unlock" in argv:
                return 0, json.dumps({"type": "aoo", "data": [[], "/org/freedesktop/secrets/prompt/p2"]})
            return 0, ""
        self.assertFalse(await puente.abrir_llavero(0.05, 0.01, sin_contraseña, secuencia("cerrado")),
                         "cerró la ventana sin escribir: sigue cerrado")
        self.assertTrue(await puente.abrir_llavero(1, 0.01, falla, secuencia("abierto")), "ya abierto: nada que hacer")

    async def test_la_llave_se_vuelve_a_leer_al_abrirse(self):
        """Antes: llavero cerrado al arrancar → «sin llave» hasta reiniciar. Ahora se vuelve a mirar."""
        abierto = []

        async def leer(nombre):
            if not abierto:
                puente.LLAVERO_CERRADO.add(nombre)
                return None
            puente.LLAVERO_CERRADO.discard(nombre)
            return "gsk_prueba0123456789"
        p = puente.Puente([puente.Proveedor("groq", "https://x/v1", ["m"], llave="groq")], leer_llave=leer)
        p.MIRAR_LLAVERO = 0.0
        prov = p.proveedores[0]
        try:
            self.assertIsNone(await p.llave(prov))
            prov.estado = "sin_llave"
            abierto.append(True)
            self.assertEqual(await p.llave(prov), "gsk_prueba0123456789")
            self.assertEqual(prov.estado, "desconocido", "vuelve a contar")
            self.assertEqual(puente.LLAVERO_CERRADO, set())
        finally:
            puente.LLAVERO_CERRADO.clear()

    async def test_no_agobia_al_llavero(self):
        leidas = []

        async def leer(nombre):
            leidas.append(nombre)
            puente.LLAVERO_CERRADO.add(nombre)
            return None
        p = puente.Puente([puente.Proveedor("groq", "https://x/v1", ["m"], llave="groq")], leer_llave=leer)
        try:
            for _ in range(5):
                await p.llave(p.proveedores[0])
            self.assertEqual(len(leidas), 1, f"como mucho cada {p.MIRAR_LLAVERO:.0f} s")
        finally:
            puente.LLAVERO_CERRADO.clear()

    def test_nombres_como_se_dicen(self):
        self.assertEqual(nucleo_mod.nombres_de_llaves(["gemini", "groq"]), "Groq y Gemini")
        self.assertEqual(nucleo_mod.nombres_de_llaves(["groq"]), "Groq")
        self.assertEqual(nucleo_mod.nombres_de_llaves(["correo", "gemini", "groq"]), "Groq, Gemini y tu correo")


class ElAviso(Base):
    async def asyncTearDown(self):
        puente.LLAVERO_CERRADO.clear()
        self.nucleo.pendiente = None
        await super().asyncTearDown()

    async def test_si_se_abre_al_entrar_no_dice_nada(self):
        puente.LLAVERO_CERRADO.update({"groq", "gemini"})
        self.puente._llaves.update({"groq": None, "gemini": None})

        async def abierto(*a, **k):
            return "abierto"
        with mock.patch.object(puente, "esperar_llavero", abierto):
            self.cara.recibido.clear()
            self.nucleo._avisar_llavero_cerrado()
            await asyncio.sleep(0.2)
        self.assertFalse([m for m in self.cara.recibido if m.get("tipo") == "tarjeta"])
        self.assertEqual(puente.LLAVERO_CERRADO, set())
        self.assertNotIn("groq", self.puente._llaves, "se vuelven a leer")

    async def test_cerrado_lo_dice_claro_y_ofrece_abrirlo(self):
        puente.LLAVERO_CERRADO.update({"groq", "gemini"})
        self.puente._llaves.update({"groq": None, "gemini": None})
        abrir = mock.AsyncMock(return_value=True)

        async def cerrado(*a, **k):
            return "cerrado"
        with mock.patch.object(puente, "esperar_llavero", cerrado), mock.patch.object(puente, "abrir_llavero", abrir):
            self.cara.recibido.clear()
            self.nucleo._avisar_llavero_cerrado()
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertTrue(p["texto"].startswith("Tu llavero está cerrado y no veo tus llaves de Groq y Gemini. "
                                                  "¿Lo abro? Te pediré tu contraseña."), p["texto"])
            todo = p["texto"] + " ".join(p.get("detalle") or [])
            self.assertIn("no hace falta escribirlas otra vez", todo)
            for mal in ("configura", "vuelve a conectar", "cartera", "Secret", "PAM"):
                self.assertNotIn(mal, todo, "nada de volver a escribirlas ni palabras técnicas")
            self.assertFalse(frases.tiene_prohibido(todo))
            await self.cara.pedir("sí")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"]
                                        and m["clase"] == "hecho")
        self.assertEqual(m["texto"], frases.frase("llavero_abierto", quien="Groq y Gemini"))
        abrir.assert_awaited_once()
        self.assertTrue(any(x.get("tipo") == "usa" and x.get("app") == nucleo_mod.VENTANA_DEL_SISTEMA
                            for x in self.cara.recibido), "la ventana del sistema no queda tapada")
        self.assertEqual(puente.LLAVERO_CERRADO, set())
        self.assertNotIn("gemini", self.puente._llaves, "se vuelven a leer ya")

    async def test_si_no_se_abre_lo_dice_sin_asustar(self):
        puente.LLAVERO_CERRADO.add("groq")

        async def cerrado(*a, **k):
            return "cerrado"
        with mock.patch.object(puente, "esperar_llavero", cerrado), \
                mock.patch.object(puente, "abrir_llavero", mock.AsyncMock(return_value=False)):
            self.nucleo._avisar_llavero_cerrado()
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await self.nucleo.toque("si", p["id"], boton=True)
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"]
                                        and m["clase"] == "aviso")
        self.assertEqual(m["texto"], frases.frase("llavero_sigue_cerrado"))
        self.assertIn("siguen guardadas", m["texto"])


# ───────────────────────── 2. la voz con --raw ─────────────────────────
class ConRaw(unittest.IsolatedAsyncioTestCase):
    def test_todo_pw_play_que_lee_de_la_tuberia_lleva_raw(self):
        """PipeWire 1.6: «pw-play … -» sin --raw no suena. Ninguna llamada nueva puede olvidarlo."""
        vistos = 0
        for f in V3.rglob("*.py"):
            if f.name.startswith("prueba_"):
                continue
            texto = f.read_text(errors="replace")
            for m in re.finditer(r'"pw-(?:play|cat)"', texto):
                trozo = re.split(r"stdin=|\]", texto[m.start():m.start() + 400])[0]
                if re.search(r'"-"\s*[,\]]', trozo):
                    vistos += 1
                    self.assertIn('"--raw"', trozo, f"{f.name}: pw-play desde la tubería sin --raw")
        self.assertGreaterEqual(vistos, 2, "voz_equipo y voz_nube")

    async def test_elevenlabs_suena_con_pipewire_16(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="mr-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, t, True)
        pw = t / "bin/pw-play"
        pw.parent.mkdir()
        pw.write_text(pve.PW_PLAY)   # el falso exige --raw, como PipeWire 1.6
        pw.chmod(pw.stat().st_mode | stat.S_IEXEC)
        salida = t / "sonó.txt"
        entorno = {"PATH": f"{pw.parent}:{os.environ['PATH']}", "MARKAI_PRUEBA_PW": str(salida)}

        def abrir(*a, **k):
            return io.BytesIO(bytes(4800 * 3))
        with mock.patch.dict(os.environ, entorno), mock.patch.object(voz_nube, "elegida", lambda: "voz1"), \
                mock.patch.object(voz_nube.urllib.request, "urlopen", abrir):
            v = voz_nube.VozNube(leer_llave=mock.AsyncMock(return_value="sk_x"), de_reserva=lambda t: False)
            self.assertTrue(await v._una("Hola.", v.vuelta))
        self.assertEqual(salida.read_text(), f"flujo {4800 * 3}\n")


# ───────────────────────── 3. la puerta de la voz ─────────────────────────
class LaPuerta(unittest.TestCase):
    def test_sin_archivo_vuelve_a_abrir_la_puerta(self):
        """systemd la tenía «activa» sin archivo: «start» no hacía nada. Ahora: servicio parado y puerta reabierta."""
        t = pathlib.Path(tempfile.mkdtemp(prefix="mp-"))
        self.addCleanup(shutil.rmtree, t, True)
        (t / voz_equipo.PUERTA).write_text("[Socket]\n")
        ruta = t / "voz-local.sock"
        ordenes = []

        def correr(argv, **k):
            ordenes.append(argv[2:])
            if argv[2:4] == ["restart", voz_equipo.PUERTA]:
                ruta.write_text("")   # systemd vuelve a poner el archivo
            return mock.Mock(returncode=0)
        with mock.patch.object(voz_equipo.shutil, "which", lambda n: "/usr/bin/" + n), \
                mock.patch.object(voz_equipo.subprocess, "run", correr):
            self.assertTrue(voz_equipo.reparar_servicio(False, t, ruta))
        self.assertIn(["stop", voz_equipo.SERVICIO], ordenes)
        self.assertIn(["restart", voz_equipo.PUERTA], ordenes)
        self.assertLess(ordenes.index(["stop", voz_equipo.SERVICIO]), ordenes.index(["restart", voz_equipo.PUERTA]))

        ordenes.clear()
        with mock.patch.object(voz_equipo.shutil, "which", lambda n: "/usr/bin/" + n), \
                mock.patch.object(voz_equipo.subprocess, "run", correr):
            self.assertTrue(voz_equipo.reparar_servicio(False, t, ruta))
        self.assertNotIn(["stop", voz_equipo.SERVICIO], ordenes, "con su archivo, no se toca lo que va bien")

    def test_si_no_vuelve_no_dice_que_la_levanto(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="mp-"))
        self.addCleanup(shutil.rmtree, t, True)
        (t / voz_equipo.PUERTA).write_text("[Socket]\n")
        with mock.patch.object(voz_equipo.shutil, "which", lambda n: "/usr/bin/" + n), \
                mock.patch.object(voz_equipo.subprocess, "run", lambda *a, **k: mock.Mock(returncode=0)):
            self.assertFalse(voz_equipo.reparar_servicio(False, t, t / "no.sock"),
                             "antes: «levanté la voz del equipo» en cada pedido, sin voz")

    def test_los_servicios_no_borran_su_puerta_al_dormirse(self):
        for nombre in ("voz_local.py", "dictado_local.py"):
            texto = (V3 / "sistema" / nombre).read_text()
            self.assertIn('"cleanup_socket": False', texto, nombre)


if __name__ == "__main__":
    unittest.main()
