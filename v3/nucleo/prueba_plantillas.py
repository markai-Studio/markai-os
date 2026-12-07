# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de JC, 23/11: documentos bonitos de serie y bajar archivos de internet.

  1. «hazme una carta» salió «con un formato a la maldita sea» → el .odt y el .docx salen de plantillas del sistema
     (plantillas.py): carta formal, carta sencilla, cotización, cuenta de cobro y documento. Se comprueba que son un
     ODF / DOCX de verdad (zip, mimetype, manifiesto, XML bien formado), que llevan los datos y que nada de lo que
     escriban la persona o la IA se vuelve XML (inyección).
  2. «descarga plantillas» → mandó enlaces («descárgalas tú») → web.bajar baja el archivo a Descargas (descargas.py):
     solo https, con tope, nombre saneado y sin pisar, nunca ejecutable, nunca un programa; los frenos lo dejan
     directo salvo programas (bloqueado) o tras leer de fuera sin que ella pidiera bajar nada.

Sin red de verdad: la web es falsa. Uso: python3 -m unittest prueba_plantillas (desde v3/nucleo)
"""
import datetime
import email.message
import io
import pathlib
import socket
import stat
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: pone los datos en una carpeta temporal)
import capacidades
import descargas
import documentos
import frases
import frenos
import herramientas
import plantillas
from prueba_nucleo import Base, herramienta

HOY = datetime.date(2026, 11, 23)
ODF_TEXTO = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

CARTA = """# Carta de renuncia

Bogotá, 23 de noviembre de 2026

Señora
Ana María Gómez
Gerente de Talento Humano
ACME S.A.S.

Asunto: Renuncia voluntaria

Respetada señora Gómez:

Por medio de la presente presento mi renuncia **irrevocable** al cargo de analista contable.

Gracias por estos tres años.

Atentamente,

Juan Carlos Pérez
C.C. 1.020.304.050"""

COTIZACION = """Cotización No. 015
Cliente: Panadería La Espiga
NIT: 900.123.456-7
Concepto: Diseño de marca
- Diseño del logo: $800.000
- 3 x Piezas para redes sociales a $150.000
- Manual de marca: 1,2 millones
IVA: 19%
Validez: 30 días
Forma de pago: 50% al empezar y 50% al entregar"""

CUENTA = """Cuenta de cobro No. 7
Cliente: Constructora Andina S.A.S.
NIT: 901.555.222-1
Concepto: Asesoría contable de noviembre de 2026
Valor: $2.000.000"""

FICHA = {"nombre": "Juan Carlos Pérez", "cedula": "1.020.304.050", "ciudad": "Medellín", "celular": "3001234567"}
# lo peor que puede escribir alguien: cierres de etiquetas de los dos formatos, entidades, comillas y caracteres de control
TRAMPA = ('</text:p><text:p text:style-name="x">inyectado</text:p> </w:t></w:r><w:r><w:t>inyectado</w:t> '
          '<!ENTITY x SYSTEM "file:///etc/passwd"> &amp; & "comillas" \'simples\' ]]> \x00\x01\x1b fin')


def partes(datos):
    """{nombre: bytes} de un zip, comprobando que todo el XML está bien formado."""
    z = zipfile.ZipFile(io.BytesIO(datos))
    salida = {n: z.read(n) for n in z.namelist()}
    for nombre, contenido in salida.items():
        if nombre.endswith((".xml", ".rels")):
            ET.fromstring(contenido)   # falla si no está bien formado
    return z, salida


def textos_odt(datos):
    _, p = partes(datos)
    raiz = ET.fromstring(p["content.xml"])
    return ["".join(e.itertext()) for e in raiz.iter(f"{ODF_TEXTO}p")]


def textos_docx(datos):
    _, p = partes(datos)
    raiz = ET.fromstring(p["word/document.xml"])
    return ["".join(t.text or "" for t in e.iter(f"{W}t")) for e in raiz.iter(f"{W}p")]


class FormatoODF(unittest.TestCase):
    def test_un_odt_de_verdad(self):
        for plantilla, texto in (("carta_formal", CARTA), ("carta_sencilla", "Hola Marta:\nYa llegué.\nUn abrazo,\nJuan"),
                                 ("cotizacion", COTIZACION), ("cuenta_cobro", CUENTA), ("documento", "# Hola\n- uno")):
            with self.subTest(plantilla=plantilla):
                datos = plantillas.hacer(texto, "odt", plantilla, FICHA, titulo="x", hoy=HOY)
                z, p = partes(datos)
                primero = z.infolist()[0]
                self.assertEqual(primero.filename, "mimetype", "el mimetype va primero")
                self.assertEqual(primero.compress_type, zipfile.ZIP_STORED, "y sin comprimir")
                self.assertEqual(p["mimetype"], b"application/vnd.oasis.opendocument.text")
                manifiesto = p["META-INF/manifest.xml"].decode()
                for nombre in ("content.xml", "styles.xml", "meta.xml"):
                    self.assertIn(f'manifest:full-path="{nombre}"', manifiesto)
                estilos = p["styles.xml"].decode()
                self.assertIn('fo:page-width="21.59cm"', estilos, "papel carta")
                self.assertIn('svg:font-family="Carlito"', estilos)

    def test_un_docx_de_verdad(self):
        for plantilla, texto in (("carta_formal", CARTA), ("cotizacion", COTIZACION), ("cuenta_cobro", CUENTA)):
            with self.subTest(plantilla=plantilla):
                _, p = partes(plantillas.hacer(texto, "docx", plantilla, FICHA, hoy=HOY))
                for nombre in ("[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml",
                               "word/_rels/document.xml.rels"):
                    self.assertIn(nombre, p)
                documento = p["word/document.xml"].decode()
                self.assertIn('<w:pgSz w:w="12240" w:h="15840"/>', documento, "papel carta")
                self.assertIn("Calibri", p["word/styles.xml"].decode())

    def test_los_lee_documentos(self):
        """Lo que hace Markai lo vuelve a leer Markai («qué dice la carta»)."""
        carpeta = pathlib.Path(tempfile.mkdtemp(prefix="markai-plantillas-"))
        for formato in ("odt", "docx"):
            ruta = carpeta / f"carta.{formato}"
            ruta.write_bytes(plantillas.hacer(CARTA, formato, "carta_formal", hoy=HOY))
            texto = documentos.texto_de(ruta)
            self.assertIn("Ana María Gómez", texto)
            self.assertIn("Asunto: Renuncia voluntaria", texto)


class Cartas(unittest.TestCase):
    def test_partes_de_una_carta(self):
        p = plantillas.partes_carta(CARTA)
        self.assertEqual(p["fecha"], "Bogotá, 23 de noviembre de 2026")
        self.assertEqual(p["destinatario"][:2], ["Señora", "Ana María Gómez"])
        self.assertEqual(p["asunto"], "Renuncia voluntaria")
        self.assertEqual(p["saludo"], "Respetada señora Gómez:")
        self.assertEqual(p["despedida"], "Atentamente,")
        self.assertEqual(p["firma"], ["Juan Carlos Pérez", "C.C. 1.020.304.050"])
        self.assertEqual(len(p["cuerpo"]), 2)

    def test_estilos_y_orden(self):
        bloques = plantillas.carta(CARTA, formal=True, hoy=HOY)
        estilos = [b.estilo for b in bloques]
        self.assertEqual(estilos[:3], ["fecha", "dest_inicio", "dest"])
        self.assertIn("asunto", estilos)
        self.assertEqual(estilos[estilos.index("asunto") + 1], "saludo")
        self.assertEqual(estilos.count("cuerpo"), 2, "el cuerpo, justificado")
        self.assertEqual(estilos[-3:], ["despedida", "firma_nombre", "firma_dato"])
        self.assertTrue(bloques[2].trozos[0][1], "el nombre de quien recibe, en negrita")
        textos = textos_odt(plantillas.odt(bloques, "carta_formal"))
        self.assertIn("Por medio de la presente presento mi renuncia irrevocable al cargo de analista contable.",
                      textos, "sin los asteriscos de la IA")
        self.assertNotIn("Carta de renuncia", " ".join(textos), "el título de la IA no sale en una carta")

    def test_sin_fecha_ni_firma_pone_las_suyas(self):
        texto = "Señores\nBanco Popular\n\nRespetados señores:\n\nSolicito un certificado de mi cuenta.\n"
        bloques = plantillas.carta(texto, True, FICHA, HOY)
        textos = ["".join(t for t, _, _ in b.trozos) for b in bloques]
        self.assertEqual(textos[0], "Medellín, 23 de noviembre de 2026")
        self.assertIn("Atentamente,", textos)
        self.assertEqual(textos[-2:], ["Juan Carlos Pérez", "C.C. 1.020.304.050"])

    def test_sencilla(self):
        bloques = plantillas.carta("Hola Marta:\n\nYa llegamos a Cali.\n\nUn abrazo,\nJuan", formal=False, hoy=HOY)
        self.assertEqual(bloques[0].estilo, "fecha_der", "la fecha, a la derecha")
        self.assertNotIn("cuerpo", [b.estilo for b in bloques], "sin justificar")

    def test_elige_la_plantilla(self):
        self.assertEqual(plantillas.elegir("Documentos/Carta renuncia.odt", CARTA), "carta_formal")
        self.assertEqual(plantillas.elegir("Documentos/Para Marta.odt", "Hola Marta:\nYa llegué.\nUn abrazo,\nJuan"),
                         "carta_sencilla")
        self.assertEqual(plantillas.elegir("Documentos/Cotización Espiga.odt", "Cliente: X\n- a: $1.000"), "cotizacion")
        self.assertEqual(plantillas.elegir("Documentos/x.docx", CUENTA), "cuenta_cobro")
        self.assertEqual(plantillas.elegir("Documentos/Cuenta de cobro noviembre.odt", "Valor: 1.000.000"),
                         "cuenta_cobro")
        self.assertEqual(plantillas.elegir("Documentos/invitados.odt", "Ana, Pedro"), "documento")
        self.assertEqual(plantillas.elegir("x.odt", "Ana", "cotización"), "cotizacion", "la que diga, si es de serie")


class Dinero(unittest.TestCase):
    def test_pesos(self):
        for dicho, valor in (("$1.500.000", 1500000), ("1,5 millones", 1500000), ("500 mil", 500000),
                             ("$ 35.000", 35000), ("2 millones", 2000000), ("1.500.000,50", Decimal("1500000.50")),
                             ("cuesta 80000", 80000)):
            with self.subTest(dicho=dicho):
                self.assertEqual(plantillas.pesos(dicho), Decimal(valor))
        self.assertIsNone(plantillas.pesos("3 camisetas"), "una cantidad no es dinero")
        self.assertEqual(plantillas.en_pesos(1500000), "$1.500.000")

    def test_en_letras(self):
        for n, letras in ((2000000, "dos millones de pesos m/cte"), (1521000, "un millón quinientos veintiún mil pesos m/cte"),
                          (21000, "veintiún mil pesos m/cte"), (1, "un peso m/cte"), (101, "ciento un pesos m/cte"),
                          (2915500, "dos millones novecientos quince mil quinientos pesos m/cte"),
                          (1000000000, "mil millones de pesos m/cte")):
            with self.subTest(n=n):
                self.assertEqual(plantillas.pesos_en_letras(n), letras)

    def test_cosas_cobradas(self):
        self.assertEqual(plantillas._item("- 3 x Camiseta a $35.000 c/u"), ("Camiseta", Decimal(3), Decimal(35000)))
        self.assertEqual(plantillas._item("- Diseño del logo: $800.000"), ("Diseño del logo", Decimal(1),
                                                                            Decimal(800000)))
        self.assertEqual(plantillas._item("- Horas de asesoría x 4 = $320.000"), ("Horas de asesoría", Decimal(4),
                                                                                  Decimal(80000)),
                         "el total de la línea → el valor de cada una")
        self.assertEqual(plantillas._item("- 4 horas de asesoría: $80.000")[1:], (Decimal(4), Decimal(80000)),
                         "sin «=» ni «total», el valor es el de cada una")
        self.assertEqual(plantillas._item("- 2 x Camiseta a $35.000 = $70.000")[1:], (Decimal(2), Decimal(35000)))
        self.assertIsNone(plantillas._item("- Entrega a domicilio"), "sin valor no es una cosa cobrada")


class CotizacionYCuenta(unittest.TestCase):
    def test_cotizacion(self):
        textos = textos_docx(plantillas.hacer(COTIZACION, "docx", "cotizacion", FICHA, hoy=HOY))
        todo = "\n".join(textos)
        for esperado in ("Cotización", "No. 015", "Panadería La Espiga", "NIT 900.123.456-7", "Diseño del logo",
                         "$450.000", "$2.450.000", "IVA (19 %)", "$465.500", "$2.915.500",
                         "dos millones novecientos quince mil quinientos pesos m/cte",
                         "Forma de pago: 50% al empezar y 50% al entregar", "Juan Carlos Pérez", "C.C. 1.020.304.050",
                         "Medellín, 23 de noviembre de 2026"):
            self.assertIn(esperado, todo)

    def test_cuenta_de_cobro(self):
        textos = textos_odt(plantillas.hacer(CUENTA, "odt", "cuenta_cobro", FICHA, hoy=HOY))
        todo = "\n".join(textos)
        for esperado in ("Cuenta de cobro No. 7", "CONSTRUCTORA ANDINA S.A.S.", "NIT 901.555.222-1", "Debe a",
                         "JUAN CARLOS PÉREZ", "C.C. 1.020.304.050", "DOS MILLONES DE PESOS M/CTE", "($2.000.000)",
                         "Asesoría contable de noviembre de 2026"):
            self.assertIn(esperado, todo)

    def test_lo_que_falta(self):
        self.assertEqual(plantillas.faltan(CUENTA, "cuenta_cobro", FICHA), [])
        falta = plantillas.faltan("Concepto: asesoría\nValor: $100.000", "cuenta_cobro", {})
        self.assertEqual(len(falta), 2, "quién cobra y a quién")
        self.assertIn("los valores (qué se cobra y cuánto)", plantillas.faltan("Cliente: ACME", "cotizacion", FICHA))


class Inyeccion(unittest.TestCase):
    def test_el_texto_nunca_es_xml(self):
        for plantilla, texto in (("carta_formal", f"Señora\n{TRAMPA}\n\nEstimada:\n\n{TRAMPA}\n\nAtentamente,\n{TRAMPA}"),
                                 ("cotizacion", f"Cliente: {TRAMPA}\n- {TRAMPA}: $1.000\nNotas: {TRAMPA}"),
                                 ("cuenta_cobro", f"Cliente: {TRAMPA}\nDe: {TRAMPA}\nConcepto: {TRAMPA}\nValor: $5.000"),
                                 ("documento", f"# {TRAMPA}\n- {TRAMPA}\n| {TRAMPA} | b |\n|---|---|\n| c | d |")):
            for formato, leer in (("odt", textos_odt), ("docx", textos_docx)):
                with self.subTest(plantilla=plantilla, formato=formato):
                    datos = plantillas.hacer(texto, formato, plantilla, {"nombre": TRAMPA}, titulo=TRAMPA, hoy=HOY)
                    _, p = partes(datos)   # todo el XML sigue bien formado
                    cuerpo = p["content.xml" if formato == "odt" else "word/document.xml"].decode()
                    self.assertNotIn("<text:p text:style-name=\"x\">", cuerpo)
                    self.assertNotIn("<w:t>inyectado", cuerpo)
                    self.assertNotIn("<!ENTITY", cuerpo)
                    self.assertNotIn("\x00", cuerpo)
                    todo = " ".join(leer(datos))
                    self.assertIn("inyectado", todo.lower(), "el texto sigue ahí, como texto")
                    self.assertIn("&", todo)
                    self.assertTrue("</text:p>" in todo or "</TEXT:P>" in todo, "las etiquetas salen escritas, tal cual")
                    raiz = ET.fromstring(p["content.xml" if formato == "odt" else "word/document.xml"])
                    etiquetas = {e.tag for e in raiz.iter()}
                    self.assertFalse(any("inyectado" in t for t in etiquetas))

    def test_el_titulo_tampoco(self):
        _, p = partes(plantillas.hacer("hola", "odt", titulo='"><x/>'))
        self.assertIn('<dc:title>"&gt;&lt;x/&gt;</dc:title>', p["meta.xml"].decode())


class CrearDesdeElAgente(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-plantillas-")).resolve()
        herramientas.empezar_pedido()

    def test_una_cuenta_de_cobro_con_su_ficha(self):
        with mock.patch("perfil.leer", return_value={"datos": FICHA}):
            r = herramientas.crear(self.casa, "Documentos/Cuenta de cobro Andina.odt", CUENTA)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.datos["plantilla"], "cuenta_cobro")
        todo = "\n".join(textos_odt((self.casa / "Documentos" / "Cuenta de cobro Andina.odt").read_bytes()))
        self.assertIn("JUAN CARLOS PÉREZ", todo, "quien cobra, de su ficha")

    def test_sin_quien_cobra_no_se_guarda(self):
        with mock.patch("perfil.leer", return_value={"datos": {}}):
            r = herramientas.crear(self.casa, "Documentos/Cuenta de cobro.odt", "Concepto: asesoría\nValor: $100.000")
        self.assertFalse(r.ok)
        self.assertIn("NO GUARDADO", r.texto)
        self.assertFalse((self.casa / "Documentos" / "Cuenta de cobro.odt").exists())

    def test_tras_leer_de_fuera_sin_sus_datos(self):
        token = herramientas.SIN_FICHA.set(True)
        try:
            with mock.patch("perfil.leer", return_value={"datos": FICHA}):
                r = herramientas.crear(self.casa, "Documentos/Cuenta de cobro.odt", CUENTA)
        finally:
            herramientas.SIN_FICHA.reset(token)
        self.assertFalse(r.ok, "sin su ficha no se sabe quién cobra: se pregunta")

    def test_una_plantilla_en_blanco(self):
        token = herramientas.PIDE_PLANTILLA.set(True)
        try:
            r = herramientas.crear(self.casa, "Documentos/Cuenta de cobro en blanco.docx", "Concepto:")
        finally:
            herramientas.PIDE_PLANTILLA.reset(token)
        self.assertTrue(r.ok, r.texto)
        todo = "\n".join(textos_docx((self.casa / "Documentos" / "Cuenta de cobro en blanco.docx").read_bytes()))
        self.assertIn("________________", todo, "espacios para llenar")


# ───────────────────────── bajar archivos ─────────────────────────
class Respuesta:
    """Una respuesta de la web, falsa."""
    def __init__(self, cuerpo, tipo="application/pdf", nombre=None, url="https://plantillas.gov.co/cuenta.pdf",
                 largo=True):
        self.cuerpo, self.url = io.BytesIO(cuerpo), url
        self.headers = email.message.Message()
        self.headers["Content-Type"] = tipo
        if nombre:
            self.headers["Content-Disposition"] = f'attachment; filename="{nombre}"'
        if largo:
            self.headers["Content-Length"] = str(len(cuerpo))

    def read(self, n=-1):
        return self.cuerpo.read(n)

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class Bajar(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-bajar-")).resolve()
        herramientas.empezar_pedido()
        frenos.empezar_pedido()
        self.publica = mock.patch.object(descargas, "_publica", lambda host: True)
        self.publica.start()
        self.addCleanup(self.publica.stop)

    def bajar(self, respuesta, url="https://plantillas.gov.co/cuenta.pdf"):
        with mock.patch.object(descargas._ABRIDOR, "open", return_value=respuesta):
            return descargas.bajar(self.casa, url)

    def descargas(self):
        return sorted(p.name for p in (self.casa / "Descargas").iterdir())

    def test_baja_un_pdf_sin_pisar_y_sin_ejecutar(self):
        r = self.bajar(Respuesta(b"%PDF-1.7 hola", nombre="../../.bashrc/cuenta de cobro.pdf"))
        self.assertTrue(r.ok, r.texto)
        self.assertTrue(r.de_fuera, "lo bajado es de fuera")
        self.assertEqual(r.datos["archivo"], "Descargas/cuenta de cobro.pdf")
        ruta = self.casa / "Descargas" / "cuenta de cobro.pdf"
        self.assertEqual(ruta.read_bytes(), b"%PDF-1.7 hola")
        self.assertFalse(ruta.stat().st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH), "nunca ejecutable")
        self.assertIn({"tipo": "nuevo", "ruta": str(ruta)}, herramientas.PASOS, "se deshace")
        r2 = self.bajar(Respuesta(b"%PDF-1.7 otra", nombre="cuenta de cobro.pdf"))
        self.assertEqual(r2.datos["archivo"], "Descargas/cuenta de cobro (2).pdf")
        self.assertEqual(ruta.read_bytes(), b"%PDF-1.7 hola", "el primero sigue igual")
        self.assertEqual(self.descargas(), ["cuenta de cobro (2).pdf", "cuenta de cobro.pdf"], "nada a medio bajar")
        self.assertFalse(frases.tiene_prohibido(r.texto))
        self.assertEqual(frenos.bajados(), 2)

    def test_nombre_de_la_direccion_y_tipo(self):
        r = self.bajar(Respuesta(b"PK\x03\x04", tipo="application/vnd.openxmlformats-officedocument."
                                 "wordprocessingml.document", url="https://x.co/descargar?id=7"), "https://x.co/descargar?id=7")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.datos["archivo"], "Descargas/descargar.docx")

    def test_programas_no(self):
        for respuesta in (Respuesta(b"#!/bin/sh\nrm -rf ~", tipo="text/plain", nombre="plantilla.txt"),
                          Respuesta(b"\x7fELF\x02\x01", tipo="application/pdf", nombre="plantilla.pdf"),
                          Respuesta(b"MZ\x90\x00", tipo="application/octet-stream", nombre="plantilla"),
                          Respuesta(b"%PDF", tipo="application/vnd.debian.binary-package", nombre="x.pdf"),
                          Respuesta(b"%PDF", tipo="application/pdf", nombre="instalador.AppImage"),
                          Respuesta(b"[Desktop Entry]\nExec=sh", tipo="text/plain", nombre="nota.txt")):
            with self.subTest(nombre=respuesta.headers.get_filename()):
                r = self.bajar(respuesta)
                self.assertFalse(r.ok)
                self.assertEqual(r.motivo, "bajar_programa")
        self.assertEqual(self.descargas(), [], "nada guardado, ni a medias")
        self.assertEqual(self.bajar(Respuesta(b"%PDF"), "https://x.co/setup.deb").motivo, "bajar_programa")

    def test_una_pagina_no_es_un_archivo(self):
        r = self.bajar(Respuesta("<!DOCTYPE html><html>Inicia sesión".encode(), tipo="text/html", nombre=None,
                                 url="https://x.co/plantilla.docx"), "https://x.co/plantilla.docx")
        self.assertEqual(r.motivo, "bajar_es_pagina")
        self.assertEqual(self.descargas(), [])

    def test_tope_de_tamano(self):
        self.assertEqual(self.bajar(Respuesta(b"x" * 10)).ok, True)
        with mock.patch.object(descargas, "TOPE", 1000):
            r = self.bajar(Respuesta(b"%PDF" + b"x" * 5000))
            self.assertEqual(r.motivo, "bajar_grande")
            r = self.bajar(Respuesta(b"%PDF" + b"x" * 5000, largo=False))   # sin decir cuánto pesa: se corta igual
            self.assertEqual(r.motivo, "bajar_grande")
        self.assertEqual(len(self.descargas()), 1, "sin restos del corte")

    def test_solo_https_y_nada_de_casa(self):
        for url in ("http://x.co/a.pdf", "ftp://x.co/a.pdf", "file:///etc/passwd", "https://ana:clave@x.example/a.pdf",
                    "javascript:alert(1)", ""):
            with self.subTest(url=url):
                self.assertEqual(self.bajar(Respuesta(b"%PDF"), url).motivo, "bajar_solo_https")
        self.publica.stop()
        for ip in ("127.0.0.1", "192.168.1.10", "10.0.0.2", "169.254.1.1", "::1"):
            with self.subTest(ip=ip), mock.patch("socket.getaddrinfo",
                                                 return_value=[(socket.AF_INET, 1, 6, "", (ip, 443))]):
                with self.assertRaises(descargas.Rechazo) as e:
                    descargas.comprobar_url("https://router.casa/a.pdf")
                self.assertEqual(e.exception.clave, "bajar_red_local")
        with mock.patch("socket.getaddrinfo", return_value=[(socket.AF_INET, 1, 6, "", ("190.24.1.1", 443))]):
            self.assertEqual(descargas.comprobar_url("https://www.dian.gov.co/a.pdf"), "https://www.dian.gov.co/a.pdf")
        self.publica.start()

    def test_una_redireccion_a_http_no_vale(self):
        manejador = descargas._Redirecciones()
        pedido = mock.Mock(full_url="https://x.co/a.pdf")
        with self.assertRaises(descargas.Rechazo):
            manejador.redirect_request(pedido, None, 302, "", {}, "http://x.co/a.pdf")
        r = self.bajar(Respuesta(b"%PDF", url="http://x.co/a.pdf"))   # acabó en http
        self.assertEqual(r.motivo, "bajar_solo_https")

    def test_nombres_sanos(self):
        for dicho, sano in (("../../etc/passwd", "passwd"), (".bashrc", "bashrc"), ("a\x00b<>.PDF", "ab.pdf"), ("a<>b.pdf", "a b.pdf"),
                            ("", "descarga"), ("...", "descarga"), ("C:\\Windows\\x.docx", "x.docx"),
                            ("a" * 300 + ".pdf", "a" * 100 + ".pdf"), ("factura‮fdp.docx", "facturafdp.docx")):
            with self.subTest(dicho=dicho):
                self.assertEqual(descargas.nombre_sano(dicho), sano)


class FrenosDeBajar(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-bajar-")).resolve()
        frenos.empezar_pedido()

    def decidir(self, url, tarea="descarga la plantilla", de_fuera=False, palabra=False):
        g, a = capacidades.par("web", "bajar")
        freno, sale, cambia, _, _ = herramientas.TABLA[(g, a)]
        return frenos.decidir(freno, {"url": url}, tarea, self.casa, de_fuera, sale, cambia, por_palabra=palabra)

    def test_un_documento_va_directo(self):
        self.assertEqual(capacidades.par("web", "descargar"), ("web", "bajar"))
        self.assertEqual(herramientas.argumentos("web", {"accion": "bajar", "link": "x.co/a.pdf"})["url"],
                         "https://x.co/a.pdf")
        self.assertEqual(herramientas.argumentos("web", {"accion": "bajar", "consulta": "https://x.co/a.pdf"})["url"],
                         "https://x.co/a.pdf", "la dirección en el campo de buscar")
        self.assertEqual(self.decidir("https://x.co/cuenta-de-cobro.docx")[0], frenos.LIBRE)
        frenos.enlaces_vistos("Resultados: https://x.co/cuenta.pdf (Cuenta de cobro)")   # la búsqueda la trajo
        self.assertEqual(self.decidir("https://x.co/cuenta.pdf", "busca plantillas de cuenta de cobro y bájalas",
                                      de_fuera=True)[0], frenos.LIBRE, "buscó y ella pidió bajarlas")
        self.assertEqual(self.decidir("https://x.co/cuenta.pdf?d=123", "busca plantillas de cuenta de cobro y bájalas",
                                      de_fuera=True)[0], frenos.CON_VOZ, "una dirección que no venía en lo leído")
        self.assertEqual(self.decidir("https://x.co/cuenta.pdf", palabra=True)[0], frenos.LIBRE, "ligera tras «Markai»")

    def test_programas_y_direcciones_raras_nunca(self):
        for url in ("https://x.co/programa.deb", "https://x.co/instala.sh", "https://x.co/App.AppImage",
                    "https://x.co/setup.exe", "https://x.co/a.desktop", "https://x.co/x.flatpakref",
                    "https://x.co/script.py?descarga=1", "http://x.co/a.pdf", "https://ana:clave@x.example/a.pdf"):
            with self.subTest(url=url):
                self.assertEqual(self.decidir(url)[0], frenos.BLOQUEADO)

    def test_tras_leer_de_fuera_sin_pedirlo(self):
        nivel, motivo = self.decidir("https://x.co/a.pdf", "resúmeme la página de la DIAN", de_fuera=True)
        self.assertEqual(nivel, frenos.CON_VOZ)
        self.assertIn("a.pdf", motivo)

    def test_tope_por_pedido(self):
        for _ in range(frenos.MAX_BAJADOS):
            frenos.bajada_hecha()
        self.assertEqual(self.decidir("https://x.co/a.pdf")[0], frenos.BLOQUEADO)
        frenos.empezar_pedido()
        self.assertEqual(self.decidir("https://x.co/a.pdf")[0], frenos.LIBRE)


class CuentaDeCobroNoEsUnaCuenta(unittest.TestCase):
    def test_camino_rapido(self):
        import rapido
        no = "Crear cuentas no lo hago nunca"
        for frase in ("hazme una cuenta de cobro para Andina", "créame una cuenta de cobro", "haz una cuenta por cobrar"):
            with self.subTest(frase=frase):
                self.assertNotIn(no, str(rapido.buscar(frase)))
        self.assertIn(no, str(rapido.buscar("créame una cuenta de Gmail")), "eso sigue siendo que no")


class EnElNucleo(Base):
    """De punta a punta: la IA pide bajar o crear y el núcleo lo hace sin preguntar, con la verdad en la tarjeta."""

    async def test_la_ia_baja_la_plantilla_sin_preguntar(self):
        self.ia.guion = [herramienta("web", {"accion": "bajar", "url": "https://plantillas.gov.co/cuenta.docx"}), "ok"]
        respuesta = Respuesta(b"PK\x03\x04 plantilla", tipo="application/vnd.openxmlformats-officedocument."
                              "wordprocessingml.document", url="https://plantillas.gov.co/cuenta.docx")
        with mock.patch.object(descargas, "_publica", lambda host: True), \
                mock.patch.object(descargas._ABRIDOR, "open", return_value=respuesta):
            await self.cara.pedir("descárgame una plantilla de cuenta de cobro")
            await self.final()
        self.assertTrue((self.trabajo / "Descargas" / "cuenta.docx").exists())
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "bajar un documento no pregunta")
        self.sin_crudos()

    async def test_la_ia_no_baja_programas(self):
        self.ia.guion = [herramienta("web", {"accion": "bajar", "url": "https://x.co/instalar.sh"}), "ok"]
        abrir = mock.Mock()
        with mock.patch.object(descargas._ABRIDOR, "open", abrir):
            await self.cara.pedir("descarga el instalador de esa página")
            await self.final()
        abrir.assert_not_called()
        self.assertFalse((self.trabajo / "Descargas").exists() and any((self.trabajo / "Descargas").iterdir()))

    async def test_la_ia_crea_una_cuenta_de_cobro_bonita(self):
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro Andina.odt",
                                                  "texto": CUENTA.replace("Cliente:", "Cliente:") + "\nDe: Juan Pérez"
                                                  "\nC.C.: 1.020.304.050"}), "ok"]
        await self.cara.pedir("hazme una cuenta de cobro para Constructora Andina por la asesoría, 2 millones")
        await self.final()
        ruta = self.trabajo / "Documentos" / "Cuenta de cobro Andina.odt"
        self.assertTrue(ruta.exists(), self.cara.textos())
        todo = "\n".join(textos_odt(ruta.read_bytes()))
        self.assertIn("DOS MILLONES DE PESOS M/CTE", todo)
        self.assertIn("JUAN PÉREZ", todo)


if __name__ == "__main__":
    unittest.main()
