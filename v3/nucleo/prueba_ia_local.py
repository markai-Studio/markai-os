# SPDX-License-Identifier: GPL-3.0-or-later
"""La IA del equipo más lista (JC 17/11): qué nivel le va (también «muy alta»), cuánto se reparte con la tarjeta,
qué se ofrece y el camino entero de «ia mejorar» (bajar siguiendo donde se quedó, huella, prueba, volver atrás,
cancelar) con un servidor falso en 127.0.0.1. Nada de modelos de verdad ni de internet.
Uso: python3 -m unittest prueba_ia_local     (desde v3/nucleo)
"""
import asyncio
import hashlib
import http.server
import importlib.machinery
import importlib.util
import json
import pathlib
import tempfile
import threading
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: datos en una carpeta temporal)
import equipo
import frases
import frenos
from frenos import CON_VOZ
from prueba_nucleo import Base

AQUI = pathlib.Path(__file__).parent


def cargar_ia():
    """v3/sistema/ia (un programa sin .py) como módulo, para probar sus piezas."""
    cargador = importlib.machinery.SourceFileLoader("ia_programa", str(AQUI.parent / "sistema" / "ia"))
    spec = importlib.util.spec_from_loader("ia_programa", cargador)
    modulo = importlib.util.module_from_spec(spec)
    cargador.exec_module(modulo)
    return modulo


ia = cargar_ia()
MUY_ALTA, VIEJA, BASICA = "Qwen3.6-35B-A3B-UD-IQ4_XS", "Qwen3.5-35B-A3B-UD-IQ4_XS", "Qwen3.5-2B-Q4_K_M"


def nivel(*a):
    return (equipo.proponer(*a) or (0, None))[1]


class Niveles(unittest.TestCase):
    def test_muy_alta_para_equipos_potentes(self):
        self.assertEqual(nivel(31.2, 0, False, True), "muy alta")      # 32 GB y un procesador moderno
        self.assertEqual(nivel(31.2, 0, False, False), "básica")       # sin AVX2, aunque tenga memoria
        self.assertEqual(nivel(15.5, 12, False, True), "muy alta")     # 16 GB y una tarjeta de 12 GB
        self.assertEqual(nivel(7.6, 12, False, True), "alta")          # la tarjeta sí, pero poca memoria para el resto
        self.assertEqual(nivel(15.5, 12, False, False), "alta")        # sin AVX2, lo que no cabe en la tarjeta iría lento
        self.assertEqual(nivel(23.5, 0, False, True), "alta")
        self.assertEqual(nivel(36, 0, True, True), "muy alta")         # un Mac de 36 GB
        self.assertEqual(nivel(7.6, 0, False, False), "básica")        # el Asus, como siempre

    def test_tabla_cerrada_y_completa(self):
        for n in equipo.NIVELES:
            self.assertIn(n[1], equipo.VERSIONES)
            self.assertEqual(equipo.VERSIONES[n[1]][0], n[3], "la del nivel es la más nueva")
        for archivo in equipo.ARCHIVOS:
            repo, version, tamano, firma = equipo.DESCARGAS[archivo]
            self.assertRegex(version, r"^[0-9a-f]{40}$", "versión fija (commit)")
            self.assertRegex(firma, r"^[0-9a-f]{64}$")
            self.assertIn(archivo, equipo.FORMA)
        self.assertEqual(equipo.ARCHIVOS[:2], [MUY_ALTA, VIEJA])
        self.assertEqual(equipo.ARCHIVOS[-1], BASICA)

    def test_reparto_con_la_tarjeta(self):
        self.assertEqual(equipo.reparto(5.3, 32, False, 8), ["-ngl", "99"])            # cabe entera
        self.assertEqual(equipo.reparto(5.3, 32, False, 4), ["-ngl", "15"])            # la mitad de las capas
        self.assertEqual(equipo.reparto(5.3, 32, False, 1.4), [])                       # nada: todo al procesador
        r = equipo.reparto(16.5, 40, True, 12)   # la muy alta en 12 GB: los expertos de algunas capas, fuera
        self.assertEqual(r[:3], ["-ngl", "99", "--n-cpu-moe"])
        self.assertTrue(10 <= int(r[3]) <= 20, r)
        self.assertEqual(equipo.reparto(16.5, 40, True, 24), ["-ngl", "99"])

    def test_aceleracion_del_servicio(self):
        listado = "Available devices:\n  Vulkan0: NVIDIA GeForce RTX 3060 (12288 MiB, 11800 MiB free)\n"
        d = pathlib.Path(tempfile.mkdtemp())
        modelo = d / f"{MUY_ALTA}.gguf"
        with open(modelo, "wb") as f:
            f.truncate(17730509792)   # disperso: no ocupa
        with mock.patch.object(ia, "CONF", d / "ia.conf"), mock.patch.object(ia, "print", lambda *a, **k: None,
                                                                               create=True):
            args = ia.aceleracion(str(modelo), listado)
            self.assertEqual(args[:4], ["--device", "Vulkan0", "-ngl", "99"])
            self.assertIn("--n-cpu-moe", args)
            self.assertEqual(ia.aceleracion(str(d / "otra.gguf"), listado), ["--device", "Vulkan0", "-ngl", "99"])
            self.assertEqual(ia.aceleracion(str(modelo), "Available devices:\n"), ["--device", "none"])
            (d / "ia.conf").write_text("MODELO=x\nGPU=no\n")
            self.assertEqual(ia.aceleracion(str(modelo), listado), ["--device", "none"])
            ia.escribir_conf("/otra.gguf")
            self.assertEqual(ia.leer_conf(), {"MODELO": "/otra.gguf", "GPU": "no"}, "GPU=no se queda")


def info(nivel="muy alta", instaladas=(BASICA,), libres=100.0):
    archivo = equipo.VERSIONES[nivel][0] if nivel else None
    return {"propuesta": {"nivel": nivel, "archivo": archivo} if nivel else None, "instaladas": list(instaladas),
            "disco_ia_gb": libres}


class Plan(unittest.TestCase):
    def test_lo_que_le_va(self):
        p = equipo.plan_mejora(None, info())
        self.assertEqual((p["ok"], p["tipo"], p["nivel"], p["archivo"]), (True, "mejorar", "muy alta", MUY_ALTA))
        self.assertEqual(p["gb"], 17.7)
        self.assertGreaterEqual(p["minutos"], 45)
        self.assertEqual(p["minutos"] % 5, 0)

    def test_un_nivel_menor_si_lo_pide(self):
        p = equipo.plan_mejora("alta", info())
        self.assertEqual((p["ok"], p["nivel"], p["archivo"]), (True, "alta", "Qwen3.5-9B-Q4_K_M"))

    def test_no_da(self):
        p = equipo.plan_mejora("muy alta", info("media"))
        self.assertEqual((p["ok"], p["motivo"], p["propuesta"]), (False, "no_da", "media"))
        self.assertEqual(equipo.plan_mejora(None, info(None))["motivo"], "justo")

    def test_ya_la_tiene(self):
        self.assertEqual(equipo.plan_mejora(None, info(instaladas=(MUY_ALTA, BASICA)))["motivo"], "ya")
        self.assertEqual(equipo.plan_mejora(None, info("básica"))["motivo"], "ya")
        p = equipo.plan_mejora("media", info(instaladas=(MUY_ALTA, BASICA)))
        self.assertEqual((p["motivo"], p["nivel"]), ("ya", "muy alta"), "ya tiene una más lista")

    def test_version_nueva(self):
        p = equipo.plan_mejora(None, info(instaladas=(VIEJA, BASICA)))
        self.assertEqual((p["ok"], p["tipo"], p["archivo"]), (True, "actualizar", MUY_ALTA))
        with mock.patch.object(equipo, "CARPETA_IA", tempfile.mkdtemp()):
            self.assertEqual(equipo.oferta(info(instaladas=(VIEJA, BASICA)))["tipo"], "actualizar")
            self.assertIsNone(equipo.oferta(info(instaladas=(MUY_ALTA, BASICA))))
        self.assertIsNone(equipo.oferta(info(instaladas=(VIEJA, BASICA))), "fuera de Markai OS, nada")

    def test_sin_sitio(self):
        p = equipo.plan_mejora(None, info(libres=20))
        self.assertEqual((p["ok"], p["motivo"], p["hace_falta"], p["libres"]), (False, "sin_sitio", 23, 20))


# ───────────────────────── ia mejorar, con un Hugging Face falso ─────────────────────────
class HF(http.server.ThreadingHTTPServer):
    """Sirve `datos` en cualquier ruta, con Range (206) como el de verdad; `cortar_en`: corta la primera vez ahí."""

    def __init__(self, datos, cortar_en=None):
        self.datos, self.cortar_en, self.rangos = datos, cortar_en, []
        dueño = self

        class Manejador(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                desde = int((self.headers.get("Range") or "bytes=0-")[6:].split("-")[0] or 0)
                dueño.rangos.append(desde)
                if desde >= len(dueño.datos):
                    self.send_response(416)
                    self.end_headers()
                    return
                trozo = dueño.datos[desde:]
                self.send_response(206 if desde else 200)
                self.send_header("Content-Length", str(len(trozo)))
                self.end_headers()
                if dueño.cortar_en and not desde:
                    self.wfile.write(trozo[:dueño.cortar_en])
                    dueño.cortar_en = None
                    self.wfile.flush()
                    self.connection.close()
                    return
                self.wfile.write(trozo)

        super().__init__(("127.0.0.1", 0), Manejador)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class Mejorar(unittest.TestCase):
    DATOS = bytes(range(256)) * 4096   # 1 MB

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="markai-ia-"))
        self.carpeta = self.dir / "ia"
        self.carpeta.mkdir()
        (self.carpeta / f"{BASICA}.gguf").write_bytes(b"la de la ISO")
        self.conf = self.dir / "ia.conf"
        self.conf.write_text(f"MODELO={self.carpeta}/{BASICA}.gguf\n")
        self.reinicios = []
        firma = hashlib.sha256(self.DATOS).hexdigest()
        self.parches = [
            mock.patch.object(equipo, "CARPETA_IA", str(self.carpeta)),
            mock.patch.object(equipo, "ESTADO_MEJORA", self.dir / "estado.json"),
            mock.patch.dict(equipo.DESCARGAS, {MUY_ALTA: ("unsloth/x", "a" * 40, len(self.DATOS), firma)}),
            mock.patch.object(equipo, "revisar", lambda: {"propuesta": {"nivel": "muy alta", "archivo": MUY_ALTA}}),
            mock.patch.object(ia, "CONF", self.conf),
            mock.patch.object(ia, "LO_LEIDO", self.dir / "leido"),
            mock.patch.object(ia, "CONFIG", self.dir / "config.json"),
            mock.patch.object(ia.time, "sleep", lambda s: None),
            mock.patch.object(ia, "print", lambda *a, **k: None, create=True),   # sin ruido en las pruebas
        ]
        for p in self.parches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.parches])
        self.hf = HF(self.DATOS)
        self.addCleanup(self.hf.shutdown)

    def correr(self, prueba=lambda archivo: True):
        fase = ia.mejorar(MUY_ALTA, reiniciar=lambda: self.reinicios.append(ia.leer_conf()["MODELO"]),
                          prueba=prueba, url_base=self.hf.url)
        return fase, json.loads((self.dir / "estado.json").read_text())

    def modelo(self):
        return pathlib.Path(ia.leer_conf()["MODELO"]).name

    def test_baja_prueba_y_se_queda(self):
        (self.carpeta / f"{VIEJA}.gguf").write_bytes(b"la vieja de su nivel")
        fase, estado = self.correr()
        self.assertEqual(fase, "lista")
        self.assertEqual((estado["fase"], estado["nivel"], estado["hecho"]), ("lista", "muy alta", len(self.DATOS)))
        self.assertEqual((self.carpeta / f"{MUY_ALTA}.gguf").read_bytes(), self.DATOS)
        self.assertEqual(self.modelo(), f"{MUY_ALTA}.gguf")
        self.assertEqual(self.reinicios, [str(self.carpeta / f"{MUY_ALTA}.gguf")])
        self.assertFalse((self.carpeta / f"{VIEJA}.gguf").exists(), "la versión vieja de su nivel, fuera")
        self.assertTrue((self.carpeta / f"{BASICA}.gguf").exists(), "la de la ISO se queda siempre")
        self.assertFalse(list(self.carpeta.glob("*.parcial")))

    def test_si_no_pasa_la_prueba_vuelve_la_de_antes(self):
        fase, estado = self.correr(prueba=lambda archivo: False)
        self.assertEqual((fase, estado["fase"]), ("fallo", "fallo"))
        self.assertFalse((self.carpeta / f"{MUY_ALTA}.gguf").exists())
        self.assertEqual(self.modelo(), f"{BASICA}.gguf")
        self.assertEqual(self.reinicios[-1], str(self.carpeta / f"{BASICA}.gguf"), "y se reinicia con la de antes")

    def test_huella_que_no_casa(self):
        self.hf.datos = b"x" * len(self.DATOS)
        fase, estado = self.correr()
        self.assertEqual((fase, estado["fase"]), ("mala", "mala"))
        self.assertEqual(list(self.carpeta.iterdir()), [self.carpeta / f"{BASICA}.gguf"])
        self.assertEqual(self.reinicios, [], "la de ahora ni se toca")

    def test_sigue_donde_se_quedo(self):
        self.hf.cortar_en = 300_000
        fase, _ = self.correr()
        self.assertEqual(fase, "lista")
        self.assertEqual(self.hf.rangos[0], 0)
        self.assertGreater(self.hf.rangos[1], 0, "el segundo pedido sigue donde se cortó")
        (self.carpeta / f"{MUY_ALTA}.gguf").unlink()
        (self.carpeta / f"{MUY_ALTA}.parcial").write_bytes(self.DATOS[:500_000])   # de una vez anterior
        self.hf.rangos.clear()
        self.assertEqual(self.correr()[0], "lista")
        self.assertEqual(self.hf.rangos, [500_000])

    def test_cancelar(self):
        def cancelar(archivo):
            raise ia.Cancelada()
        fase, estado = self.correr(prueba=cancelar)
        self.assertEqual((fase, estado["fase"]), ("cancelada", "cancelada"))
        self.assertFalse((self.carpeta / f"{MUY_ALTA}.gguf").exists())
        self.assertEqual(self.modelo(), f"{BASICA}.gguf")

    def test_sin_sitio(self):
        with mock.patch.object(ia.shutil, "disk_usage", lambda r: mock.Mock(free=2 * 10**9)):
            fase, estado = self.correr()
        self.assertEqual((fase, estado["fase"]), ("sin_sitio", "sin_sitio"))
        self.assertEqual(self.hf.rangos, [], "ni empieza")

    def test_sin_red(self):
        self.hf.shutdown()
        self.hf.server_close()
        fase, estado = ia.mejorar(MUY_ALTA, reiniciar=lambda: None, prueba=lambda a: True,
                                  url_base="http://127.0.0.1:9"), None
        self.assertEqual(fase, "sin_red")

    def test_lista_cerrada(self):
        with self.assertRaises(SystemExit):
            ia.mejorar("../../etc/passwd")
        with self.assertRaises(SystemExit):
            ia.bajar("enorme")


# ───────────────────────── en el núcleo: una pregunta, de fondo, y la tarjeta que se mueve ─────────────────────────
class EnElNucleo(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.estado = pathlib.Path(tempfile.mkdtemp()) / "estado.json"
        for p in (mock.patch.object(equipo, "ESTADO_MEJORA", self.estado),
                  mock.patch.object(equipo, "revisar", lambda: info(instaladas=(BASICA,), libres=200)),
                  mock.patch("puente.hay_internet", lambda: True)):
            p.start()
            self.addCleanup(p.stop)

    def escribir(self, **datos):
        self.estado.write_text(json.dumps({"nivel": "muy alta", "archivo": MUY_ALTA, "total": 1000,
                                           "cuando": time.time(), **datos}))

    async def test_mejora_tu_ia_pregunta_una_vez_y_baja_de_fondo(self):
        await self.cara.pedir("mejora tu IA")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("muy alta", p["texto"])
        self.assertIn("17,7 GB", p["texto"])
        self.assertIn("minutos", p["texto"])
        self.assertEqual(self.brazo.hechas("equipo.mejorar_ia"), [], "nada sin el «sí»")
        self.assertEqual(self.nucleo.pendiente.nivel, CON_VOZ, "un «sí» hablado basta")
        await self.cara.pedir("sí")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and
                                m["texto"] == frases.frase("mejorar_ia_empiezo", nivel="muy alta"))
        hecha = self.brazo.hechas("equipo.mejorar_ia")[0]
        self.assertEqual(hecha[1], {"archivo": MUY_ALTA})
        self.assertIsNotNone(hecha[2], "con la ficha del «sí»")
        self.escribir(fase="bajando", hecho=420, falta_s=600)
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "progreso"
                                    and "42 %" in m["texto"], 6)
        self.assertEqual(m["progreso"], 0.42)
        self.assertIn("10 min", m["texto"])
        await self.cara.pedir("¿cómo va la descarga de la IA?")
        self.escribir(fase="lista", hecho=1000)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                and m["texto"] == frases.frase("mejorar_ia_lista", nivel="muy alta"), 6)
        self.sin_crudos()

    async def test_no_es_no(self):
        await self.cara.pedir("baja la IA muy alta")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.pedir("no")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("no_lo_hago"))
        self.assertEqual(self.brazo.hechas("equipo.mejorar_ia"), [])

    async def test_no_da_y_ya_la_tiene_sin_preguntar(self):
        with mock.patch.object(equipo, "revisar", lambda: info("media")):
            await self.cara.pedir("baja la IA muy alta")
            m = await self.final()
        self.assertEqual(m["texto"], frases.frase("mejorar_ia_no_da", nivel="muy alta", propuesta="media"))
        with mock.patch.object(equipo, "revisar", lambda: info(instaladas=(MUY_ALTA, BASICA))):
            await self.cara.pedir("mejora tu IA")
            m = await self.final()
        # JC 02/12: sin nivel pedido, además dice con qué IA piensa de verdad ahora (el puente)
        self.assertTrue(m["texto"].startswith(frases.frase("mejorar_ia_ya", nivel="muy alta") + " Ahora uso"), m["texto"])
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertEqual(self.ia.pedidos, [], "sin IA")

    async def test_cancelar(self):
        await self.cara.pedir("cancela la descarga de la IA")
        m = await self.final()
        self.assertEqual(m["texto"], frases.frase("mejorar_ia_nada"))
        self.escribir(fase="bajando", hecho=100)
        await self.cara.pedir("cancela la descarga de la IA")
        m = await self.final()
        self.assertEqual(m["texto"], frases.frase("mejorar_ia_cancelada"))
        self.assertEqual(self.brazo.hechas("equipo.mejorar_ia")[-1][1], {"que": "cancelar"})
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "cancelar no pregunta")

    async def test_se_ofrece_una_vez_tras_contestar_la_del_equipo(self):
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)
        self.addCleanup((frenos.DATOS / "avisos.json").unlink, missing_ok=True)
        with mock.patch.object(equipo, "CARPETA_IA", tempfile.mkdtemp()):   # «esto es Markai OS»
            await self._ofrece_una_vez()

    async def _ofrece_una_vez(self):
        await self.cara.pedir("cuéntame un chiste")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertTrue(p["texto"].startswith("Tu equipo da para una IA más lista: la muy alta."), p["texto"])
        self.assertEqual(self.brazo.hechas("equipo.mejorar_ia"), [], "ofrecer no es bajar")
        await self.cara.pedir("no")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("no_lo_hago"))
        self.cara.recibido.clear()
        await self.cara.pedir("otro chiste")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        await asyncio.sleep(0.1)
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "solo una vez")


if __name__ == "__main__":
    unittest.main()
