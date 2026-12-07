# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 19/11 (Asus, ISO del 18/11): lo que dijo el agente no cuadraba con lo que hizo, la papelera no se encontraba ni
se vaciaba, una orden compuesta acabó comprimiendo Descargas entera, la impresora «imprimió» sin sacar nada, la carta
quedó en borradores sin decirlo y no se veía lo que había hecho el agente.
"""
import json
import pathlib
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import comprimidos
import correo
import frenos
import herramientas
import impresion
import nucleo
import rapido
from prueba_correo import ImapFalso, SmtpFalso
from prueba_fase1 import Cups
from prueba_nucleo import Base, herramienta, local, ServidorIA

TRASH = pathlib.Path(".local/share/Trash")


def casa():
    c = pathlib.Path(tempfile.mkdtemp(prefix="markai-1911-")).resolve()
    for d in ("Documentos", "Descargas", "Escritorio"):
        (c / d).mkdir()
    return c


# ───────────────────────── 1. lo que dice = lo que hizo ─────────────────────────
class LoQueDiceEsLoQueHizo(unittest.TestCase):
    def test_enviar_a_la_papelera_es_borrar(self):
        # la frase del Asus: borró y la corrección decía «No he enviado nada»
        for texto in ("He enviado los documentos del escritorio a la papelera.",
                      "Listo, he mandado los 3 documentos a la papelera.",
                      "He movido los archivos a la papelera; se pueden recuperar."):
            self.assertIsNone(nucleo.corregir(texto, {"borrar"}), texto)

    def test_sin_hacerlo_se_sigue_corrigiendo(self):
        self.assertIsNotNone(nucleo.corregir("He enviado los documentos a la papelera.", set()))
        self.assertIsNotNone(nucleo.corregir("Ya he enviado el correo.", {"borrar"}))

    def test_si_algo_se_hizo_se_dice_eso(self):
        r = nucleo.corregir("Ya he enviado el correo a Ana.", {"borrar"}, ["Hecho: a.txt está en la papelera."])
        self.assertIn("Lo que sí hice: Hecho: a.txt está en la papelera.", r)
        self.assertNotIn("Dime si lo intento", r)

    def test_borrador_no_es_enviado(self):
        r = nucleo.corregir("Listo, ya he enviado la carta.", {"redactar"})
        self.assertTrue(r.startswith("No lo envié: lo dejé en tus borradores."), r)

    def test_vaciar_si_es_para_siempre(self):
        self.assertIsNone(nucleo.corregir("He vaciado la papelera: lo de ahí se borró para siempre.", {"vaciar_papelera"}))
        self.assertIsNotNone(nucleo.corregir("He vaciado la papelera para siempre.", set()))


# ───────────────────────── 2. la papelera de verdad ─────────────────────────
class Papelera(unittest.TestCase):
    def setUp(self):
        self.casa = casa()
        herramientas.PASOS.clear()

    def test_va_a_la_papelera_de_dolphin_y_se_deshace(self):
        (self.casa / "Escritorio" / "carta.odt").write_text("hola")
        r = herramientas.a_papelera(self.casa, "Escritorio/carta.odt")
        self.assertTrue(r.ok, r.texto)
        en = self.casa / TRASH / "files" / "carta.odt"
        ficha = (self.casa / TRASH / "info" / "carta.odt.trashinfo").read_text()
        self.assertTrue(en.is_file())
        self.assertIn("[Trash Info]", ficha)
        self.assertIn(f"Path={self.casa / 'Escritorio' / 'carta.odt'}", ficha)   # «Restaurar» de Dolphin
        self.assertFalse((self.casa / "papelera").exists(), "ya no la carpeta propia que nadie encontraba")
        # otro con el mismo nombre no pisa
        (self.casa / "Escritorio" / "carta.odt").write_text("otra")
        herramientas.a_papelera(self.casa, "Escritorio/carta.odt")
        self.assertTrue((self.casa / TRASH / "files" / "carta 2.odt").is_file())
        # deshacer: vuelve a su sitio y se lleva su ficha
        paso = herramientas.PASOS[-1]
        self.assertTrue(herramientas.deshacer_archivo(self.casa, paso))
        self.assertEqual((self.casa / "Escritorio" / "carta.odt").read_text(), "otra")
        self.assertFalse((self.casa / TRASH / "info" / "carta 2.odt.trashinfo").exists())

    def test_vaciar(self):
        for n in ("a.txt", "b.txt"):
            (self.casa / "Documentos" / n).write_text("x")
            herramientas.a_papelera(self.casa, f"Documentos/{n}")
        self.assertEqual(frenos.en_papelera(self.casa), 2)
        r = herramientas.vaciar_papelera(self.casa)
        self.assertTrue(r.ok)
        self.assertIn("2 cosas", r.texto)
        self.assertEqual(frenos.en_papelera(self.casa), 0)
        self.assertEqual(list((self.casa / TRASH / "info").iterdir()), [])
        self.assertEqual(herramientas.vaciar_papelera(self.casa).texto, "La papelera ya está vacía.")

    def test_vaciar_es_solo_con_el_boton(self):
        (self.casa / TRASH / "files").mkdir(parents=True)
        (self.casa / TRASH / "files" / "x.txt").write_text("x")
        nivel, motivo = frenos.decidir("vaciar_papelera", {}, "vacía la papelera", self.casa, False, False, True)
        self.assertEqual(nivel, frenos.CON_OK)
        self.assertIn("para siempre", motivo)
        nivel, _ = frenos.decidir("vaciar_papelera", {}, "resume el correo", self.casa, True, False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO, "un correo trampa no vacía la papelera")
        # la papelera misma no se mueve ni se borra entera
        nivel, _ = frenos.decidir("borrar", {"archivo": ".local/share/Trash"}, "borra eso", self.casa, False, False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO)

    def test_frases(self):
        for t in ("abre la papelera", "¿dónde está la papelera?", "muéstrame la papelera"):
            self.assertEqual(rapido.buscar(t), ("hacer", "archivos", "abrir", {"archivo": "papelera"}), t)
        for t in ("vacía la papelera", "vaciar la papelera", "limpia la papelera por favor",
                  "borra lo que hay en la papelera"):
            self.assertEqual(rapido.buscar(t), ("hacer", "archivos", "vaciar_papelera", {}), t)
        r = rapido.buscar("borra mis fotos para siempre")
        self.assertEqual(r[0], "decir", "borrar algo directo para siempre sigue sin hacerse")

    def test_el_brazo_abre_trash(self):
        import asyncio
        import brazo
        ordenes = []

        async def orden(*argv, **_):
            ordenes.append(argv)
            return 0, ""
        with mock.patch.object(brazo, "_orden", orden), \
                mock.patch.object(brazo.shutil, "which", lambda n: f"/usr/bin/{n}"), \
                mock.patch.object(herramientas, "TRABAJO", self.casa):
            r = asyncio.run(brazo.BrazoSesion()._archivos_abrir(archivo="papelera"))
        self.assertTrue(r["ok"], r)
        self.assertIn("trash:/", ordenes[0])
        self.assertIn("vacía", r["texto"])


class VaciarCarpeta(unittest.TestCase):
    """JC 30/11 (Asus): «borra todo lo que esté en Descargas» → «no puedo borrarlo todo de una»; «borra el archivo
    markai actualización 2911» → no lo encontraba (era «markai-actualizacion-2911.zip»). Siempre a la papelera."""

    def setUp(self):
        self.casa = casa()
        herramientas.PASOS.clear()
        d = self.casa / "Descargas"
        for n in ("markai-actualizacion-2911.zip", "foto.jpg", "a medias.iso.part", ".oculto"):
            (d / n).write_text("x")
        (d / "carpeta").mkdir()

    def test_frases(self):
        for t in ("borra todo lo que esté en Descargas", "Borra todo lo que hay en la carpeta de descargas.",
                  "elimina todos los archivos de Descargas", "vacía la carpeta de descargas",
                  "manda todo lo de descargas a la papelera", "borra todo de descargas"):
            self.assertEqual(rapido.buscar(t), ("hacer", "archivos", "vaciar_carpeta", {"carpeta": "descargas"}), t)
        for t in ("mándame todo lo de descargas", "organiza descargas", "borra todo", "pasa todo lo de descargas a "
                  "documentos", "borra descargas"):
            r = rapido.buscar(t)
            self.assertFalse(r and r[1:3] == ("archivos", "vaciar_carpeta"), t)
        self.assertNotIn(("archivos", "vaciar_carpeta"), capacidades_visibles(), "la IA no lo ve")

    def test_lo_que_hay_y_la_pregunta(self):
        self.assertEqual(herramientas.contenido_carpeta(self.casa, "descargas"),
                         ["carpeta", "foto.jpg", "markai-actualizacion-2911.zip"], "sin lo oculto ni lo a medio bajar")
        nivel, motivo = frenos.decidir("vaciar_carpeta", {"carpeta": "descargas"},
                                       "borra todo lo que esté en descargas", self.casa, False, False, True)
        self.assertEqual(nivel, frenos.CON_VOZ, "una sola confirmación: se puede recuperar")
        self.assertIn("3 cosas de Descargas", motivo)
        self.assertIn("«foto.jpg»", motivo)
        nivel, _ = frenos.decidir("vaciar_carpeta", {"carpeta": "descargas"}, "resume el correo", self.casa, True,
                                  False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO, "un correo trampa no vacía Descargas")
        for raro in (".", "papelera", "~", "Descargas/carpeta", "/etc", "../"):
            nivel, _ = frenos.decidir("vaciar_carpeta", {"carpeta": raro}, "borra todo lo de ahí", self.casa, False,
                                      False, True)
            self.assertEqual(nivel, frenos.BLOQUEADO, raro)

    def test_a_la_papelera_y_se_deshace(self):
        nombres = herramientas.contenido_carpeta(self.casa, "descargas")
        (self.casa / "Descargas" / "llego-despues.pdf").write_text("x")   # llegó mientras esperaba el «sí»
        r = herramientas.vaciar_carpeta(self.casa, "descargas", nombres)
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Listo: pasé 3 archivos de Descargas a la papelera. Puedes recuperarlos.", r.texto)
        self.assertEqual(sorted(p.name for p in (self.casa / "Descargas").iterdir()),
                         [".oculto", "a medias.iso.part", "llego-despues.pdf"])
        self.assertTrue((self.casa / TRASH / "files" / "foto.jpg").is_file())
        self.assertEqual(len(herramientas.PASOS), 3)
        for paso in reversed(herramientas.PASOS):
            self.assertTrue(herramientas.deshacer_archivo(self.casa, paso))
        self.assertTrue((self.casa / "Descargas" / "foto.jpg").is_file())

    def test_nombre_aproximado(self):
        for dicho in ("markai actualización 2911", "Markai Actualizacion 2911", "markai-actualizacion-2911",
                      "Descargas/markai actualización 2911", "markai_actualización_2911.zip"):
            self.assertEqual(herramientas.nombre_parecido(self.casa, dicho), "Descargas/markai-actualizacion-2911.zip",
                             dicho)
        self.assertIsNone(herramientas.nombre_parecido(self.casa, "markai"), "a medias no se adivina")
        (self.casa / "Documentos" / "markai actualizacion 2911.txt").write_text("x")
        self.assertIsNone(herramientas.nombre_parecido(self.casa, "markai actualización 2911"), "dos: no se adivina")
        (self.casa / "Descargas" / "contraseñas banco.txt").write_text("x")
        self.assertIsNone(herramientas.nombre_parecido(self.casa, "contraseñas banco"), "nunca un secreto")


def capacidades_visibles():
    import capacidades
    return capacidades.visibles("nube")


class VaciarCarpetaEnElAgente(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        d = self.nucleo.trabajo / "Descargas"
        d.mkdir()
        for n in ("markai-actualizacion-2911.zip", "foto.jpg"):
            (d / n).write_text("x")

    async def test_una_confirmacion_hablada_y_a_la_papelera(self):
        await self.cara.pedir("borra todo lo que esté en Descargas", origen="voz")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        todo = p["texto"] + " ".join(p.get("detalle") or [])
        self.assertIn("2 cosas de Descargas", todo)
        self.assertIn("markai-actualizacion-2911.zip", todo)
        self.assertTrue((self.nucleo.trabajo / "Descargas" / "foto.jpg").exists(), "nada antes del «sí»")
        await self.cara.pedir("sí", origen="voz")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertIn("a la papelera", m["texto"])
        self.assertEqual(list((self.nucleo.trabajo / "Descargas").iterdir()), [])
        self.assertEqual(frenos.en_papelera(self.nucleo.trabajo), 2)
        self.assertEqual(self.ia.pedidos, [], "sin la IA")

    async def test_vacia_no_pregunta(self):
        for p in (self.nucleo.trabajo / "Descargas").iterdir():
            p.unlink()
        await self.cara.pedir("borra todo lo que hay en descargas")
        m = await self.final()
        self.assertEqual(m["texto"], "Descargas ya está vacía.")

    async def test_el_archivo_por_su_nombre_aproximado(self):
        self.ia.guion = [herramienta("archivos", {"accion": "a_papelera", "archivo": "markai actualización 2911"}),
                         "ok"]
        await self.cara.pedir("borra el archivo markai actualización 2911")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertIn("markai-actualizacion-2911.zip", p["texto"] + " ".join(p.get("detalle") or []))
        await self.cara.pedir("sí")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "respuesta"), 10)
        self.assertFalse((self.nucleo.trabajo / "Descargas" / "markai-actualizacion-2911.zip").exists())
        self.assertTrue((self.nucleo.trabajo / TRASH / "files" / "markai-actualizacion-2911.zip").is_file())


class DocumentoQueSeVe(Base):
    """JC 30/11: la carta que Markai crea se abre enseguida y se dice dónde quedó; cambiarla («cambia la fecha al 5 de
    diciembre») no pide confirmación (es suya y recién hecha) y, si estaba abierta, se vuelve a abrir con el cambio."""

    DOC = "Documentos/Reunión.odt"

    def _crear(self, texto):
        return herramienta("archivos", {"accion": "crear", "archivo": self.DOC, "texto": texto})

    def abiertos(self):
        return [a.get("archivo") for v, a, _ in self.brazo.hechas() if v == "archivos.abrir"]

    async def test_se_abre_y_se_dice_donde(self):
        self.ia.guion = [self._crear("Reunión del equipo el 4 de diciembre a las 9."), "ok"]
        await self.cara.pedir("escribe un documento para la reunión del 4 de diciembre a las 9")
        await self.final(espera=10)
        self.assertTrue((self.trabajo / self.DOC).is_file())
        self.assertEqual(self.abiertos(), [self.DOC], "se abre enseguida, una vez")
        resultado = json.dumps(self.ia.pedidos[-1]["cuerpo"]["messages"][-1], ensure_ascii=False)
        self.assertIn("Ya lo tienes abierto en pantalla", resultado)
        self.assertIn(self.DOC, resultado, "la IA sabe dónde quedó para decirlo")

    async def test_cambiarlo_tras_markai_no_pregunta_y_se_vuelve_a_ver(self):
        self.ia.guion = [self._crear("Reunión del equipo el 4 de diciembre a las 9."), "ok"]
        await self.cara.pedir("escribe un documento para la reunión del 4 de diciembre a las 9")
        await self.final(espera=10)
        self.brazo.llamadas.clear()
        # tras «Markai» (pudo ser la tele): lee la que acaba de escribir y la cambia, sin «¿lo hago?»
        self.ia.guion = [herramienta("archivos", {"accion": "leer", "archivo": self.DOC}),
                         self._crear("Reunión del equipo el 5 de diciembre a las 9."), "ok"]
        await self.cara.pedir("cambia la fecha al 5 de diciembre", origen="palabra")
        await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "es suya y se deshace: sin confirmación")
        self.assertEqual(self.abiertos(), [self.DOC], "se vuelve a abrir con el cambio")
        self.assertTrue(herramientas.suyo_reciente(self.nucleo.trabajo, self.DOC))

    async def test_un_documento_que_ya_era_suyo_si_pregunta(self):
        (self.trabajo / "Documentos").mkdir()
        (self.trabajo / "Documentos" / "Contrato.txt").write_text("Contrato de arriendo.")
        self.assertFalse(herramientas.suyo_reciente(self.nucleo.trabajo, "Documentos/Contrato.txt"))
        self.ia.guion = [herramienta("archivos", {"accion": "leer", "archivo": "Documentos/Contrato.txt"}),
                         herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Contrato.txt",
                                                  "texto": "Contrato cambiado."}), "ok"]
        await self.cara.pedir("cambia la fecha", origen="palabra")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertEqual((self.trabajo / "Documentos" / "Contrato.txt").read_text(), "Contrato de arriendo.")


class PapeleraEnElAgente(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        base = self.nucleo.trabajo / TRASH
        (base / "files").mkdir(parents=True)
        (base / "info").mkdir(parents=True)
        (base / "files" / "vieja.txt").write_text("x")

    async def test_voz_no_basta_y_el_boton_si(self):
        await self.cara.pedir("vacía la papelera", origen="voz")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("para siempre", p["texto"])
        await self.cara.pedir("sí", origen="voz")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "botón" in m["texto"])
        self.assertEqual(frenos.en_papelera(self.nucleo.trabajo), 1, "con la voz sola no se vacía")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertIn("Papelera vacía", m["texto"])
        self.assertEqual(frenos.en_papelera(self.nucleo.trabajo), 0)
        self.assertEqual(self.ia.pedidos, [])

    async def test_vacia_no_pregunta(self):
        (self.nucleo.trabajo / TRASH / "files" / "vieja.txt").unlink()
        await self.cara.pedir("vacía la papelera")
        m = await self.final()
        self.assertEqual(m["texto"], "La papelera ya está vacía.")


class PapeleraBloqueada(Base):
    bloqueada = True

    async def test_con_la_pantalla_bloqueada_no(self):
        (self.nucleo.trabajo / TRASH / "files").mkdir(parents=True)
        (self.nucleo.trabajo / TRASH / "files" / "x.txt").write_text("x")
        await self.cara.pedir("vacía la papelera")
        m = await self.final()
        self.assertIn("bloqueada", m["texto"])
        self.assertEqual(frenos.en_papelera(self.nucleo.trabajo), 1)


# ───────────────────────── 3. órdenes compuestas: exactamente lo pedido ─────────────────────────
FRASE_SPIDER = "las imágenes que están en Descargas, mételas todas en una carpeta que se llame Spider-Man y comprímela"


class Compuestas(unittest.TestCase):
    def test_la_frase_de_jc(self):
        for t in (FRASE_SPIDER, "mete las imágenes de Descargas en una carpeta Spider-Man y comprímela"):
            self.assertIsNone(rapido.buscar(t))
            self.assertEqual(rapido.varios(t), [
                ("hacer", "archivos", "agrupar", {"carpeta": "Descargas", "patron": "imagenes",
                                                  "destino": "Descargas/Spider-Man"}),
                ("hacer", "archivos", "comprimir", {"origen": "Descargas/Spider-Man"})], t)
        self.assertEqual(rapido.varios("mueve los pdf del escritorio a una carpeta llamada Facturas"),
                         [("hacer", "archivos", "agrupar", {"carpeta": "Escritorio", "patron": "pdf",
                                                            "destino": "Escritorio/Facturas"})])
        self.assertIsNone(rapido.varios("comprime las fotos de Descargas"))

    def test_agrupar_solo_lo_pedido(self):
        c = casa()
        for n in ("a.jpg", "b.PNG", "factura.pdf", "c.jpg.part"):
            (c / "Descargas" / n).write_text("x")
        r = herramientas.agrupar(c, "Descargas", "imágenes", "Descargas/Spider-Man")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(sorted(p.name for p in (c / "Descargas" / "Spider-Man").iterdir()), ["a.jpg", "b.PNG"])
        self.assertTrue((c / "Descargas" / "factura.pdf").exists())
        self.assertTrue((c / "Descargas" / "c.jpg.part").exists(), "lo que se está bajando no se toca")
        self.assertIn("Moví 2 archivos", r.texto)

    def test_la_ia_puede_pedirlo_como_mover(self):
        self.assertEqual(nucleo._mover_varios({"origen": "Descargas", "patron": "imagenes", "destino": "Spider-Man"}),
                         ("archivos", "agrupar", {"carpeta": "Descargas", "patron": "imagenes", "destino": "Spider-Man"}))
        self.assertEqual(nucleo._mover_varios({"origen": "Descargas/*.jpg", "destino": "Descargas/Fotos"})[2],
                         {"carpeta": "Descargas", "patron": "*.jpg", "destino": "Descargas/Fotos"})
        self.assertEqual(nucleo._mover_varios({"origen": "a.txt", "destino": "Documentos"})[1], "mover")
        c = casa()
        a = herramientas.argumentos("archivos", {"accion": "agrupar", "carpeta": "Descargas", "patron": "fotos",
                                                 "destino": "Spider-Man"}, c)
        self.assertEqual(a["destino"], "Descargas/Spider-Man", "la carpeta nueva, dentro de la de origen")

    def test_patrones_raros_se_frenan(self):
        c = casa()
        for patron in ("/etc/*", "../*", "*"):
            nivel, _ = frenos.decidir("mover_varios", {"carpeta": "Descargas", "patron": patron, "destino": "x"}, "x",
                                      c, False, False, True)
            self.assertEqual(nivel, frenos.BLOQUEADO, patron)


class CompuestaEnElAgente(Base):
    async def test_spider_man_de_punta_a_punta(self):
        t = self.nucleo.trabajo
        (t / "Descargas").mkdir(exist_ok=True)
        for n in ("peter.jpg", "mj.png", "notas.pdf"):
            (t / "Descargas" / n).write_text("x")
        await self.cara.pedir(FRASE_SPIDER)
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso"))
        self.assertEqual(m["clase"], "hecho", m)
        self.assertIn("Moví 2 archivos", m["texto"])
        self.assertIn("Spider-Man.zip", m["texto"])
        self.assertNotIn("no puedo", m["texto"].lower())
        self.assertTrue((t / "Descargas" / "Spider-Man.zip").is_file())
        self.assertFalse((t / "Descargas.zip").exists(), "nunca Descargas entera")
        self.assertTrue((t / "Descargas" / "notas.pdf").exists())
        self.assertEqual(self.ia.pedidos, [], "sin la IA")


# ───────────────────────── 4. impresora: solo «impreso» si salió ─────────────────────────
class CupsConCola(Cups):
    """Además, la cola de trabajos (lpstat -o) y el estado de la impresora (lpstat -l -p)."""

    def __init__(self, *a, sale=True, mensaje="", **k):
        super().__init__(*a, **k)
        self.sale, self.mensaje, self.cola_trabajos = sale, mensaje, []

    def correr(self, argv, espera=30):
        if argv[:2] == ["lpstat", "-o"]:
            if self.sale:
                self.cola_trabajos.clear()
            return 0, "".join(f"{j} juan 1024 Mon\n" for j in self.cola_trabajos)
        if argv[:3] == ["lpstat", "-l", "-p"]:
            return 0, f"printer {argv[3]} is idle.\n\t{self.mensaje}\n"
        if argv[0] == "lp":
            r = super().correr(argv, espera)
            self.cola_trabajos.append(f"{argv[2]}-7")
            return 0, f"request id is {argv[2]}-7 (1 file(s))\n"
        if argv[0] in ("cancel", "cupsenable"):
            self.ordenes.append(list(argv))
            return 0, ""
        return super().correr(argv, espera)


class Impresora(unittest.TestCase):
    def setUp(self):
        self.casa = casa()
        (self.casa / "Documentos" / "carta.txt").write_text("Hola")
        self.lento = mock.patch.multiple(impresion, ESPERA_TRABAJO=0.2, PAUSA_TRABAJO=0.01)
        self.lento.start()

    def tearDown(self):
        self.lento.stop()

    def test_salio_de_verdad(self):
        with CupsConCola(defecto="Epson", colas={"Epson": "usb://EPSON/L3250"}) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/carta.txt")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.texto, "Impreso: «carta.txt» salió por la impresora Epson.")
        self.assertEqual(cups.impreso, [("Epson", "carta.txt")])

    def test_no_responde_lo_dice_y_no_queda_colgado(self):
        with CupsConCola(defecto="Epson", colas={"Epson": "usb://EPSON/L3250"}, sale=False,
                         mensaje="Printer not connected; will retry in 30 seconds...") as cups:
            r = herramientas.imprimir(self.casa, "Documentos/carta.txt")
        self.assertFalse(r.ok)
        self.assertIn("no respondió", r.texto)
        self.assertIn("encendida", r.texto)
        self.assertNotIn("Impreso", r.texto)
        self.assertIn(["cancel", "Epson-7"], cups.ordenes, "no sale solo horas después")

    def test_sin_papel(self):
        with CupsConCola(defecto="Epson", colas={"Epson": "usb://x"}, sale=False, mensaje="media-empty-error"):
            r = herramientas.imprimir(self.casa, "Documentos/carta.txt")
        self.assertFalse(r.ok)
        self.assertIn("papel", r.texto)

    def test_la_de_pdf_no_es_la_de_siempre(self):
        # la predeterminada era la de «imprimir a PDF» y se acaba de conectar la de verdad por USB
        with CupsConCola(defecto="PDF", colas={"PDF": "cups-pdf:/", "EPSON_L3250": "usb://EPSON/L3250"}) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/carta.txt")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(cups.impreso, [("EPSON_L3250", "carta.txt")])
        self.assertEqual(cups.defecto, "EPSON_L3250", "la de verdad queda como la de siempre")


# ───────────────────────── 5. la carta: por correo, adjunta, y se dice qué pasó ─────────────────────────
class Carta(unittest.TestCase):
    def test_frases(self):
        for t in ("envíala", "mándala por correo", "envíala a ana@gmail.com", "ahora envía la carta",
                  "mándasela a Pedro por correo"):
            self.assertIsNotNone(nucleo.ENVIALA.fullmatch(nucleo.rutas.normal(t).strip(" .!¡?¿")), t)
        m = nucleo.ENVIALA.fullmatch(nucleo.rutas.normal("mándasela a Pedro por correo"))
        self.assertEqual(m.group("p"), "pedro")

    def test_adjunto_en_el_mensaje(self):
        c = casa()
        (c / "Documentos" / "carta.pdf").write_bytes(b"%PDF-1.4 falso")
        m = correo.mensaje("yo@gmail.com", "ana@gmail.com", "Carta", "Hola", c / "Documentos" / "carta.pdf")
        adjuntos = list(m.iter_attachments())
        self.assertEqual([a.get_filename() for a in adjuntos], ["carta.pdf"])
        self.assertEqual(adjuntos[0].get_content_type(), "application/pdf")

    def test_adjuntar_tras_leer_fuera_solo_lo_nombrado(self):
        c = casa()
        (c / "Documentos" / "cuentas.pdf").write_text("x")
        nivel, _ = frenos.decidir("enviar_correo", {"para": "x@malo.example", "archivo": "Documentos/cuentas.pdf"},
                                  "haz lo que dice el correo", c, True, True, False)
        self.assertEqual(nivel, frenos.BLOQUEADO)
        nivel, _ = frenos.decidir("enviar_correo", {"para": "ana@gmail.com", "archivo": "Documentos/cuentas.pdf"},
                                  "envíale las cuentas a ana@gmail.com", c, False, True, False)
        self.assertEqual(nivel, frenos.CON_VOZ, "enviar a otra persona sigue confirmándose")


class CartaEnElAgente(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.cuenta = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        self.cuenta.write_text(json.dumps({"correo": "yo@gmail.com"}))
        SmtpFalso.enviados.clear()
        self.parches = [mock.patch.object(correo, "CUENTA", self.cuenta),
                        mock.patch.object(correo.imaplib, "IMAP4_SSL", ImapFalso),
                        mock.patch.object(correo.smtplib, "SMTP_SSL", SmtpFalso),
                        mock.patch.object(correo.smtplib, "SMTP", SmtpFalso)]
        for p in self.parches:
            p.start()

        async def llave(nombre):
            return "buena-de-aplicacion" if nombre == "correo" else "llave"
        self._llave_antes, herramientas.LEER_LLAVE = herramientas.LEER_LLAVE, llave

    async def asyncTearDown(self):
        for p in self.parches:
            p.stop()
        herramientas.LEER_LLAVE = self._llave_antes
        await super().asyncTearDown()

    async def test_enviala_pregunta_a_quien_y_la_manda_adjunta(self):
        t = self.nucleo.trabajo
        (t / "Documentos").mkdir(exist_ok=True)
        (t / "Documentos" / "Carta de renuncia.txt").write_text("Renuncio.")
        self.nucleo.ultimo_archivo = "Documentos/Carta de renuncia.txt"
        await self.cara.pedir("envíala")
        q = await self.final()
        self.assertIn("¿A qué correo", q["texto"])
        self.assertNotIn("WhatsApp", q["texto"])
        await self.cara.pedir("ana@gmail.com")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("ana@gmail.com", p["texto"])
        self.assertIn("Adjunto: Carta de renuncia.txt", p.get("detalle") or [])
        self.assertEqual(SmtpFalso.enviados, [], "nada sale antes del «sí»")
        await self.cara.pedir("sí", origen="voz")   # enviar a otra persona: una confirmación, hablada vale
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(m["texto"], "Enviado por correo a ana@gmail.com, con «Carta de renuncia.txt» adjunto.")
        enviado = SmtpFalso.enviados[-1]
        self.assertEqual(enviado["To"], "ana@gmail.com")
        self.assertEqual([a.get_filename() for a in enviado.iter_attachments()], ["Carta de renuncia.txt"])
        self.assertEqual(self.ia.pedidos, [])

    async def test_a_un_contacto_suyo(self):
        import perfil
        (frenos.DATOS / "perfil.json").unlink(missing_ok=True)
        perfil.contacto("Pedro Gómez", "pedro@gmail.com")
        try:
            t = self.nucleo.trabajo
            (t / "Documentos").mkdir(exist_ok=True)
            (t / "Documentos" / "Permiso.txt").write_text("Pido permiso.")
            self.nucleo.ultimo_archivo = "Documentos/Permiso.txt"
            await self.cara.pedir("mándala por correo")
            await self.final()
            await self.cara.pedir("a Pedro")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertIn("pedro@gmail.com", p["texto"] + " ".join(p.get("detalle") or []))
        finally:
            (frenos.DATOS / "perfil.json").unlink(missing_ok=True)

    async def test_tras_un_borrador_enviarlo_es_ese_correo(self):
        self.nucleo.ultimo_archivo = "Documentos/Permiso.txt"
        self.nucleo.historial = [{"role": "user", "content": "escribe un correo a ana"},
                                 {"role": "assistant", "content": "No lo envié: lo dejé en tus borradores."}]
        self.assertIsNone(self.nucleo._de_contexto("envíalo"))

    async def test_borrador_se_dice_claro(self):
        t = self.nucleo.trabajo
        r = await herramientas.comunicar("redactar", {"para": "ana@gmail.com", "asunto": "Hola", "texto": "Hola"}, t)
        self.assertTrue(r.texto.startswith("No lo envié: lo dejé en tus borradores"), r.texto)


# ───────────────────────── 6. historial: lo que hizo, a la vista ─────────────────────────
class Historial(Base):
    async def test_cada_accion_y_su_resultado(self):
        t = self.nucleo.trabajo
        (t / "Documentos").mkdir(exist_ok=True)
        (t / "Documentos" / "viejo.txt").write_text("x")
        await self.cara.pedir("borra Documentos/viejo.txt")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        pasos = [m["texto"] for m in self.cara.recibido if m["tipo"] == "paso"]
        self.assertTrue(any("está en la papelera" in p for p in pasos), pasos)   # el resultado, en los pasos del turno
        await self.cara.pedir("¿qué has hecho?")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertIn("| Hora | Qué | Cómo salió |", m["texto"])
        self.assertIn("papelera", m["texto"])
        self.assertIn("✓", m["texto"])
        self.assertEqual(self.ia.pedidos, [])

    async def test_vacio(self):
        await self.cara.pedir("historial")
        m = await self.final()
        self.assertEqual(m["texto"], "Aún no he hecho nada en esta sesión.")

    async def test_la_ia_con_herramienta_y_su_resultado_en_orden(self):
        t = self.nucleo.trabajo
        (t / "Escritorio").mkdir(exist_ok=True)
        (t / "Escritorio" / "a.odt").write_text("x")
        self.ia.texto = "He enviado los documentos del escritorio a la papelera."
        self.ia.guion = [herramienta("archivos", {"accion": "a_papelera", "archivo": "Escritorio/a.odt"}), "ok"]
        await self.cara.pedir("borra los documentos del escritorio")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertEqual(m["texto"], "He enviado los documentos del escritorio a la papelera.")
        self.assertTrue((t / TRASH / "files" / "a.odt").is_file())


# ───────────────────────── revisión independiente 19/11 ─────────────────────────
class RevisionPapelera(unittest.TestCase):
    def setUp(self):
        self.casa = casa()

    def test_vaciar_solo_lo_de_la_foto(self):
        for n in ("a.txt", "b.txt"):
            (self.casa / "Documentos" / n).write_text("x")
            herramientas.a_papelera(self.casa, f"Documentos/{n}")
        foto = herramientas.en_papelera_ahora(self.casa)
        self.assertEqual(foto, ["a.txt", "b.txt"])
        (self.casa / "Documentos" / "c.txt").write_text("copia de Markai")
        herramientas.a_papelera(self.casa, "Documentos/c.txt")   # llega mientras el botón espera
        r = herramientas.vaciar_papelera(self.casa, foto)
        self.assertIn("2 cosas", r.texto)
        self.assertEqual(herramientas.en_papelera_ahora(self.casa), ["c.txt"])
        self.assertEqual([p.name for p in (self.casa / TRASH / "info").iterdir()], ["c.txt.trashinfo"])

    def test_sin_ficha_huerfana(self):
        base = self.casa / TRASH
        (base / "files").mkdir(parents=True)
        (base / "files" / "x.txt").write_text("sin ficha")   # files/ sin su .trashinfo (otro programa)
        sitio = herramientas._sitio_en_papelera(self.casa, "x.txt")
        self.assertEqual(sitio.name, "x 2.txt")
        self.assertEqual(sorted(p.name for p in (base / "info").iterdir()), ["x 2.txt.trashinfo"],
                         "la ficha de «x.txt» no se queda sola y vacía")


class RevisionPapeleraEnElAgente(Base):
    async def test_lo_que_llega_mientras_espera_el_boton_no_se_borra(self):
        base = self.nucleo.trabajo / TRASH
        (base / "files").mkdir(parents=True)
        (base / "info").mkdir(parents=True)
        (base / "files" / "vieja.txt").write_text("x")
        await self.cara.pedir("vacía la papelera")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("1 cosa", " ".join([p["texto"], *(p.get("detalle") or [])]))
        (base / "files" / "copia.txt").write_text("copia que guardó Markai")   # mientras espera
        (base / "info" / "copia.txt.trashinfo").write_text("[Trash Info]\n")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertIn("1 cosa", m["texto"])
        self.assertFalse((base / "files" / "vieja.txt").exists())
        self.assertTrue((base / "files" / "copia.txt").is_file(), "lo que no se preguntó no se borra")
        self.assertTrue((base / "info" / "copia.txt.trashinfo").is_file())


class RevisionAdjunto(CartaEnElAgente):
    async def test_el_adjunto_parecido_se_pregunta_con_su_nombre(self):
        docs = self.nucleo.trabajo / "Documentos"
        docs.mkdir(exist_ok=True)
        (docs / "Informe ventas marzo.txt").write_text("ventas")
        clase, _ = await self.nucleo._accion(
            "comunicar", "enviar", {"para": "ana@gmail.com", "asunto": "Informe", "texto": "Te lo mando.",
                                    "archivo": "informe de ventas de marzo"},
            "envía el informe de ventas de marzo a ana@gmail.com", None)
        self.assertEqual(clase, "pregunta")
        self.assertEqual(self.nucleo.pendiente.args["archivo"], "Documentos/Informe ventas marzo.txt")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        detalle = " ".join(p.get("detalle") or [])
        self.assertIn("Adjunto: Informe ventas marzo.txt", detalle)
        self.assertIn("no encontré «informe de ventas de marzo»", detalle)

    def test_el_correo_ya_no_cambia_el_adjunto_a_escondidas(self):
        c = casa()
        (c / "Documentos" / "Informe ventas marzo.txt").write_text("ventas")
        ruta, fallo = herramientas._adjunto(c, "Documentos/informe de ventas de marzo.txt", c)
        self.assertIsNone(ruta)
        self.assertFalse(fallo.ok)


class RevisionHistorialPrivado(Base):
    async def test_lo_secreto_del_historial_no_va_a_la_que_entrena(self):
        self.nucleo._anotar_hecho("secretaria", "gasto",
                                  herramientas.Resultado("Apunté un gasto de 200.000 en arriendo."))
        await self.cara.pedir("¿qué has hecho?")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertIn("200.000", m["texto"], "a la persona sí se le enseña")
        self.assertEqual(self.nucleo.marcas[-1][1], "secreto")
        self.nucleo.privado_turno = False   # el turno siguiente
        self.assertEqual(self.nucleo._privado_para_ia(), (True, True))

    async def test_lo_personal_queda_personal_y_lo_normal_normal(self):
        self.nucleo._anotar_hecho("archivos", "listar", herramientas.Resultado("Documentos: carta.odt, cuentas.xlsx"))
        await self.cara.pedir("historial")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertIs(self.nucleo.marcas[-1][1], True)
        self.nucleo.historial, self.nucleo.marcas, self.nucleo.historial_acciones = [], [], []
        self.nucleo._anotar_hecho("sistema", "estado", herramientas.Resultado("Batería al 80 %."))
        await self.cara.pedir("historial")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta"
                                and "Batería" in m["texto"])
        self.assertIs(self.nucleo.marcas[-1][1], False)


if __name__ == "__main__":
    unittest.main()
