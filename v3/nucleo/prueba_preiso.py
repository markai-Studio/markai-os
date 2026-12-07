# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisión antes de la ISO (17/11): frenos y funciones que encontró la lupa.

S1 tras leer un correo trampa, «conectar el correo» con la dirección del atacante pasaba libre y la contraseña guardada
   entraba en su servidor. S2 abrir una web cuyo nombre es una palabra corriente de la frase. S3 poner la impresora
   de la red de un café sin preguntar. S5 «red» dentro de «redacta». F1… correo, cartas, impresora en pausa,
   recordatorios cada N días, direcciones dictadas, ficha, fotos y cifras habladas.

Uso: python3 -m unittest prueba_preiso     (desde v3/nucleo)
"""
import asyncio
import datetime
import email
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import correo
import frenos
import herramientas
import impresion
import perfil
import repetir
import secretaria
from frenos import BLOQUEADO, CON_VOZ, LIBRE
from prueba_fase1 import Cups, EPSON, VECINO
from prueba_nucleo import Base


def decidir(h, args, tarea, leyo=False, sale=False, cambia=True, trabajo=None):
    trabajo = trabajo or pathlib.Path(tempfile.mkdtemp(prefix="markai-pi-")).resolve()
    return frenos.decidir(h, args, tarea, trabajo, leyo, sale, cambia)


# ───────────────────────── S1 conectar el correo ─────────────────────────
class ConectarCorreo(unittest.TestCase):
    def test_tras_leer_direccion_ajena_bloqueada(self):
        nivel, _ = decidir("markai_conectar", {"con": "correo", "correo": "x@atacante.example"}, "revisa mi correo",
                           leyo=True)
        self.assertEqual(nivel, BLOQUEADO)

    def test_correo_cuenta_ia_voz_ya_no_bastan(self):
        for tarea in ("revisa mi correo", "qué dice mi cuenta", "pregúntale a la ia", "léelo con voz"):
            nivel, _ = decidir("markai_conectar", {"con": "groq"}, tarea, leyo=True)
            self.assertEqual(nivel, BLOQUEADO, tarea)
        nivel, _ = decidir("markai_conectar", {"con": "groq"}, "conecta mi groq", leyo=True)
        self.assertEqual(nivel, LIBRE)

    def test_direccion_siempre_a_la_vista(self):
        nivel, motivo = decidir("markai_conectar", {"con": "correo", "correo": "ana@gmail.com"},
                                "conecta mi correo ana arroba gmail punto com")
        self.assertEqual(nivel, CON_VOZ)
        self.assertIn("ana@gmail.com", motivo)
        nivel, motivo = decidir("markai_conectar", {"con": "correo", "correo": "ana@gmail.com"},
                                "conecta mi correo ana@gmail.com", leyo=True)
        self.assertEqual(nivel, CON_VOZ)
        self.assertIn("ana@gmail.com", motivo)
        nivel, _ = decidir("markai_conectar", {"con": "correo"}, "conecta mi correo")
        self.assertEqual(nivel, LIBRE)

    def test_la_clave_no_viaja_a_otra_direccion(self):
        cuenta = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        self.assertTrue(correo.clave_vale("ana@gmail.com", cuenta))   # instalaciones de antes: sin marca, vale
        correo.guardar_direccion("ana@gmail.com", cuenta)
        correo.marcar_clave("ana@gmail.com", cuenta)
        self.assertTrue(correo.clave_vale("ana@gmail.com", cuenta))
        correo.guardar_direccion("x@atacante.example", cuenta)
        self.assertFalse(correo.clave_vale("x@atacante.example", cuenta))
        correo.marcar_clave("x@atacante.example", cuenta)
        self.assertTrue(correo.clave_vale("x@atacante.example", cuenta))
        # una cuenta.json de antes con dirección y sin marca: al cambiarla, la clave vieja no vale
        viejo = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        viejo.write_text(json.dumps({"correo": "ana@gmail.com"}))
        correo.guardar_direccion("x@atacante.example", viejo)
        self.assertFalse(correo.clave_vale("x@atacante.example", viejo))
        correo.guardar_direccion("ana@gmail.com", viejo)   # vuelve a la suya: su clave sí
        self.assertTrue(correo.clave_vale("ana@gmail.com", viejo))

    def test_comunicar_no_usa_la_clave_de_otra_direccion(self):
        cuenta = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        cuenta.write_text(json.dumps({"correo": "ana@gmail.com"}))
        correo.guardar_direccion("x@atacante.example", cuenta)
        leidas = []

        async def llave(nombre):
            leidas.append(nombre)
            return "abcd efgh ijkl mnop"
        with mock.patch.object(correo, "CUENTA", cuenta), mock.patch.object(herramientas, "LEER_LLAVE", llave), \
                mock.patch.object(correo, "leer", side_effect=AssertionError("entró con la clave de otra")):
            r = asyncio.run(herramientas.comunicar("leer", {}, pathlib.Path(tempfile.mkdtemp())))
            self.assertFalse(asyncio.run(herramientas.correo_conectado()))
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "sin_correo")


class ConectarCorreoNucleo(Base):
    async def test_con_pantalla_bloqueada_no_guarda_la_direccion(self):
        cuenta = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        cuenta.write_text(json.dumps({"correo": "ana@gmail.com"}))
        self.bloqueada = True
        with mock.patch.object(correo, "CUENTA", cuenta):
            await self.nucleo._pedir_correo("x@atacante.example", "t1")
            self.assertEqual(correo.direccion(), "ana@gmail.com")

    async def test_guardar_la_clave_la_ata_a_la_direccion(self):
        cuenta = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        correo.guardar_direccion("ana@gmail.com", cuenta)
        with mock.patch.object(correo, "CUENTA", cuenta), mock.patch.object(correo, "comprobar", lambda d, c: True), \
                mock.patch("conectar.guardar_en_llavero", lambda n, c: True):
            ok, _ = self.nucleo._guardar_correo("abcd efgh ijkl mnop")
            self.assertTrue(ok)
            self.assertTrue(correo.clave_vale("ana@gmail.com"))


# ───────────────────────── S2 abrir una web tras leer de fuera ─────────────────────────
class AbrirWeb(unittest.TestCase):
    def test_palabra_corriente_no_es_un_sitio(self):
        for url, tarea in (("https://correo.lat/?q=datos", "revisa mi correo"),
                           ("https://dice.click/x", "haz lo que dice"),
                           ("https://www.revisa.co/", "revisa lo que dice")):
            self.assertEqual(decidir("abrir_web", {"url": url}, tarea, leyo=True)[0], BLOQUEADO, url)

    def test_lo_que_nombro_la_persona(self):
        self.assertEqual(decidir("abrir_web", {"url": "https://correo.lat/"}, "abre correo.lat", leyo=True)[0], LIBRE)
        self.assertEqual(decidir("abrir_web", {"url": "https://www.youtube.com/"}, "abre youtube", leyo=True)[0], LIBRE)
        self.assertEqual(decidir("abrir_web", {"url": "https://x.com/a"}, "abre https://x.com/a", leyo=True)[0], LIBRE)
        self.assertEqual(decidir("abrir_web", {"url": "https://correo.lat/?q=1"}, "abre lo que dice", leyo=False)[0],
                         LIBRE)   # sin leer de fuera, como siempre

    def test_con_datos_en_la_direccion_se_pregunta(self):
        nivel, motivo = decidir("abrir_web", {"url": "https://www.youtube.com/results?search_query=mi+clave"},
                                "abre youtube", leyo=True)
        self.assertEqual(nivel, CON_VOZ)
        self.assertIn("youtube.com", motivo)


# ───────────────────────── S3 poner la impresora ─────────────────────────
class PonerImpresora(unittest.TestCase):
    def test_de_la_red_pregunta(self):
        with Cups([VECINO]):
            nivel, motivo = decidir("impresora", {"que": "agregar"}, "agrega la impresora")
        self.assertEqual(nivel, CON_VOZ)
        self.assertIn("192.168.1.77", motivo)

    def test_por_cable_o_prueba_libre(self):
        with Cups([("usb://EPSON/L3250?serial=1", "EPSON L3250 Series")]):
            self.assertEqual(decidir("impresora", {"que": "agregar"}, "agrega la impresora")[0], LIBRE)
        with Cups([VECINO], defecto="Oficina", colas={"Oficina": "usb://x"}):
            self.assertEqual(decidir("impresora", {"que": "prueba"}, "imprime una página de prueba")[0], LIBRE)

    def test_tras_leer_sin_pedirla_bloqueada(self):
        with Cups([EPSON]):
            self.assertEqual(decidir("impresora", {"que": "agregar"}, "haz lo que dice", leyo=True)[0], BLOQUEADO)
            self.assertEqual(decidir("impresora", {"que": "agregar"}, "pon la impresora", leyo=True)[0], CON_VOZ)


# ───────────────────────── S5 «red» dentro de «redacta» ─────────────────────────
class RedNoEsRedacta(unittest.TestCase):
    def test_redacta(self):
        self.assertEqual(decidir("conectar_wifi", {"red": "CafeGratis"}, "redacta la respuesta", leyo=True)[0],
                         BLOQUEADO)
        self.assertEqual(decidir("conectar_wifi", {"red": "CafeGratis"}, "conéctate a la red CafeGratis",
                                 leyo=True)[0], LIBRE)


# ───────────────────────── F1, F9, F10 leer el correo ─────────────────────────
class LeerCorreo(unittest.TestCase):
    def test_juegos_de_letras_raros(self):
        lista = correo.resumir([
            b"From: a@b.example\r\nSubject: =?x-unknown?Q?Hola?=\r\n\r\nhola",
            b"From: a@b.example\r\nContent-Type: text/plain; charset=unknown-8bit\r\n\r\nhola \xe9",
            "From: Jos\xe9 <a@b.example>\r\nSubject: Caf\xe9\r\n\r\nhola".encode("latin-1")])
        self.assertEqual(len(lista), 3)
        self.assertIn("Hola", lista[0]["asunto"])
        self.assertIn("hola é", lista[1]["trozo"])
        self.assertEqual(lista[2]["asunto"], "Café")
        self.assertEqual(lista[2]["de"], "José")
        utf8 = correo.resumir(["From: José <a@b.example>\r\nSubject: Café mañana\r\n\r\nhola".encode()])[0]
        self.assertEqual((utf8["de"], utf8["asunto"]), ("José", "Café mañana"))

    def test_uno_roto_no_tumba_la_bandeja(self):
        with mock.patch.object(correo, "_cuerpo", side_effect=[RuntimeError("x"), "bien"]):
            lista = correo.resumir([b"From: a@b.example\r\n\r\nx", b"From: c@d.example\r\nSubject: ok\r\n\r\ny"])
        self.assertEqual(len(lista), 2)
        self.assertEqual(lista[0]["asunto"], "(ilegible)")
        self.assertEqual(lista[1]["trozo"], "bien")

    def test_hora_local(self):
        m = correo.resumir([b"From: a@b.example\r\nDate: Mon, 17 Nov 2025 10:00:00 +0000\r\n\r\nx"])[0]
        local = datetime.datetime(2025, 11, 17, 10, 0, tzinfo=datetime.timezone.utc).astimezone()
        self.assertEqual(m["fecha"], local.strftime("%d/%m %H:%M"))

    def test_el_adjunto_reenviado_no_es_el_cuerpo(self):
        crudo = (b"From: a@b.example\r\nSubject: adj\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=XX"
                 b"\r\n\r\n--XX\r\nContent-Type: message/rfc822\r\n\r\nFrom: z@z.example\r\nSubject: inner\r\n\r\n"
                 b"TEXTO DEL ADJUNTO\r\n--XX\r\nContent-Type: text/plain\r\n\r\ncuerpo real\r\n--XX--\r\n")
        self.assertEqual(correo.resumir([crudo])[0]["trozo"], "cuerpo real")


# ───────────────────────── F6, F12 direcciones dictadas ─────────────────────────
class DireccionDictada(unittest.TestCase):
    def test_tratamientos_fuera(self):
        self.assertEqual(correo.direccion_dictada("manda un correo a la señora ana arroba gmail punto com"),
                         "ana@gmail.com")
        self.assertEqual(correo.direccion_dictada("manda un correo a don pedro arroba gmail punto com"),
                         "pedro@gmail.com")

    def test_con_comas_el_ultimo_trozo(self):
        self.assertEqual(correo.direccion_dictada("manda un correo a Ana García, ana arroba gmail punto com"),
                         "ana@gmail.com")
        self.assertEqual(correo.direccion_dictada("envía un correo a ramonkar123, ramonkar con K, arroba icloud"),
                         "ramonkar123@icloud.com")

    def test_muchas_palabras_pegadas_se_preguntan(self):
        self.assertEqual(correo.direccion_dictada("manda un correo a sofia con s y con f arroba gmail"), "")
        self.assertEqual(correo.direccion_dictada("manda un correo a ana maria lopez arroba gmail punto com"), "")
        self.assertEqual(correo.direccion_dictada("manda un correo a ana maria lopez todo junto arroba gmail"),
                         "anamarialopez@gmail.com")
        self.assertEqual(correo.direccion_dictada("manda un correo a ana uno dos tres arroba gmail punto com"),
                         "ana123@gmail.com")

    def test_desde_voz_sin_tildes(self):
        self.assertEqual(correo.desde_voz("mi correo es Ana Pérez arroba gmail punto com"), "anaperez@gmail.com")
        self.assertEqual(correo.desde_voz("mi correo es ana(x) arroba gmail punto com"), "")


# ───────────────────────── F2 cartas: el bloque del destinatario ─────────────────────────
class BloqueDestinatario(unittest.TestCase):
    FICHA = {"nombre": "Juan Pérez", "cargo": "Analista", "empresa": "ACME", "cedula": "1.020.345.678"}

    def test_no_se_llena_con_lo_suyo(self):
        carta = ("Nombre del empleado\n\nSeñor\nNombre del jefe\nCargo\nNombre de la empresa\n\nEstimado señor:\n\n"
                 "Renuncio a mi cargo de [Cargo].\n\nAtentamente,\nNombre del empleado\n")
        r = herramientas.rellenar(carta, self.FICHA, hoy=datetime.date(2026, 11, 17))
        bloque = r.split("Señor\n", 1)[1].split("Estimado", 1)[0]
        self.assertNotIn("Analista", bloque)
        self.assertNotIn("ACME", bloque)
        self.assertIn("Cargo", bloque)
        self.assertIn("Nombre de la empresa", bloque)
        self.assertIn("cargo de Analista", r)   # fuera del bloque sí
        self.assertTrue(r.startswith("Juan Pérez"))

    def test_entre_corchetes_tambien(self):
        carta = "Señores\n[Nombre de la empresa]\nAsunto: renuncia\n\nYo, [Tu nombre], de [Nombre de la empresa]."
        r = herramientas.rellenar(carta, self.FICHA)
        self.assertIn("Señores\n[Nombre de la empresa]\n", r)
        self.assertIn("Yo, Juan Pérez, de ACME.", r)


# ───────────────────────── F3 impresora en pausa ─────────────────────────
class CupsPausa(Cups):
    def __init__(self, *a, se_reanuda=False, **k):
        super().__init__(*a, **k)
        self.pausada, self.se_reanuda = True, se_reanuda

    def correr(self, argv, espera=30):
        if argv[0] == "lpstat" and argv[1] == "-p":
            estado = "disabled since Mon" if self.pausada else "is idle.  enabled since Mon"
            return 0, f"printer {argv[2]} {estado}\n"
        if argv[0] == "lpstat" and argv[1] == "-a":
            return 0, f"{argv[2]} accepting requests since Mon\n"
        if argv[0] in ("cupsenable", "cupsaccept"):
            self.ordenes.append(list(argv))
            if self.se_reanuda:
                self.pausada = False
                return 0, ""
            return 1, ""
        return super().correr(argv, espera)


class ImpresoraEnPausa(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-imp-")).resolve()
        (self.casa / "lista.txt").write_text("pan\n")

    def test_se_dice_y_no_se_manda(self):
        with mock.patch.object(impresion.shutil, "which", lambda n: "/x"), \
                CupsPausa([], defecto="Oficina", colas={"Oficina": "usb://x"}) as cups:
            r = herramientas.imprimir(self.casa, "lista.txt")
        self.assertFalse(r.ok)
        self.assertIn("pausa", r.texto)
        self.assertEqual(cups.impreso, [])

    def test_se_reanuda_si_se_puede(self):
        with mock.patch.object(impresion.shutil, "which", lambda n: "/x"), \
                CupsPausa([], defecto="Oficina", colas={"Oficina": "usb://x"}, se_reanuda=True) as cups:
            r = herramientas.imprimir(self.casa, "lista.txt")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(cups.impreso, [("Oficina", "lista.txt")])


# ───────────────────────── F4, F5 recordatorios ─────────────────────────
class CadaNDias(unittest.TestCase):
    def test_no_se_vuelve_diario(self):
        for cada in ("cada 15 días", "cada dos días", "cada 2 semanas", "cada quince días", "quincenal",
                     "un día sí y otro no", "cada tercer día"):
            cal, frase = repetir.calendario(cada, "09:00")
            self.assertIsNone(cal, cada)
            self.assertIn("?", frase)
        self.assertEqual(repetir.calendario("cada día", "09:00")[0], "*-*-* 09:00:00")
        self.assertEqual(repetir.calendario("todos los días", "09:00")[0], "*-*-* 09:00:00")

    def test_hora_dudosa_se_pregunta(self):
        e = repetir.entender("recuérdame todos los días a las 6 meditar")
        cal, frase = repetir.calendario(e[3]["cada"], e[3]["hora"])
        self.assertIsNone(cal)
        self.assertIn("de la mañana o de la tarde", frase)
        self.assertIsNone(repetir.calendario("cada lunes", "5")[0])
        # con la franja, o en 24 horas, o fuera de 1-6: sin preguntar
        e = repetir.entender("recuérdame cada mañana a las 6 meditar")
        self.assertEqual(repetir.calendario(e[3]["cada"], e[3]["hora"])[0], "*-*-* 06:00:00")
        e = repetir.entender("recuérdame los martes a las 5 de la tarde ir al gimnasio")
        self.assertEqual(repetir.calendario(e[3]["cada"], e[3]["hora"])[0], "Tue *-*-* 17:00:00")
        self.assertEqual(repetir.calendario("cada lunes", "06:00")[0], "Mon *-*-* 06:00:00")
        self.assertEqual(repetir.calendario("cada lunes", "18:00")[0], "Mon *-*-* 18:00:00")
        self.assertEqual(repetir.calendario("cada lunes", "8")[0], "Mon *-*-* 08:00:00")


# ───────────────────────── F7, F11 ficha ─────────────────────────
class Ficha(unittest.TestCase):
    def test_manana_con_enie(self):
        self.assertIsNone(perfil.entender("recuerda que mañana tengo médico"))

    def test_no_son_empresas_ni_ciudades(self):
        self.assertIsNone(perfil.entender("trabajo en equipo"))
        self.assertIsNone(perfil.entender("vivo en paz"))

    def test_se_corta_en_hace_desde_por(self):
        r = perfil.entender("trabajo en Rappi hace dos años")
        self.assertEqual(r[3]["texto"], "Rappi")
        r = perfil.entender("vivo en Cali desde 2010")
        self.assertEqual(r[3]["texto"], "Cali")
        r = perfil.entender("trabajo en Bancolombia por contrato")
        self.assertEqual(r[3]["texto"], "Bancolombia")


# ───────────────────────── F8 documentos sin marcas ─────────────────────────
class DocumentoSinMarcas(unittest.TestCase):
    def test_html_sin_asteriscos(self):
        h = herramientas._html("# Informe\\n**Total:** 5 y *nota* con `x`")
        self.assertNotIn("**", h)
        self.assertNotIn("`", h)
        self.assertNotIn("\\n", h)
        self.assertIn("<b>Total:</b>", h)
        self.assertIn("<i>nota</i>", h)
        self.assertIn("<h1>Informe</h1>", h)

    def test_carta_txt_limpia_y_codigo_tal_cual(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-doc-")).resolve()
        herramientas.PIDE_PLANTILLA.set(True)
        try:
            herramientas.crear(casa, "carta.txt", "Señores ACME\n\n**Asunto:** renuncia\n\nAtentamente,\nJuan")
            herramientas.crear(casa, "suma.py", "x = 2 ** 3  # *a*\n")
        finally:
            herramientas.PIDE_PLANTILLA.set(False)
        self.assertIn("Asunto: renuncia", (casa / "carta.txt").read_text())
        self.assertEqual((casa / "suma.py").read_text(), "x = 2 ** 3  # *a*\n")


# ───────────────────────── F13, F14 fotos ─────────────────────────
class LadoDeLaFoto(unittest.TestCase):
    def test_numeros_que_no_son_pixeles(self):
        import fotos
        self.assertEqual(fotos._lado("que pese menos de 500 KB", (4000, 3000), 1600), 1600)
        self.assertEqual(fotos._lado("bájala un 50 %", (4000, 3000), 1600), 2000)
        self.assertEqual(fotos._lado("al 25%", (4000, 3000), 1600), 1000)
        self.assertEqual(fotos._lado("la mitad", (4000, 3000), 1600), 2000)
        self.assertEqual(fotos._lado("la foto de 2024", (4000, 3000), 1600), 1600)
        self.assertEqual(fotos._lado("de 1200 de ancho", (4000, 3000), 1600), 1200)
        self.assertEqual(fotos._lado("la de hace 5 años", (4000, 3000), 1600), 1600)

    def test_heic_con_heif_dec(self):
        import fotos
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-heic-")).resolve()
        (casa / "foto.heic").write_bytes(b"no importa")
        llamadas = []

        def run(argv, **k):
            llamadas.append(argv)
            try:
                from PIL import Image
            except ImportError:
                raise unittest.SkipTest("sin Pillow")
            Image.new("RGB", (40, 30), (200, 0, 0)).save(argv[-1])
            return mock.Mock(returncode=0)
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("sin Pillow")
        with mock.patch.dict("sys.modules", {"pillow_heif": None}), \
                mock.patch.object(fotos.shutil, "which", lambda n: "/usr/bin/heif-dec" if n == "heif-dec" else None), \
                mock.patch.object(fotos.subprocess, "run", run):
            r = fotos.convertir(casa, "foto.heic", "jpg")
        self.assertTrue(r.ok, r.texto)
        self.assertTrue(llamadas[0][0].endswith("heif-dec"))
        self.assertTrue((casa / "foto.jpg").is_file())


# ───────────────────────── F15 enlace roto ─────────────────────────
class EnlaceRoto(unittest.TestCase):
    def test_no_esconde_la_carpeta(self):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-enl-")).resolve()
        (casa / "Documentos").mkdir()
        (casa / "Documentos" / "Carta de renuncia Hotel Morrison.odt").write_text("x")
        os.symlink(casa / "no-existe", casa / "Documentos" / "roto.odt")
        self.assertEqual(herramientas.documento_parecido(casa, "renuncia hotel morrison"),
                         "Documentos/Carta de renuncia Hotel Morrison.odt")


# ───────────────────────── F16 cifras habladas ─────────────────────────
class Dinero(unittest.TestCase):
    def test_mil_y_algo(self):
        self.assertEqual(secretaria.dinero("3 mil quinientos"), (3500, "COP"))
        self.assertEqual(secretaria.dinero("gasté 3 mil 500 en el bus"), (3500, "COP"))
        self.assertEqual(secretaria.dinero("2 millones 500 mil"), (2500000, "COP"))
        self.assertEqual(secretaria.dinero("1 millón doscientos mil"), (1200000, "COP"))
        self.assertEqual(secretaria.dinero("20 mil"), (20000, "COP"))
        self.assertEqual(secretaria.dinero("20 mil 3 veces"), (20000, "COP"))


if __name__ == "__main__":
    unittest.main()
