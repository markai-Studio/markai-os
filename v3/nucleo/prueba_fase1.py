# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 1 (JC 16/11, aprobada): imprimir que se pone sola, escanear a PDF, memorias USB, pantalla y proyector,
audio bluetooth y la IA mejor sin un «sí» que no lleva a nada. Todo con dobles: sin impresora, escáner, memoria,
proyector ni bluetooth de verdad (eso queda para el PC: ver la lista al final del informe de la fase).

Uso: python3 -m unittest prueba_fase1     (desde v3/nucleo)
"""
import asyncio
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: datos en una carpeta temporal)
from dobles import BrazoFalso
import brazo
import frases
import frenos
import herramientas
import impresion
import nucleo as nucleo_mod
import rapido
from frenos import BLOQUEADO, CON_VOZ, LIBRE
from prueba_nucleo import Base


# ───────────────────────── un CUPS falso ─────────────────────────
class Cups:
    """lpstat, lpinfo, lpadmin, lpoptions y lp falsos. `aparatos`: lo que se ve en la red o por USB."""

    def __init__(self, aparatos=(), defecto=None, colas=None, temporales=()):
        self.aparatos = list(aparatos)               # [(uri, modelo)]
        self.defecto = defecto
        self.colas = dict(colas or {})               # cola puesta → uri
        self.temporales = list(temporales)           # colas temporales de la red (lpstat -e, sin lpstat -v)
        self.ordenes, self.impreso = [], []

    def correr(self, argv, espera=30):
        self.ordenes.append(list(argv))
        programa = argv[0]
        if programa == "lpstat" and argv[1] == "-d":
            return 0, f"system default destination: {self.defecto}\n" if self.defecto else \
                "no system default destination\n"
        if programa == "lpstat" and argv[1] == "-e":
            return 0, "".join(f"{c}\n" for c in [*self.colas, *self.temporales])
        if programa == "lpstat" and argv[1] == "-v":
            return 0, "".join(f"device for {c}: {u}\n" for c, u in self.colas.items())
        if programa == "lpinfo" and "-v" in argv:
            return 0, "".join(f"Device: uri = {u}\n        class = network\n        info = {m}\n"
                              f"        make-and-model = {m}\n" for u, m in self.aparatos)
        if programa == "lpadmin" and argv[1] == "-p":
            self.colas[argv[2]] = argv[argv.index("-v") + 1]
            return 0, ""
        if programa in ("lpadmin", "lpoptions") and argv[1] == "-d":
            self.defecto = argv[2]
            return 0, ""
        if programa == "lp":
            self.impreso.append((argv[2], pathlib.Path(argv[-1]).name))
            return 0, "request id is x-1\n"
        return 1, ""

    def parches(self):
        return [mock.patch.object(impresion, "_correr", self.correr),
                mock.patch.object(impresion, "hay_sistema", lambda: True)]

    def __enter__(self):
        self._p = self.parches()
        for p in self._p:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self._p:
            p.stop()

    def puestas(self):
        return [o for o in self.ordenes if o[:2] == ["lpadmin", "-p"]]


EPSON = ("dnssd://EPSON%20L3250%20Series._ipp._tcp.local/?uuid=1", "EPSON L3250 Series")
HP = ("dnssd://HP%20LaserJet%20M110._ipp._tcp.local/?uuid=2", "HP LaserJet M110")
VECINO = ("ipp://192.168.1.77/ipp/print", "Brother HL-L2350DW")


class ImprimirSeHaceSola(unittest.TestCase):
    """«Imprime esto» sin impresora puesta: la busca, la pone y la imprime; nunca pone varias sin preguntar."""

    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-imp-")).resolve()
        (self.casa / "Documentos").mkdir()
        (self.casa / "Documentos" / "lista.txt").write_text("pan\n")

    def test_una_sola_se_pone_y_se_imprime(self):
        with Cups([EPSON]) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/lista.txt")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.texto, "Puse tu impresora EPSON L3250 Series y le mandé «lista.txt». Si no sale en un momento, "
                                  "mira que esté encendida.")
        self.assertEqual(len(cups.puestas()), 1)
        self.assertIn("everywhere", cups.puestas()[0])            # sin controlador (IPP Everywhere)
        self.assertEqual(cups.defecto, "EPSON-L3250-Series")       # queda como la de siempre
        self.assertEqual(cups.impreso, [("EPSON-L3250-Series", "lista.txt")])

    def test_la_temporal_de_la_red_se_usa_sin_ponerla_otra_vez(self):
        with Cups([EPSON], temporales=["EPSON_L3250_Series"]) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/lista.txt")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(cups.puestas(), [], "la misma impresora no se pone dos veces")
        self.assertEqual(cups.impreso, [("EPSON_L3250_Series", "lista.txt")])

    def test_varias_pregunta_cual_y_no_pone_ninguna(self):
        with Cups([EPSON, HP, VECINO]) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/lista.txt")
        self.assertEqual(r.motivo, "elegir")
        self.assertEqual([o["texto"] for o in r.datos["opciones"]],
                         ["EPSON L3250 Series", "HP LaserJet M110", "Brother HL L2350DW"])
        self.assertEqual(cups.puestas(), [])
        self.assertEqual(cups.impreso, [])
        # cada fila vuelve a imprimir con la elegida
        fila = r.datos["opciones"][1]
        self.assertEqual((fila["herramienta"], fila["accion"]), ("archivos", "imprimir"))
        with Cups([EPSON, HP, VECINO]) as cups:
            r = herramientas.imprimir(self.casa, **fila["args"])
        self.assertTrue(r.ok, r.texto)
        self.assertEqual([p[2] for p in cups.puestas()], ["HP-LaserJet-M110"])
        self.assertEqual(cups.impreso, [("HP-LaserJet-M110", "lista.txt")])

    def test_la_elegida_por_su_nombre(self):
        with Cups([EPSON, HP]) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/lista.txt", impresora="la epson")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(cups.impreso, [("EPSON-L3250-Series", "lista.txt")])

    def test_ninguna_dice_que_mirar(self):
        with Cups([]) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/lista.txt")
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "sin_impresora")
        self.assertIn("encendida", r.texto)
        self.assertIn("wifi", r.texto)
        self.assertIn("USB", r.texto)
        self.assertEqual(cups.impreso, [])

    def test_con_la_de_siempre_no_busca(self):
        with Cups([EPSON], defecto="Oficina", colas={"Oficina": "usb://x"}) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/lista.txt")
        self.assertEqual(r.texto, "Mandé «lista.txt» a la impresora Oficina. Si no sale en un momento, mira que esté "
                                  "encendida.")
        self.assertEqual(cups.impreso, [("Oficina", "lista.txt")])
        self.assertFalse(any(o[0] == "lpinfo" for o in cups.ordenes))

    def test_la_impresora_viaja_en_los_argumentos(self):
        args = herramientas.argumentos("archivos", {"accion": "imprimir", "archivo": "Documentos/lista.txt",
                                                    "impresora": "HP"}, self.casa)
        self.assertEqual(args, {"archivo": "Documentos/lista.txt", "impresora": "HP"})

    def test_tras_leer_de_fuera_sigue_preguntando(self):
        nivel, _ = frenos.decidir("imprimir", {"archivo": "Documentos/lista.txt", "impresora": "HP"}, "lee mi correo",
                                  self.casa, True, False, True)
        self.assertEqual(nivel, CON_VOZ)


class PonLaImpresora(unittest.TestCase):
    """brazo ~771 (antes de la Fase 1): ponía hasta 3 impresoras de la red sin preguntar (en una oficina, la del
    vecino)."""

    def poner(self, cups, **args):
        with cups:
            return asyncio.run(brazo.BrazoSesion()._equipo_impresora(**args))

    def test_varias_no_pone_ninguna_y_pregunta(self):
        cups = Cups([EPSON, HP, VECINO])
        r = self.poner(cups, que="agregar")
        self.assertEqual(cups.puestas(), [])
        self.assertEqual(len(r["datos"]["opciones"]), 3)
        self.assertEqual(r["datos"]["opciones"][0]["args"], {"que": "agregar", "nombre": "EPSON L3250 Series"})
        self.assertIn("¿Cuál pongo?", r["texto"])

    def test_con_su_nombre_pone_solo_esa(self):
        cups = Cups([EPSON, HP, VECINO])
        r = self.poner(cups, que="agregar", nombre="EPSON L3250 Series")
        self.assertTrue(r["ok"])
        self.assertEqual([p[2] for p in cups.puestas()], ["EPSON-L3250-Series"])
        self.assertEqual(cups.defecto, "EPSON-L3250-Series")

    def test_una_sola_se_pone(self):
        cups = Cups([HP])
        r = self.poner(cups, que="agregar")
        self.assertTrue(r["ok"])
        self.assertIn("HP LaserJet M110", r["texto"])
        self.assertEqual(len(cups.puestas()), 1)

    def test_ninguna(self):
        r = self.poner(Cups([]), que="agregar")
        self.assertIn("No encuentro ninguna impresora", r["texto"])

    def test_rapido_entiende_el_nombre(self):
        self.assertEqual(rapido.buscar("pon la impresora epson"),
                         ("hacer", "equipo", "impresora", {"que": "agregar", "nombre": "epson"}))
        self.assertEqual(rapido.buscar("agrega la impresora"), ("hacer", "equipo", "impresora", {"que": "agregar"}))


class Elegir(unittest.TestCase):
    def test_cual_de(self):
        filas = ["EPSON L3250 Series", "HP LaserJet M110", "Brother HL L2350DW"]
        self.assertEqual(nucleo_mod.cual_de("la epson", filas), 0)
        self.assertEqual(nucleo_mod.cual_de("la segunda", filas), 1)
        self.assertEqual(nucleo_mod.cual_de("la ultima", filas), 2)
        self.assertEqual(nucleo_mod.cual_de("pon la brother", filas), 2)
        self.assertIsNone(nucleo_mod.cual_de("la impresora", filas))
        self.assertIsNone(nucleo_mod.cual_de("que hora es en la ciudad de mexico y en la de bogota", filas))
        self.assertIsNone(nucleo_mod.cual_de("la quinta", filas))


# ───────────────────────── un brazo falso con lo de la Fase 1 ─────────────────────────
class BrazoFase1(BrazoFalso):
    def __init__(self):
        super().__init__()
        self.volver_ok = True

    async def hacer(self, verbo, args, ficha=None):
        if verbo == "equipo.impresora" and not args.get("nombre"):
            self.llamadas.append((verbo, args, ficha))
            return {"ok": True, "texto": "Veo varias impresoras: EPSON L3250, HP LaserJet. ¿Cuál pongo?",
                    "datos": {"opciones": [{"texto": n, "herramienta": "equipo", "accion": "impresora",
                                            "args": {"que": "agregar", "nombre": n}}
                                           for n in ("EPSON L3250", "HP LaserJet")]}}
        if verbo == "equipo.impresora":
            self.llamadas.append((verbo, args, ficha))
            return {"ok": True, "texto": f"Lista: {args['nombre']}."}
        if verbo == "equipo.pantalla":
            self.llamadas.append((verbo, args, ficha))
            if args.get("que") == "volver":
                return {"ok": self.volver_ok, "texto": "Volví."}
            return {"ok": True, "texto": "Listo: la otra pantalla muestra lo mismo que la tuya.",
                    "datos": {"probar_pantalla": True},
                    "deshacer": {"herramienta": "equipo", "accion": "pantalla", "args": {"que": "volver"}}}
        return await super().hacer(verbo, args, ficha)


class EnElNucleo(Base):
    """Por el socket, como la cara: la lista para elegir (tocar o nombrar), «¿se ve bien?» y «ábrelo»."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.brazo = self.nucleo.brazo = BrazoFase1()
        # los frenos miran la impresora antes de ponerla (revisión pre-ISO 17/11): la del equipo, nunca la de verdad
        self.cups = Cups([EPSON, HP]).__enter__()
        self.addCleanup(self.cups.__exit__)

    async def test_varias_impresoras_se_nombra_una(self):
        await self.cara.pedir("pon la impresora")
        lista = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.assertEqual(lista["detalle"], ["EPSON L3250", "HP LaserJet"])
        await self.cara.pedir("la HP")
        # de la red: se pregunta enseñando cuál y de dónde (revisión pre-ISO 17/11)
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("HP LaserJet", " ".join(p.get("detalle") or []))
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(m["texto"], "Lista: HP LaserJet.")
        self.assertEqual(self.brazo.hechas("equipo.impresora")[-1][1], {"que": "agregar", "nombre": "HP LaserJet"})
        self.assertEqual(self.ia.pedidos, [], "sin IA")
        self.sin_crudos()

    async def test_varias_impresoras_se_toca_una(self):
        await self.cara.pedir("pon la impresora")
        lista = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.cara.recibido.clear()
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": lista["id"], "fila": 0})
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(m["texto"], "Lista: EPSON L3250.")
        # la lista es de un solo uso
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": lista["id"], "fila": 1})
        await asyncio.sleep(0.2)
        self.assertEqual(len(self.brazo.hechas("equipo.impresora")), 2)

    async def test_pantalla_sin_respuesta_vuelve_sola(self):
        with mock.patch.object(nucleo_mod, "ESPERA_PANTALLA", 0.3):
            await self.cara.pedir("duplica la pantalla")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertIn("¿Se ve bien?", p["texto"])
            self.assertEqual(p["botones"], ["si", "no"])
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                    and m["texto"] == frases.frase("pantalla_volvi_sola"), 3)
        self.assertEqual([a for _, a, _ in self.brazo.hechas("equipo.pantalla")], [{"que": "duplicar"}, {"que": "volver"}])

    async def test_pantalla_con_si_se_queda(self):
        with mock.patch.object(nucleo_mod, "ESPERA_PANTALLA", 0.4):
            await self.cara.pedir("pon el proyector")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"] and m["clase"] == "hecho")
            await asyncio.sleep(0.6)
        self.assertIn("Se queda así", m["texto"])
        self.assertEqual(m["botones"], ["deshacer"])
        self.assertEqual(len(self.brazo.hechas("equipo.pantalla")), 1, "con el «sí» no vuelve atrás")

    async def test_pantalla_un_no_hablado_vuelve_ya(self):
        await self.cara.pedir("extiende la pantalla")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.pedir("no", origen="voz")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"] and m["clase"] == "hecho")
        self.assertEqual(m["texto"], frases.frase("pantalla_volvi"))
        self.assertEqual(self.brazo.hechas("equipo.pantalla")[-1][1], {"que": "volver"})

    async def test_pantalla_deshaz_vuelve(self):
        await self.cara.pedir("duplica la pantalla")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.pedir("deshaz")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                and m["texto"] in (frases.frase("deshecho"), frases.frase("deshecho_casi")))
        self.assertEqual(self.brazo.hechas("equipo.pantalla")[-1][1], {"que": "volver"})
        self.assertIsNone(self.nucleo.pantalla_prueba)


# ───────────────────────── escanear ─────────────────────────
PNG = b"\x89PNG\r\n\x1a\nfalso"
LISTA_ESCANERES = ("device `airscan:e0:EPSON L3250 Series' is a eSCL EPSON L3250 Series ip=192.168.1.20\n"
                   "device `escl:https://192.168.1.20:443' is a EPSON L3250 Series SSL flatbed scanner\n"
                   "device `v4l:/dev/video0' is a Noname Integrated Camera virtual device\n")


class Escanear(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-esc-")).resolve()
        (self.casa / "Documentos").mkdir()
        herramientas.PASOS.clear()

    def escanear(self, lista=LISTA_ESCANERES, sale=PNG, nombre="", a_pdf=True):
        escaneos = []

        def correr(argv, espera=30):
            return (0, lista) if argv[:2] == ["scanimage", "-L"] else (1, "")

        def run(orden, **_):
            escaneos.append(orden)
            return subprocess.CompletedProcess(orden, 0 if sale else 1, sale or b"", b"")

        def falso_pdf(png, pdf):
            if a_pdf:
                pdf.write_bytes(b"%PDF-falso")
            return a_pdf
        with mock.patch.object(impresion, "_correr", correr), mock.patch("subprocess.run", run), \
                mock.patch.object(herramientas, "_a_pdf", falso_pdf):
            return herramientas.escanear(self.casa, nombre), escaneos

    def test_una_hoja_a_pdf(self):
        r, escaneos = self.escanear()
        self.assertTrue(r.ok, r.texto)
        archivo = r.datos["archivo"]
        self.assertRegex(archivo, r"^Documentos/Escaneos/escaneo-\d{4}-\d{2}-\d{2}-\d{4}\.pdf$")
        self.assertEqual((self.casa / archivo).read_bytes(), b"%PDF-falso")
        self.assertEqual(list((self.casa / "Documentos" / "Escaneos").glob("*.png")), [], "la imagen no se queda")
        self.assertEqual(escaneos[0][:3], ["scanimage", "-d", "airscan:e0:EPSON L3250 Series"])
        self.assertIn("ábrelo", r.texto)
        self.assertEqual(herramientas.PASOS[-1]["tipo"], "nuevo")   # «deshaz» lo manda a la papelera

    def test_dos_seguidos_no_se_pisan(self):
        r1, _ = self.escanear()
        r2, _ = self.escanear()
        self.assertNotEqual(r1.datos["archivo"], r2.datos["archivo"])

    def test_sin_pdf_queda_la_imagen(self):
        r, _ = self.escanear(a_pdf=False)
        self.assertTrue(r.ok)
        self.assertTrue(r.datos["archivo"].endswith(".png"))

    def test_ninguno_y_la_camara_no_cuenta(self):
        r, _ = self.escanear(lista="device `v4l:/dev/video0' is a Noname Integrated Camera virtual device\n")
        self.assertFalse(r.ok)
        self.assertIn("No encuentro ningún escáner", r.texto)

    def test_varios_pregunta(self):
        lista = LISTA_ESCANERES + "device `airscan:e1:HP Smart Tank 580' is a eSCL HP Smart Tank 580 ip=192.168.1.30\n"
        r, escaneos = self.escanear(lista=lista)
        self.assertEqual(r.motivo, "elegir")
        self.assertEqual([o["texto"] for o in r.datos["opciones"]], ["EPSON L3250 Series", "HP Smart Tank 580"])
        self.assertEqual(escaneos, [])
        r, escaneos = self.escanear(lista=lista, nombre="HP Smart Tank 580")
        self.assertTrue(r.ok)
        self.assertEqual(escaneos[0][2], "airscan:e1:HP Smart Tank 580")

    def test_no_responde(self):
        r, _ = self.escanear(sale=None)
        self.assertFalse(r.ok)
        self.assertIn("tapa", r.texto)

    def test_libre_y_rapido(self):
        n, sale, cambia, por_brazo, _ = herramientas.TABLA[("equipo", "escanear")]
        self.assertFalse(por_brazo)
        self.assertEqual(frenos.decidir(n, {}, "escanea esto", self.casa, True, sale, cambia)[0], LIBRE)
        for frase in ("escanea esto", "escanea un documento", "escanéalo en pdf", "escanea esta hoja"):
            self.assertEqual(rapido.buscar(frase), ("hacer", "equipo", "escanear", {}), frase)


class EscanearEnElNucleo(Base):
    async def test_escanear_y_abrelo(self):
        def escanear(trabajo, nombre=""):
            (trabajo / "Documentos" / "Escaneos").mkdir(parents=True, exist_ok=True)
            (trabajo / "Documentos" / "Escaneos" / "escaneo-1.pdf").write_bytes(b"%PDF")
            herramientas.PASOS.append({"tipo": "nuevo", "ruta": str(trabajo / "Documentos/Escaneos/escaneo-1.pdf")})
            return herramientas.Resultado("Listo: escaneé la hoja.", datos={"archivo": "Documentos/Escaneos/escaneo-1.pdf"})
        with mock.patch.object(herramientas, "escanear", escanear):
            await self.cara.pedir("escanea esto")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
            creado = await self.cara.esperar(lambda m: m["tipo"] == "creado")
        self.assertEqual(creado["nombre"], "escaneo-1.pdf")   # sale en «Lo que creó»
        self.assertEqual(m["botones"], ["deshacer"])
        await self.cara.pedir("ábrelo")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(self.brazo.hechas("archivos.abrir")[-1][1], {"archivo": "Documentos/Escaneos/escaneo-1.pdf"})
        self.assertEqual(self.nucleo.ultimo_archivo, "Documentos/Escaneos/escaneo-1.pdf")   # «imprímelo» también
        self.assertEqual(self.ia.pedidos, [])


# ───────────────────────── memorias USB ─────────────────────────
class ConMemoria(unittest.TestCase):
    """Una memoria «KINGSTON» montada (falsa): /proc/mounts y /media/<persona> de prueba."""

    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-casa-")).resolve()
        (self.casa / "Documentos").mkdir()
        (self.casa / "Documentos" / "informe.txt").write_text("hola")
        (self.casa / "Imágenes").mkdir()
        (self.casa / "Imágenes" / "foto1.jpg").write_bytes(b"jpg")
        (self.casa / "Imágenes" / ".oculta").write_text("x")
        (self.casa / ".ssh").mkdir()
        (self.casa / ".ssh" / "id_rsa").write_text("CLAVE")
        (self.casa / "Imágenes" / "enlace").symlink_to(self.casa / ".ssh")
        self.media = pathlib.Path(tempfile.mkdtemp(prefix="markai-media-")).resolve()
        self.usb = self.media / "KINGSTON"
        self.usb.mkdir()
        (self.usb / "viejo.txt").write_text("de la memoria")
        (self.usb / "programa.desktop").write_text("[Desktop Entry]")
        (self.usb / "atajo").symlink_to(self.casa / ".ssh")
        (self.media / "SUELTA").mkdir()   # una carpeta que NO está montada: no cuenta
        self.montajes = pathlib.Path(tempfile.mkdtemp()) / "mounts"
        self.montajes.write_text(f"/dev/sda2 / ext4 rw 0 0\n/dev/sdb1 {self.usb} vfat rw 0 0\n"
                                 f"tmpfs {self.media}/NOESDISCO tmpfs rw 0 0\n")
        for p in (mock.patch.object(frenos, "MONTAJES", self.montajes),
                  mock.patch.object(frenos, "BASES_MEMORIA", [str(self.media)])):
            p.start()
            self.addCleanup(p.stop)
        herramientas.PASOS.clear()
        frenos.empezar_pedido()

    def decide(self, herramienta, args, tarea="copia el informe a la memoria", fuera=False):
        accion = {"copiar": "copiar", "mover": "mover", "borrar": "a_papelera", "listar": "listar",
                  "leer": "leer", "escribir": "crear", "abrir_archivo": "abrir", "imprimir": "imprimir"}[herramienta]
        args = herramientas.argumentos("archivos", {"accion": accion, **args}, self.casa)
        _, sale, cambia, _, _ = herramientas.TABLA[("archivos", accion)]
        return frenos.decidir(herramienta, args, tarea, self.casa, fuera, sale, cambia), args

    def test_la_memoria_se_ve(self):
        self.assertEqual(frenos.memorias(), [self.usb])
        self.assertEqual(frenos.memorias(con_disco=True), [(self.usb, "/dev/sdb1")])
        self.assertIsNone(frenos.en_memoria(str(self.media / "SUELTA" / "x")))

    def test_la_memoria_dicha_se_entiende(self):
        for dicho in ("la memoria", "memoria", "USB", "la USB", "mi memoria USB", "pendrive", "KINGSTON"):
            self.assertEqual(herramientas.ruta_normal(dicho, self.casa), str(self.usb), dicho)
        self.assertEqual(herramientas.ruta_normal("la memoria/fotos", self.casa), str(self.usb / "fotos"))
        self.assertEqual(herramientas.ruta_normal("la memoria/.ocultas", self.casa), "la memoria/.ocultas")
        # una memoria que se llame como una carpeta de siempre no se lleva lo de casa («Documents» → Documentos)
        otra = self.media / "Documents"
        otra.mkdir()
        self.montajes.write_text(self.montajes.read_text() + f"/dev/sdc1 {otra} vfat rw 0 0\n")
        self.assertEqual(herramientas.ruta_normal("Documents/informe.txt", self.casa), "Documentos/informe.txt")

    def test_frenos(self):
        (nivel, _), args = self.decide("copiar", {"origen": "Documentos/informe.txt", "destino": "la memoria"})
        self.assertEqual(nivel, LIBRE)
        self.assertEqual(args["destino"], str(self.usb))
        self.assertEqual(self.decide("listar", {"carpeta": "la memoria"})[0][0], LIBRE)
        self.assertEqual(self.decide("leer", {"archivo": "la memoria/viejo.txt"})[0][0], LIBRE)
        self.assertEqual(self.decide("abrir_archivo", {"archivo": "la memoria"})[0][0], LIBRE)
        self.assertEqual(self.decide("copiar", {"origen": "la memoria/viejo.txt", "destino": "Documentos"})[0][0], LIBRE)
        # mover o borrar en la memoria: «¿lo hago?»
        self.assertEqual(self.decide("mover", {"origen": "Documentos/informe.txt", "destino": "la memoria"})[0][0],
                         CON_VOZ)
        self.assertEqual(self.decide("mover", {"origen": "la memoria/viejo.txt", "destino": "Documentos"})[0][0], CON_VOZ)
        self.assertEqual(self.decide("borrar", {"archivo": "la memoria/viejo.txt"}, "borra viejo de la memoria")[0][0],
                         CON_VOZ)
        # nunca
        for herramienta, args in (("escribir", {"archivo": "la memoria/nuevo.txt", "texto": "x"}),
                                  ("borrar", {"archivo": "la memoria"}),
                                  ("mover", {"origen": "la memoria", "destino": "Documentos"}),
                                  ("copiar", {"origen": "la memoria/programa.desktop", "destino": "Documentos"}),
                                  ("copiar", {"origen": "la memoria/atajo/id_rsa", "destino": "Documentos"}),
                                  ("copiar", {"origen": ".ssh/id_rsa", "destino": "la memoria"}),
                                  ("copiar", {"origen": ".", "destino": "la memoria"}),
                                  ("copiar", {"origen": "Documentos/informe.txt", "destino": str(self.media / "SUELTA")}),
                                  ("listar", {"carpeta": str(self.media / "NOESDISCO")})):
            self.assertEqual(self.decide(herramienta, args)[0][0], BLOQUEADO, (herramienta, args))
        # tras leer de fuera, copiar a la memoria pregunta
        self.assertEqual(self.decide("copiar", {"origen": "Documentos/informe.txt", "destino": "la memoria"},
                                     fuera=True)[0][0], CON_VOZ)

    def test_sin_memoria_lo_dice(self):
        self.montajes.write_text("/dev/sda2 / ext4 rw 0 0\n")
        (nivel, motivo), _ = self.decide("copiar", {"origen": "Documentos/informe.txt", "destino": "la memoria"})
        self.assertEqual(nivel, BLOQUEADO)
        self.assertIn("no veo ninguna memoria", motivo)

    def test_copiar_a_la_memoria_y_deshacer(self):
        r = herramientas.copiar(self.casa, "Documentos/informe.txt", str(self.usb))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.texto, "Copiado «informe.txt» a tu memoria KINGSTON.")
        self.assertEqual((self.usb / "informe.txt").read_text(), "hola")
        self.assertTrue(herramientas.deshacer_archivo(self.casa, herramientas.PASOS[-1]))
        self.assertFalse((self.usb / "informe.txt").exists())
        self.assertTrue(any((self.casa / ".local/share/Trash/files").iterdir()), "lo deshecho va a la papelera, no se borra")

    def test_pasar_las_fotos(self):
        self.assertEqual(rapido.buscar("pasa las fotos a la USB"),
                         ("hacer", "archivos", "copiar", {"origen": "Imágenes", "destino": "la memoria"}))
        r = herramientas.copiar(self.casa, "Imágenes", str(self.usb))
        self.assertTrue(r.ok, r.texto)
        copiadas = sorted(p.name for p in (self.usb / "Imágenes").iterdir())
        self.assertEqual(copiadas, ["foto1.jpg"], "nada oculto ni enlaces (podían llevar tus claves)")
        r = herramientas.copiar(self.casa, "Imágenes", str(self.usb))
        self.assertTrue((self.usb / "Imágenes (2)" / "foto1.jpg").exists(), "no pisa la que ya estaba")

    def test_lo_que_viene_de_la_memoria_no_se_ejecuta(self):
        (self.usb / "guion.txt").write_text("x")
        (self.usb / "guion.txt").chmod(0o755)
        r = herramientas.copiar(self.casa, str(self.usb / "guion.txt"), "Documentos")
        self.assertTrue(r.ok, r.texto)
        self.assertFalse(os.access(self.casa / "Documentos" / "guion.txt", os.X_OK))

    def test_listar_y_mover(self):
        r = herramientas.listar(self.casa, str(self.usb))
        self.assertIn(str(self.usb / "viejo.txt"), r.texto)
        r = herramientas.mover(self.casa, str(self.usb / "viejo.txt"), "Documentos")
        self.assertTrue(r.ok, r.texto)
        self.assertTrue((self.casa / "Documentos" / "viejo.txt").exists())
        self.assertTrue(herramientas.deshacer_archivo(self.casa, herramientas.PASOS[-1]))
        self.assertTrue((self.usb / "viejo.txt").exists(), "«deshaz» la devuelve a la memoria")

    def test_no_cabe(self):
        Uso = type("Uso", (), {"free": 1, "total": 10, "used": 9})
        with mock.patch.object(herramientas.shutil, "disk_usage", lambda r: Uso()):
            r = herramientas.copiar(self.casa, "Documentos/informe.txt", str(self.usb))
        self.assertFalse(r.ok)
        self.assertIn("No cabe", r.texto)

    def test_expulsar(self):
        ordenes = []

        async def orden(*argv, espera=10, lanzar=False):
            ordenes.append(argv)
            return 0, ""
        with mock.patch.object(brazo, "_orden", orden):
            r = asyncio.run(brazo.BrazoSesion()._equipo_expulsar())
        self.assertEqual(r["texto"], "Listo: ya puedes sacar tu memoria KINGSTON.")
        self.assertEqual(ordenes, [("udisksctl", "unmount", "-b", "/dev/sdb1"), ("udisksctl", "power-off", "-b", "/dev/sdb1")])

    def test_expulsar_ocupada(self):
        async def orden(*argv, espera=10, lanzar=False):
            return (1, "target is busy") if argv[1] == "unmount" else (0, "")
        with mock.patch.object(brazo, "_orden", orden):
            r = asyncio.run(brazo.BrazoSesion()._equipo_expulsar())
        self.assertFalse(r["ok"])
        self.assertIn("la está usando", r["texto"])
        self.assertFalse(frases.tiene_prohibido(r["texto"]))

    def test_expulsar_sin_memoria(self):
        self.montajes.write_text("")
        r = asyncio.run(brazo.BrazoSesion()._equipo_expulsar())
        self.assertIn("No veo ninguna memoria", r["texto"])

    def test_frases(self):
        for frase in ("saca la memoria", "expulsa la memoria", "saca la USB", "expulsa la memoria con seguridad"):
            self.assertEqual(rapido.buscar(frase), ("hacer", "equipo", "expulsar", {}), frase)
        self.assertEqual(nucleo_mod.COPIA_ESTO.fullmatch("copia esto a la memoria").group("donde"), "la memoria")
        n, sale, cambia, _, _ = herramientas.TABLA[("equipo", "expulsar")]
        self.assertEqual(frenos.decidir(n, {}, "saca la memoria", self.casa, False, sale, cambia)[0], LIBRE)


# ───────────────────────── pantallas y proyector ─────────────────────────
def _salida(nombre, tipo, modos, actual, encendida=True, x=0, escala=1, prioridad=1):
    return {"id": hash(nombre) % 100, "name": nombre, "type": tipo, "connected": True, "enabled": encendida,
            "currentModeId": actual, "preferredModes": [modos[0][0]], "pos": {"x": x, "y": 0}, "scale": escala,
            "priority": prioridad,
            "modes": [{"id": i, "name": f"{w}x{h}@60", "size": {"width": w, "height": h}, "refreshRate": 60.0}
                      for i, w, h in modos]}


PORTATIL = _salida("eDP-1", 7, [("1", 1920, 1080), ("2", 1366, 768), ("3", 1280, 720)], "1")
PROYECTOR = _salida("HDMI-A-1", 6, [("10", 1024, 768), ("11", 1280, 720), ("12", 800, 600)], "10", encendida=False,
                    prioridad=2)


class Pantalla(unittest.TestCase):
    def setUp(self):
        frenos.DATOS.mkdir(parents=True, exist_ok=True)
        (frenos.DATOS / "pantalla-antes.json").unlink(missing_ok=True)

    def correr(self, que, salidas=(PORTATIL, PROYECTOR), codigo=0):
        ordenes = []

        async def orden(*argv, espera=10, lanzar=False):
            ordenes.append(argv)
            if argv[:2] == ("kscreen-doctor", "-j"):
                return 0, "kscreen.doctor: aviso\n" + json.dumps({"outputs": list(salidas)})
            return codigo, ""
        with mock.patch.object(brazo, "_orden", orden):
            r = asyncio.run(brazo.BrazoSesion()._equipo_pantalla(que=que))
        return r, [o for o in ordenes if o[:2] != ("kscreen-doctor", "-j")]

    def test_duplicar_en_una_sola_orden(self):
        r, ordenes = self.correr("duplicar")
        self.assertTrue(r["ok"])
        self.assertEqual(len(ordenes), 1, "UNA orden")
        self.assertEqual(ordenes[0], ("kscreen-doctor", "output.eDP-1.enable", "output.eDP-1.mode.3",
                                      "output.eDP-1.position.0,0", "output.HDMI-A-1.enable",
                                      "output.HDMI-A-1.mode.11", "output.HDMI-A-1.position.0,0"))
        self.assertEqual(r["datos"], {"probar_pantalla": True})
        self.assertEqual(r["deshacer"], {"herramienta": "equipo", "accion": "pantalla", "args": {"que": "volver"}})
        antes = json.loads((frenos.DATOS / "pantalla-antes.json").read_text())
        self.assertEqual([(a["nombre"], a["encendida"], a["modo"]) for a in antes],
                         [("eDP-1", True, "1"), ("HDMI-A-1", False, "10")])

    def test_extender_a_la_derecha(self):
        r, ordenes = self.correr("extender")
        self.assertIn("output.HDMI-A-1.position.1920,0", ordenes[0])
        self.assertIn("output.HDMI-A-1.mode.10", ordenes[0])
        self.assertIn("output.eDP-1.position.0,0", ordenes[0])

    def test_extender_con_escala(self):
        portatil = dict(PORTATIL, scale=1.5)
        r, ordenes = self.correr("extender", salidas=(portatil, PROYECTOR))
        self.assertIn("output.HDMI-A-1.position.1280,0", ordenes[0])

    def test_solo_una(self):
        _, ordenes = self.correr("solo_externa")
        self.assertIn("output.eDP-1.disable", ordenes[0])
        self.assertIn("output.HDMI-A-1.enable", ordenes[0])
        _, ordenes = self.correr("solo_portatil")
        self.assertIn("output.HDMI-A-1.disable", ordenes[0])
        self.assertNotIn("output.eDP-1.disable", ordenes[0])

    def test_volver(self):
        self.correr("solo_externa")
        r, ordenes = self.correr("volver")
        self.assertTrue(r["ok"])
        self.assertEqual(ordenes[0], ("kscreen-doctor", "output.eDP-1.enable", "output.eDP-1.position.0,0",
                                      "output.eDP-1.mode.1", "output.eDP-1.scale.1", "output.HDMI-A-1.disable"))

    def test_sin_otra_pantalla(self):
        r, ordenes = self.correr("duplicar", salidas=(PORTATIL,))
        self.assertFalse(r["ok"])
        self.assertIn("No veo otra pantalla", r["texto"])
        self.assertEqual(ordenes, [])

    def test_sin_portatil(self):
        r, _ = self.correr("solo_portatil", salidas=(dict(PROYECTOR, enabled=True), _salida("DP-1", 14, [("1", 1920, 1080)], "1")))
        self.assertFalse(r["ok"])
        self.assertIn("no tiene pantalla de portátil", r["texto"])

    def test_si_falla_lo_dice_sin_tecnicismos(self):
        r, _ = self.correr("duplicar", codigo=1)
        self.assertFalse(r["ok"])
        self.assertFalse(frases.tiene_prohibido(r["texto"]))
        self.assertNotIn("datos", r)

    def test_frases_y_frenos(self):
        casos = {"duplica la pantalla": "duplicar", "pon el proyector": "duplicar", "extiende la pantalla": "extender",
                 "apaga la pantalla del portátil": "solo_externa", "quita el proyector": "solo_portatil",
                 "pon la pantalla en el televisor": "duplicar"}
        for frase, que in casos.items():
            self.assertEqual(rapido.buscar(frase), ("hacer", "equipo", "pantalla", {"que": que}), frase)
        self.assertIsNone(rapido.buscar("apaga la pantalla"))   # eso no es el proyector: lo piensa la IA
        n, sale, cambia, _, _ = herramientas.TABLA[("equipo", "pantalla")]
        casa = pathlib.Path.home()
        self.assertEqual(frenos.decidir(n, {"que": "duplicar"}, "duplica la pantalla", casa, False, sale, cambia)[0], LIBRE)
        self.assertEqual(frenos.decidir(n, {"que": "solo_externa"}, "resume este correo", casa, True, sale, cambia)[0],
                         BLOQUEADO)
        self.assertEqual(frenos.decidir(n, {"que": "volver"}, "deshaz", casa, True, sale, cambia)[0], LIBRE)
        self.assertEqual(herramientas.argumentos("equipo", {"accion": "pantalla", "mode": "mirror"}), {"que": "duplicar"})


# ───────────────────────── bluetooth y por dónde suena ─────────────────────────
class Bluetooth(unittest.TestCase):
    APARATOS = {"AA:AA:AA:AA:AA:01": ("JBL Flip 5", "audio-card", True, False),
                "AA:AA:AA:AA:AA:02": ("Audífonos Sony", "audio-headphones", True, True),
                "AA:AA:AA:AA:AA:03": ("Teclado Logi", "input-keyboard", True, False)}

    def correr(self, aparatos=None, **args):
        aparatos = self.APARATOS if aparatos is None else aparatos
        ordenes = []

        async def orden(*argv, espera=10, lanzar=False):
            ordenes.append(argv)
            if argv[:2] == ("bluetoothctl", "devices"):
                return 0, "".join(f"Device {mac} {n}\n" for mac, (n, *_r) in aparatos.items())
            if argv[:2] == ("bluetoothctl", "info"):
                n, icono, emparejado, conectado = aparatos[argv[2]]
                return 0, (f"Device {argv[2]}\n\tName: {n}\n\tIcon: {icono}\n\tPaired: {'yes' if emparejado else 'no'}\n"
                           f"\tConnected: {'yes' if conectado else 'no'}\n")
            return 0, ""
        with mock.patch.object(brazo, "_orden", orden), mock.patch.object(brazo.shutil, "which", lambda n: "/x"):
            r = asyncio.run(brazo.BrazoSesion()._equipo_bluetooth(**args))
        return r, ordenes

    def test_lo_conocido_se_conecta_sin_buscar(self):
        r, ordenes = self.correr(nombre="jbl")
        self.assertEqual(r["texto"], "Conectado: JBL Flip 5.")
        self.assertIn(("bluetoothctl", "connect", "AA:AA:AA:AA:AA:01"), ordenes)
        self.assertFalse(any("scan" in o for o in ordenes), "sin los 12 s de búsqueda")
        self.assertFalse(any("pair" in o for o in ordenes))

    def test_conecta_mis_audifonos_con_uno_guardado(self):
        r, ordenes = self.correr()
        self.assertEqual(r["texto"], "Conectado: JBL Flip 5.")   # el Sony ya está conectado; el teclado no cuenta

    def test_varios_guardados_pregunta(self):
        aparatos = dict(self.APARATOS)
        aparatos["AA:AA:AA:AA:AA:02"] = ("Audífonos Sony", "audio-headphones", True, False)
        r, ordenes = self.correr(aparatos)
        self.assertEqual([o["texto"] for o in r["datos"]["opciones"]], ["JBL Flip 5", "Audífonos Sony"])
        self.assertFalse(any("connect" in o for o in ordenes))

    def test_desconectar_y_deshacer(self):
        r, ordenes = self.correr(que="desconectar")
        self.assertEqual(r["texto"], "Desconecté Audífonos Sony.")
        self.assertIn(("bluetoothctl", "disconnect", "AA:AA:AA:AA:AA:02"), ordenes)
        self.assertEqual(r["deshacer"]["args"], {"que": "conectar", "nombre": "Audífonos Sony"})

    def test_olvidar(self):
        r, ordenes = self.correr(que="olvidar", nombre="jbl")
        self.assertIn(("bluetoothctl", "remove", "AA:AA:AA:AA:AA:01"), ordenes)
        self.assertIn("olvidé", r["texto"])

    def test_el_teclado_nunca(self):
        r, ordenes = self.correr(que="olvidar", nombre="teclado")
        self.assertFalse(any("remove" in o for o in ordenes))
        r, ordenes = self.correr(nombre="teclado")
        self.assertFalse(any(o[:2] == ("bluetoothctl", "connect") for o in ordenes))

    def test_frenos_y_frases(self):
        n, sale, cambia, _, _ = herramientas.TABLA[("equipo", "bluetooth")]
        casa = pathlib.Path.home()
        self.assertEqual(frenos.decidir(n, {"que": "olvidar", "nombre": "jbl"}, "olvida el parlante jbl", casa, False,
                                        sale, cambia)[0], CON_VOZ)
        self.assertEqual(frenos.decidir(n, {"que": "desconectar"}, "desconecta los audífonos", casa, False,
                                        sale, cambia)[0], LIBRE)
        self.assertEqual(rapido.buscar("desconecta los audífonos"), ("hacer", "equipo", "bluetooth", {"que": "desconectar"}))
        self.assertEqual(rapido.buscar("olvida el parlante JBL"),
                         ("hacer", "equipo", "bluetooth", {"que": "olvidar", "nombre": "jbl"}))
        self.assertEqual(rapido.buscar("conecta mis audífonos"), ("hacer", "equipo", "bluetooth", {}))


WPCTL = """PipeWire 'pipewire-0' [1.4.2]
Audio
 ├─ Devices:
 │      42. Built-in Audio                      [alsa]
 │      77. JBL Flip 5                          [bluez5]
 │
 ├─ Sinks:
 │  *   48. Built-in Audio Analog Stereo        [vol: 0.40]
 │      79. JBL Flip 5                          [vol: 0.50]
 │      51. Built-in Audio Digital Stereo (HDMI) [vol: 1.00]
 │
 ├─ Sources:
 │  *   49. Built-in Audio Analog Stereo        [vol: 1.00]
"""


class Sonido(unittest.TestCase):
    def correr(self, nombre):
        ordenes = []

        async def orden(*argv, espera=10, lanzar=False):
            ordenes.append(argv)
            if argv[:2] == ("wpctl", "status"):
                return 0, WPCTL
            if argv[:2] == ("wpctl", "inspect"):
                return 0, '  * device.api = "bluez5"' if argv[2] == "79" else '  * device.api = "alsa"'
            return 0, ""
        with mock.patch.object(brazo, "_orden", orden):
            r = asyncio.run(brazo.BrazoSesion()._equipo_sonido(nombre=nombre))
        return r, [o for o in ordenes if o[:2] == ("wpctl", "set-default")]

    def test_por_los_audifonos(self):
        r, puestas = self.correr("audifonos")
        self.assertEqual(puestas, [("wpctl", "set-default", "79")])
        self.assertEqual(r["texto"], "Listo: ahora suena por JBL Flip 5.")
        self.assertEqual(r["deshacer"]["args"], {"nombre": "Built-in Audio Analog Stereo"})

    def test_por_el_equipo(self):
        r, puestas = self.correr("equipo")
        self.assertEqual(puestas, [])
        self.assertIn("Ya suena por", r["texto"])

    def test_por_la_tele(self):
        r, puestas = self.correr("la tele")
        self.assertEqual(puestas, [("wpctl", "set-default", "51")])

    def test_no_se_sabe_pregunta(self):
        r, puestas = self.correr("la nevera")
        self.assertEqual(len(r["datos"]["opciones"]), 3)
        self.assertEqual(puestas, [])

    def test_frases(self):
        self.assertEqual(rapido.buscar("que suene por los audífonos"),
                         ("hacer", "equipo", "sonido", {"nombre": "audifonos"}))
        self.assertEqual(rapido.buscar("que suene por el equipo"), ("hacer", "equipo", "sonido", {"nombre": "equipo"}))
        self.assertEqual(rapido.buscar("pon el sonido a 50")[1:3], ("sistema", "volumen"))
        self.assertEqual(rapido.buscar("pon la música en youtube")[1:3], ("medios", "reproducir"))


class TextosSinTecnicismos(unittest.TestCase):
    def test_textos_nuevos(self):
        from idioma import TEXTOS
        for clave, texto in TEXTOS["frases"].items():
            if clave.startswith(("impresora_", "imprimir_", "escaner_", "memoria_", "pantalla_", "bt_", "sonido_",
                                 "mejorar_ia")):
                self.assertFalse(frases.tiene_prohibido(texto), clave)


if __name__ == "__main__":
    unittest.main()
