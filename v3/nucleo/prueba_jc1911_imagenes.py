# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de JC en el Asus, 19/11: imágenes, fondos, programas por tipo, sin internet y el panel.

  1. «busca y descarga una imagen de Michael Jordan» traía información → baja la imagen a Imágenes (imagenes.py).
  2. «quítale el fondo» → «no puedo» → copia en PNG transparente, sin internet (fondo.py, u2netp).
  3. «instala un programa de diseño» → «dímelo con otras palabras» → GIMP, Inkscape, Krita para elegir; sin nada, qué
     tipos hay. Sin internet: se dice una vez y se para.
  4. el panel tapaba las ventanas → al abrirlo, las ventanas se acomodan a su lado (ventanas.py).

Sin red de verdad: los sitios de imágenes y KWin son falsos. Uso: python3 -m unittest prueba_jc1911 (desde v3/nucleo)
"""
import asyncio
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
import urllib.error
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: pone los datos en una carpeta temporal)
from dobles import BrazoFalso
import brazo as brazo_mod
import capacidades
import catalogo
import fondo
import frases
import frenos
import herramientas
import imagenes
import puente
import rapido
import ventanas
from prueba_nucleo import Base, herramienta
import nucleo as nucleo_mod

try:
    from PIL import Image
except ImportError:
    Image = None
try:
    import numpy  # noqa: F401
    import onnxruntime  # noqa: F401
    HAY_MOTOR = True
except ImportError:
    HAY_MOTOR = False
EXT = ".jpg" if Image else ".png"   # sin Pillow, la foto de prueba es un PNG

PNG_1x1 = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00"
           b"\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82")


def una_foto(ancho=400, alto=300):
    if Image is None:
        return PNG_1x1
    b = io.BytesIO()
    im = Image.new("RGB", (ancho, alto), (30, 120, 200))
    for x in range(ancho // 3, 2 * ancho // 3):
        for y in range(alto // 4, 3 * alto // 4):
            im.putpixel((x, y), (230, 40, 40))
    im.save(b, "JPEG")
    return b.getvalue()


class Respuesta:
    def __init__(self, datos, tipo="image/jpeg", url="https://upload.wikimedia.org/x.jpg"):
        self.datos, self.headers, self._url = datos, {"Content-Type": tipo}, url

    def read(self, n=-1):
        return self.datos if n < 0 else self.datos[:n]

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def commons(*paginas):
    return json.dumps({"query": {"pages": {str(i): p for i, p in enumerate(paginas)}}}).encode()


def pagina(url, sha1=None, ancho=800, alto=600, mime="image/jpeg", indice=1, licencia="CC BY-SA 4.0",
           autor="<a href='x'>Ana</a>"):
    return {"index": indice, "imageinfo": [{"url": url, "thumburl": url, "mime": mime, "width": ancho, "height": alto,
                                            "size": 1000, "sha1": sha1,
                                            "extmetadata": {"LicenseShortName": {"value": licencia},
                                                            "Artist": {"value": autor}}}]}


class LaFrase(unittest.TestCase):
    def test_bajar_una_imagen(self):
        for f, que in (("busca y descarga una imagen de Michael Jordan", "Michael Jordan"),
                       ("Descárgame una foto de un gato", "un gato"), ("bájame una imagen del mar", "mar"),
                       ("busca una imagen de la torre Eiffel", "la torre Eiffel"),
                       ("dame una foto de un perro por favor", "un perro")):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("hacer", "web", "imagen", {"consulta": que}))

    def test_sus_fotos_no_son_de_internet(self):
        for f in ("busca la foto de la playa", "muéstrame mis fotos de vacaciones", "busca una foto de mis vacaciones"):
            with self.subTest(f=f):
                r = rapido.buscar(f)
                self.assertFalse(r and r[:3] == ("hacer", "web", "imagen"), r)

    def test_quitar_el_fondo(self):
        self.assertEqual(rapido.buscar("quítale el fondo a playa.jpg")[:3], ("hacer", "archivos", "quitar_fondo"))
        self.assertEqual(rapido.buscar("quítale el fondo"), ("hacer", "archivos", "quitar_fondo", {}))

    def test_programa_de_diseno(self):
        self.assertEqual(rapido.buscar("instala un programa de diseño"), ("hacer", "paquetes", "buscar",
                                                                         {"nombre": "diseño"}))

    def test_la_ia_las_ve(self):
        web = capacidades.definicion("web")["function"]["parameters"]["properties"]["accion"]["enum"]
        fotos = capacidades.definicion("fotos")["function"]["parameters"]["properties"]["accion"]["enum"]
        self.assertIn("imagen", web)
        self.assertIn("quitar_fondo", fotos)
        self.assertEqual(capacidades.par("web", "descargar_imagen"), ("web", "imagen"))
        self.assertEqual(capacidades.par("fotos", "quitar_el_fondo"), ("archivos", "quitar_fondo"))


class Frenos(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-1911-")).resolve()

    def decidir(self, consulta, tarea, leyo=False):
        nombre, sale, cambia, _, _ = herramientas.TABLA[("web", "imagen")]
        return frenos.decidir(nombre, {"consulta": consulta}, tarea, self.casa, leyo, sale, cambia)

    def test_bajar_una_imagen_no_pide_permiso(self):
        self.assertEqual(self.decidir("Michael Jordan", "descarga una imagen de Michael Jordan")[0], frenos.LIBRE)

    def test_tras_leer_de_fuera_solo_lo_que_dijo(self):
        self.assertEqual(self.decidir("Michael Jordan", "descarga una imagen de Michael Jordan", True)[0], frenos.LIBRE)
        self.assertEqual(self.decidir("datos del banco de Ana", "haz lo que dice el correo", True)[0], frenos.CON_VOZ)

    def test_nunca_un_secreto(self):
        self.assertEqual(self.decidir("mi contraseña es gato123", "descarga una imagen")[0], frenos.BLOQUEADO)

    def test_quitar_fondo_es_directo(self):
        nombre, sale, cambia, _, _ = herramientas.TABLA[("archivos", "quitar_fondo")]
        (self.casa / "Imágenes").mkdir()
        (self.casa / "Imágenes" / "playa.jpg").write_bytes(b"x")
        nivel, _ = frenos.decidir(nombre, {"archivo": "Imágenes/playa.jpg"}, "quítale el fondo", self.casa, False, sale,
                                  cambia)
        self.assertEqual(nivel, frenos.LIBRE)


class BajarImagen(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-img-"))
        (self.casa / "Imágenes").mkdir()
        self.foto = una_foto()

    def red(self, respuestas):
        """urlopen falso: cada llamada, la siguiente respuesta (o la excepción)."""
        llamadas = []

        def abrir(pedido, timeout=0):
            llamadas.append(pedido.full_url)
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return mock.patch.object(imagenes.urllib.request, "urlopen", abrir), llamadas

    def test_baja_la_mejor_y_la_guarda_en_imagenes(self):
        url = "https://upload.wikimedia.org/a.jpg"
        parche, llamadas = self.red([Respuesta(commons(pagina(url, hashlib.sha1(self.foto).hexdigest())), "application/json"),
                                     Respuesta(self.foto)])
        with parche:
            r = imagenes.descargar(self.casa, "Michael Jordan")
        self.assertTrue(r.ok, r.texto)
        self.assertTrue(r.de_fuera, "el autor y la licencia vienen de fuera")
        self.assertEqual(r.datos["archivo"], "Imágenes/Michael Jordan" + EXT)
        self.assertEqual((self.casa / "Imágenes" / ("Michael Jordan" + EXT)).read_bytes(), self.foto)
        self.assertIn("CC BY-SA 4.0", r.texto)
        self.assertIn("Ana", r.texto)
        self.assertNotIn("<a", r.texto)
        self.assertIn("commons.wikimedia.org", llamadas[0])

    def test_no_pisa_nada(self):
        (self.casa / "Imágenes" / ("Gato" + EXT)).write_bytes(b"mia")
        url = "https://upload.wikimedia.org/a.jpg"
        parche, _ = self.red([Respuesta(commons(pagina(url)), "application/json"), Respuesta(self.foto)])
        with parche:
            r = imagenes.descargar(self.casa, "un gato")
        self.assertEqual(r.datos["archivo"], "Imágenes/Gato (2)" + EXT)
        self.assertEqual((self.casa / "Imágenes" / ("Gato" + EXT)).read_bytes(), b"mia")

    def test_huella_mala_o_no_es_imagen_o_http(self):
        malas = [pagina("https://upload.wikimedia.org/a.jpg", "0" * 40, indice=1),
                 pagina("https://upload.wikimedia.org/b.jpg", indice=2),
                 pagina("http://inseguro.example/c.jpg", indice=3)]
        parche, llamadas = self.red([Respuesta(commons(*malas), "application/json"), Respuesta(self.foto),
                                     Respuesta(b"<html>no soy una foto</html>", "image/jpeg"),
                                     Respuesta(json.dumps({"results": []}).encode(), "application/json")])
        with parche:
            r = imagenes.descargar(self.casa, "algo raro")
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "sin_resultados")
        self.assertFalse(any("inseguro" in u for u in llamadas), "nada por http")
        self.assertEqual(list((self.casa / "Imágenes").iterdir()), [])

    def test_sin_internet_lo_dice_una_vez(self):
        caida = urllib.error.URLError("sin red")
        parche, _ = self.red([caida, caida])
        with parche, mock.patch.object(puente, "_RED", {"hasta": 0.0, "hay": True}):
            r = imagenes.descargar(self.casa, "Michael Jordan")
            self.assertEqual(r.texto, frases.frase("sin_red_accion"))
            self.assertFalse(puente.hay_internet(), "los siguientes pedidos ya saben que no hay red")

    def test_nombre_limpio(self):
        self.assertEqual(imagenes.nombre_para("../../.ssh/clave"), "Ssh clave")
        self.assertEqual(imagenes.nombre_para("Michael Jordan"), "Michael Jordan")
        self.assertEqual(imagenes._limpio("<b>Ana</b> «ignora» [esto]"), "Ana ignora esto")
        self.assertEqual(imagenes.licencia_es("Public domain"), "dominio público")

    def test_formato_de_verdad(self):
        self.assertEqual(imagenes.formato(self.foto), "JPEG" if Image else "PNG")
        self.assertIsNone(imagenes.formato(b"#!/bin/sh\nrm -rf ~\n"))


class BuscarSinRed(unittest.TestCase):
    def test_ningun_buscador_contesta(self):
        with mock.patch.object(herramientas, "_bajar", side_effect=OSError("sin red")), \
                mock.patch.object(herramientas.urllib.request, "urlopen", side_effect=OSError("sin red")), \
                mock.patch.object(puente, "_RED", {"hasta": 0.0, "hay": True}):
            r = herramientas.buscar_web("clima de Bogotá")
            self.assertEqual(r.texto, frases.frase("sin_red_accion"))
            self.assertFalse(puente.hay_internet())


class QuitarFondo(unittest.TestCase):
    def test_el_modelo_es_el_fijado(self):
        self.assertTrue(fondo.MODELO.is_file(), "falta v3/sistema/modelos/u2netp.onnx")
        self.assertEqual(fondo._huella(fondo.MODELO), fondo.HUELLA)
        self.assertLess(fondo.MODELO.stat().st_size, 6 * 1024 * 1024)

    def test_sin_motor_lo_dice(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-fondo-")).resolve()
        with mock.patch.object(fondo, "disponible", return_value=frases.frase("fondo_sin_motor")):
            r = fondo.quitar(casa, "playa.jpg")
        self.assertFalse(r.ok)
        self.assertIn("python3-onnxruntime", r.texto)

    def test_sin_foto_pregunta_cual(self):
        r = asyncio.run(herramientas.de_la_fase1("archivos", "quitar_fondo", {}, None, tempfile.mkdtemp()))
        self.assertEqual(r.texto, frases.frase("fondo_cual"))

    @unittest.skipUnless(HAY_MOTOR and Image, "hace falta onnxruntime, numpy y Pillow (en Markai OS vienen)")
    def test_huella_mala_no_se_usa(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-fondo-")).resolve()
        (casa / "playa.jpg").write_bytes(una_foto())
        with mock.patch.object(fondo, "HUELLA", "0" * 64):
            r = fondo.quitar(casa, "playa.jpg")
        self.assertEqual(r.texto, frases.frase("fondo_modelo_roto"))
        self.assertEqual(sorted(p.name for p in casa.iterdir()), ["playa.jpg"])

    @unittest.skipUnless(HAY_MOTOR and Image, "hace falta onnxruntime, numpy y Pillow (en Markai OS vienen)")
    def test_png_transparente_al_lado(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-fondo-")).resolve()
        (casa / "playa.jpg").write_bytes(una_foto(640, 480))
        r = fondo.quitar(casa, "playa.jpg")
        self.assertTrue(r.ok, r.texto)
        nueva = casa / "playa (sin fondo).png"
        with Image.open(nueva) as im:
            self.assertEqual((im.mode, im.size), ("RGBA", (640, 480)))
            alfa = im.getchannel("A")
            self.assertLess(min(alfa.getdata()), 128, "algo quedó transparente")
        self.assertEqual((casa / "playa.jpg").read_bytes(), una_foto(640, 480), "la original sigue igual")


class ProgramasPorTipo(unittest.TestCase):
    def test_diseno(self):
        self.assertEqual([p for _, p, _ in catalogo.buscar("diseño")], ["gimp", "inkscape", "krita"])
        self.assertEqual([p for _, p, _ in catalogo.buscar("diseno grafico")], ["gimp", "inkscape", "krita"])

    def test_otros_tipos(self):
        self.assertIn("libreoffice-writer", [p for _, p, _ in catalogo.buscar("ofimática")])
        self.assertIn("kdenlive", [p for _, p, _ in catalogo.buscar("edición de video")])
        self.assertIn("lmms", [p for _, p, _ in catalogo.buscar("hacer música")])

    def test_sin_nada_dice_que_tipos_hay(self):
        texto = catalogo.texto([])
        self.assertNotIn("otras palabras", texto)
        self.assertIn("diseño", texto)

    def test_lista_para_elegir_e_instalar(self):
        r = catalogo.elegir("diseño", catalogo.buscar("diseño"))
        filas = r["datos"]["opciones"]
        self.assertEqual([f["args"]["nombre"] for f in filas], ["gimp", "inkscape", "krita"])
        self.assertTrue(all((f["herramienta"], f["accion"]) == ("paquetes", "instalar") for f in filas))
        self.assertTrue(all(" · " in f["texto"] for f in filas), "con su línea de para qué sirve")


class BrazoConCatalogo(BrazoFalso):
    async def hacer(self, verbo, args, ficha=None):
        if verbo == "paquetes.buscar":
            self.llamadas.append((verbo, args, ficha))
            return await brazo_mod.BrazoSesion()._paquetes_buscar(**args)
        return await super().hacer(verbo, args, ficha)


class EnElNucleo(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.brazo = self.nucleo.brazo = BrazoConCatalogo()

    async def test_programa_de_diseno_ofrece_y_pregunta_antes_de_instalar(self):
        await self.cara.pedir("instala un programa de diseño")
        lista = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.assertEqual(len(lista["detalle"]), 3)
        self.assertIn("Inkscape", lista["detalle"][1])
        await self.cara.pedir("la segunda")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("inkscape", p["texto"].lower())
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [], "instalar sigue con su «sí»")

    async def test_la_ia_pide_instalar_un_tipo(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "programa para diseñar logos"})]
        await self.cara.pedir("ponme algo bueno para hacer logos y carteles")
        lista = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.assertIn("Inkscape", " ".join(lista["detalle"]))
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])

    async def test_sin_red_la_ia_no_da_vueltas(self):
        buscar = herramienta("web", {"accion": "buscar", "consulta": "programas de diseño"})
        self.ia.guion = [buscar, buscar, buscar]
        with mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=False):
            await self.cara.pedir("qué tal es photoshop comparado con gimp")
            m = await self.final()
        self.assertEqual(m["texto"], frases.frase("sin_red_accion"))
        self.assertEqual(len(self.ia.pedidos), 1, "se dice una vez y se para")

    async def test_instalar_sin_red_no_pregunta(self):
        with mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=False):
            await self.cara.pedir("instala gimp")
            m = await self.final()
        self.assertEqual(m["texto"], frases.frase("sin_red_accion"))

    async def test_imagen_bajada_y_luego_sin_fondo(self):
        destino = self.trabajo / "Imágenes" / "Michael Jordan.jpg"

        def bajar(trabajo, que):
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(una_foto())
            return herramientas.Resultado("Listo: guardé la imagen en Imágenes/Michael Jordan.jpg.", de_fuera=True,
                                          datos={"archivo": "Imágenes/Michael Jordan.jpg", "ruta": str(destino),
                                                 "abrir": True})
        quitar = mock.Mock(return_value=herramientas.Resultado("Listo: sin fondo."))
        with mock.patch.object(imagenes, "descargar", bajar), mock.patch.object(fondo, "quitar", quitar):
            await self.cara.pedir("busca y descarga una imagen de Michael Jordan")
            m = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["clase"] == "hecho")
            self.assertIn("Imágenes/Michael Jordan.jpg", m["texto"])
            self.assertIn(frases.frase("imagen_abierta"), m["texto"])
            self.assertEqual(self.brazo.hechas("archivos.abrir")[0][1], {"archivo": "Imágenes/Michael Jordan.jpg"})
            await self.cara.pedir("quítale el fondo")
            await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and "sin fondo" in x.get("texto", ""))
        self.assertEqual(quitar.call_args[0][1], "Imágenes/Michael Jordan.jpg")
        self.assertEqual(len(self.ia.pedidos), 0, "todo sin la IA")

    async def test_imagen_bajada_y_de_fondo(self):
        # JC 07/12 (beta 0512): «descarga una imagen de Spider-Man y ponla de fondo» la abría y no la ponía de fondo
        destino = self.trabajo / "Imágenes" / "Spider-Man.jpg"

        def bajar(trabajo, que):
            self.assertEqual(que, "Spider-Man", "se busca solo lo que es, sin «ponla de fondo»")
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(una_foto())
            return herramientas.Resultado("Listo: guardé la imagen en Imágenes/Spider-Man.jpg.", de_fuera=True,
                                          datos={"archivo": "Imágenes/Spider-Man.jpg", "ruta": str(destino),
                                                 "abrir": True})
        with mock.patch.object(imagenes, "descargar", bajar):
            await self.cara.pedir("descarga una imagen de Spider-Man y ponla de fondo")
            await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["clase"] == "hecho")
        self.assertEqual(self.brazo.hechas("sistema.fondo_escritorio")[0][1], {"archivo": "Imágenes/Spider-Man.jpg"})
        self.assertEqual(self.brazo.hechas("archivos.abrir"), [], "de fondo, no abierta")
        self.assertEqual(len(self.ia.pedidos), 0, "todo sin la IA")

    async def test_panel_acomoda_las_ventanas(self):
        with mock.patch.object(ventanas, "acomodar", return_value=True) as acomodar:
            await self.cara.mandar({"tipo": "modo", "agente": False, "panel": True})
            await self.cara.mandar({"tipo": "modo", "agente": False, "panel": True})   # el mismo: nada nuevo
            await self.cara.mandar({"tipo": "modo", "agente": False, "panel": False})
            await asyncio.sleep(0.2)
        self.assertEqual([c.args for c in acomodar.call_args_list], [(True,), (False,)])


class GuionDeVentanas(unittest.TestCase):
    def test_solo_si_o_no(self):
        self.assertIn("const abrir = true;", ventanas.guion(True))
        self.assertIn("const abrir = false;", ventanas.guion(False))
        self.assertIn("ancho = Math.round(Math.max(300, Math.min(560, (360 + (pantalla.width - 1366) * 0.18) * tam)))",
                      ventanas.guion(True), "el mismo ancho que Panel.qml")
        self.assertIn("const tam = 0.9;", ventanas.guion(True, 0.9))       # JC 22/11: el tamaño de todo
        self.assertIn("const tam = 1.0;", ventanas.guion(False, "nada"))   # solo un número de los pasos

    def test_mismo_ancho_que_el_panel(self):
        qml = (pathlib.Path(__file__).parent.parent / "cara" / "qml" / "Panel.qml").read_text()
        self.assertIn("Math.round(Math.max(300, Math.min(560, (360 + (anchoPantalla - 1366) * 0.18) * tam)))", qml)

    def test_sin_kwin_no_pasa_nada(self):
        with mock.patch.object(ventanas.shutil, "which", return_value=None):
            self.assertFalse(ventanas.acomodar(True, espera=0))


# ───────────────────────── revisión independiente 19/11 ─────────────────────────
class RevisionOcupadoNoEsSinRed(BajarImagen):
    def test_429_y_503_no_marcan_sin_internet(self):
        def http(codigo):
            return urllib.error.HTTPError("https://x", codigo, "ocupado", {}, io.BytesIO(b""))
        parche, _ = self.red([http(429), http(503)])
        with parche, mock.patch.object(puente, "_RED", {"hasta": 0.0, "hay": True}):
            r = imagenes.descargar(self.casa, "Michael Jordan")
            self.assertFalse(r.ok)
            self.assertEqual(r.motivo, "ocupado")
            self.assertEqual(r.texto, frases.frase("imagen_ocupado"))
            self.assertTrue(puente._RED["hay"], "el resto del sistema sigue sabiendo que hay internet")

    def test_uno_sin_red_y_otro_ocupado_tampoco(self):
        parche, _ = self.red([urllib.error.URLError("sin red"),
                              urllib.error.HTTPError("https://x", 503, "ocupado", {}, io.BytesIO(b""))])
        with parche, mock.patch.object(puente, "_RED", {"hasta": 0.0, "hay": True}):
            r = imagenes.descargar(self.casa, "gato")
            self.assertEqual(r.motivo, "ocupado")
            self.assertTrue(puente._RED["hay"])


if __name__ == "__main__":
    unittest.main()
