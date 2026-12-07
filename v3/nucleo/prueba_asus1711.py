# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 17/11 (equipo real, Groq para oír y pensar): tres cosas que fallaron.

1. Correo dictado: «envía un correo a ramonkar123, ramonkar con K, arroba icloud» salió para «Ramoncu…» y la IA dijo
   «el asunto no lo puedo escuchar»; al escribirlo entero con la dirección buena, volvió el borrador viejo.
2. WhatsApp: «envía un mensaje a Marta» → pedía el número una y otra vez, también tras «hazlo desde WhatsApp».
3. Carpetas en inglés (Downloads, Documents…) en el sistema instalado: el agente tiene que servir con las dos.
"""
import asyncio
import json
import pathlib
import re
import subprocess
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
from dobles import BrazoFalso
import correo
import frenos
import herramientas
import perfil
import rapido
from prueba_correo import ImapFalso, SmtpFalso
from prueba_nucleo import Base, herramienta, local, ServidorIA


def limpiar_ficha():
    (frenos.DATOS / "perfil.json").unlink(missing_ok=True)
    herramientas.ESPERA_WHATSAPP.clear()


# ───────────────────────── 1. la dirección dictada ─────────────────────────
class DireccionDictada(unittest.TestCase):
    def test_la_frase_del_asus(self):
        for dicho in ("envía un correo a ramonkar123, ramonkar con K, arroba icloud",
                      "Envía un correo a Ramoncar123, Ramoncar con K, arroba iCloud.",   # el oído oyó «c»: la K manda
                      "envía un correo a ramonkar123 arroba icloud punto com"):
            self.assertEqual(correo.direccion_dictada(dicho), "ramonkar123@icloud.com", dicho)

    def test_piezas_dictadas(self):
        casos = {
            "mándale un correo a ana guion bajo pérez arroba gmail punto com diciendo hola": "ana_perez@gmail.com",
            "escríbele a pedro punto gomez arroba hotmail y dile que llego tarde": "pedro.gomez@hotmail.com",
            "manda un correo a ramon kar uno dos tres arroba g mail": "ramonkar123@gmail.com",
            "envíale un correo a luisa arroba outlook punto com que mañana no voy": "luisa@outlook.com",
            "envíalo a ramonkar123@icloud.com y dile de forma formal que no puedo asistir": "ramonkar123@icloud.com",
            "manda un correo a vale con be larga arroba yahoo": "bale@yahoo.com",
        }
        for dicho, esperado in casos.items():
            self.assertEqual(correo.direccion_dictada(dicho), esperado, dicho)

    def test_si_no_sale_entera_no_se_adivina(self):
        for dicho in ("manda un correo a Ana que llego tarde",          # sin dirección
                      "manda un correo a juanito arroba empresa",        # dominio a medias
                      "escribe a ana@gmail.com y a luis@gmail.com"):     # dos: no se elige una
            self.assertEqual(correo.direccion_dictada(dicho), "", dicho)

    def test_mi_correo_es_con_proveedor_a_secas(self):
        self.assertEqual(correo.desde_voz("mi correo es juan arroba icloud"), "juan@icloud.com")
        self.assertEqual(correo.desde_voz("ramon kar 123 arroba gmail punto com"), "ramonkar123@gmail.com")

    def test_asunto_sacado_del_mensaje(self):
        self.assertEqual(correo.asunto_de("Hola Ana, llego tarde."), "Llego tarde")
        a = correo.asunto_de("Estimado Juan: Le escribo para informarle que no podré asistir el día de mañana por "
                             "un compromiso. Saludos.")
        self.assertTrue(a.startswith("Le escribo para informarle"), a)
        self.assertLessEqual(len(a), 60)
        self.assertFalse(a.endswith((" de", " el")), a)


class CorreoEnElAgente(Base):
    def proveedores(self):
        self.ia = ServidorIA().arrancar()
        return [local(self.ia)]

    async def asyncSetUp(self):
        await super().asyncSetUp()
        limpiar_ficha()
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
        herramientas.LEER_LLAVE = llave

    async def asyncTearDown(self):
        for p in self.parches:
            p.stop()
        await super().asyncTearDown()

    def pregunta(self):
        return self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")

    async def test_dictada_manda_sobre_lo_que_adivina_la_ia(self):
        # la IA entendió «Ramoncu…» y no puso asunto: va a la dirección armada con sus palabras, con un asunto sacado
        # del mensaje, y nada sale antes del «sí»
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "ramoncu123@icloud.com", "asunto": "",
                                                   "texto": "No puedo ir mañana."}), "ok"]
        await self.cara.pedir("envía un correo a ramonkar123, ramonkar con K, arroba icloud diciendo que no puedo ir "
                              "mañana", origen="voz")
        p = await self.pregunta()
        self.assertIn("ramonkar123@icloud.com", p["texto"])
        detalle = " ".join(p.get("detalle") or [])
        self.assertIn("Asunto: No puedo ir mañana", detalle)
        self.assertNotIn("no estaba en tu pedido", detalle)
        self.assertNotIn("ramoncu", json.dumps(self.cara.recibido).lower())
        # a la IA le llegó la dirección buena y que el asunto lo escribe ella
        nota = self.ia.pedidos[0]["cuerpo"]["messages"][-1]["content"]
        self.assertIn("La dirección del correo es ramonkar123@icloud.com", nota)
        self.assertIn("nunca digas que no lo oíste", nota)
        self.assertEqual(SmtpFalso.enviados, [])
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(SmtpFalso.enviados[0]["To"], "ramonkar123@icloud.com")
        self.assertEqual(SmtpFalso.enviados[0]["Subject"], "No puedo ir mañana")

    async def test_direccion_inventada_no_se_pregunta_se_pide(self):
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "juan@gmail.com", "asunto": "Tarde",
                                                   "texto": "Llego tarde."}), "ok"]
        await self.cara.pedir("manda un correo a Juan diciendo que llego tarde")
        m = await self.final()
        self.assertEqual(m["clase"], "aviso")
        self.assertIn("juan@gmail.com", m["texto"])
        self.assertIn("Escríbemela completa", m["texto"])
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "a una dirección adivinada ni se pregunta")
        pedidos = len(self.ia.pedidos)
        # la escribe (o la dicta) y el mismo correo sigue, sin volver a la IA
        await self.cara.pedir("juan.perez@gmail.com")
        p = await self.pregunta()
        self.assertIn("juan.perez@gmail.com", p["texto"])
        self.assertIn("Llego tarde.", " ".join(p.get("detalle") or []))
        self.assertEqual(len(self.ia.pedidos), pedidos)
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(SmtpFalso.enviados[0]["To"], "juan.perez@gmail.com")

    async def test_sin_direccion_la_pide(self):
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "", "texto": "Hola"}), "ok"]
        await self.cara.pedir("envía un correo a mi jefe que diga hola")
        m = await self.final()
        self.assertIn("¿A qué dirección va el correo?", m["texto"])
        await self.cara.pedir("jefe arroba gmail punto com")
        p = await self.pregunta()
        self.assertIn("jefe@gmail.com", p["texto"])

    async def test_pedido_nuevo_cambia_el_borrador_que_esperaba(self):
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "ana@ejemplo.example", "asunto": "Lunes",
                                                   "texto": "Sí, a las 9."}), "ok"]
        await self.cara.pedir("Escríbele a ana@ejemplo.example que sí, a las 9")
        vieja = await self.pregunta()
        # lo escribe de nuevo, entero; la IA repite la dirección vieja: manda lo que escribió la persona
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "ana@ejemplo.example", "asunto": "",
                                                   "texto": "Estimado: le informo que no podré asistir mañana."}), "ok"]
        await self.cara.pedir("envíalo a ramonkar123@icloud.com y dile de forma formal que no puedo asistir el día de "
                              "mañana")
        nueva = await self.pregunta()
        self.assertNotEqual(nueva["id"], vieja["id"])
        self.assertIn("ramonkar123@icloud.com", nueva["texto"])
        self.assertTrue([m for m in self.cara.recibido if m.get("id") == vieja["id"] and m.get("clase") == "aviso"],
                        "la tarjeta vieja deja de ofrecer «Sí»")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": vieja["id"]})
        await asyncio.sleep(0.3)
        self.assertEqual(SmtpFalso.enviados, [], "el «Sí» de la vieja ya no hace nada")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": nueva["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual([m["To"] for m in SmtpFalso.enviados], ["ramonkar123@icloud.com"])

    async def test_contacto_suyo_sigue_valiendo(self):
        perfil.contacto("Pedro", "pedro@acme.example")
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "Pedro", "asunto": "Hola",
                                                   "texto": "Hola Pedro"}), "ok"]
        await self.cara.pedir("mándale un correo a Pedro que diga hola")
        p = await self.pregunta()
        self.assertIn("pedro@acme.example", p["texto"])
        limpiar_ficha()


# ───────────────────────── 2. WhatsApp ─────────────────────────
class WhatsAppHerramienta(unittest.TestCase):
    def setUp(self):
        limpiar_ficha()

    def tearDown(self):
        limpiar_ficha()

    def test_sin_numero_lo_dice_una_vez_y_ofrece_abrir(self):
        b = BrazoFalso()
        r = asyncio.run(herramientas.ejecutar("comunicar", "whatsapp", {"para": "Marta", "texto": "Hola"}, b))
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "whatsapp_sin_numero")
        self.assertIn("WhatsApp no me deja ver tus contactos", r.texto)
        self.assertIn("«ábrelo»", r.texto)
        self.assertEqual(b.llamadas, [])
        # «ábrelo»: WhatsApp para que elija el chat, con el mensaje escrito (el enlace oficial sin número)
        r = asyncio.run(herramientas.ejecutar("comunicar", "whatsapp", {"para": ""}, b))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(b.llamadas[-1][1], {"url": "https://wa.me/?text=Hola"})
        self.assertIn("elige el chat de Marta", r.texto)
        self.assertIn("yo no lo envío", r.texto)

    def test_con_su_contacto_abre_el_chat(self):
        perfil.contacto("Marta", "300 123 4567")
        b = BrazoFalso()
        r = asyncio.run(herramientas.ejecutar("comunicar", "whatsapp", {"para": "marta", "texto": "Te quiero"}, b))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(b.llamadas[-1][1]["url"], "https://wa.me/573001234567?text=Te%20quiero")


class WhatsAppEnElAgente(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        limpiar_ficha()

    async def asyncTearDown(self):
        limpiar_ficha()
        await super().asyncTearDown()

    def aviso(self):
        return self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")

    def hecho(self):
        return self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")

    async def test_ofrece_y_abrelo_abre_whatsapp(self):
        await self.cara.pedir("escríbele a Marta por WhatsApp que llego tarde")
        m = await self.aviso()
        self.assertIn("WhatsApp no me deja ver tus contactos", m["texto"])
        self.assertEqual(self.brazo.hechas("web.abrir"), [])
        await self.cara.pedir("hazlo desde WhatsApp")
        h = await self.hecho()
        self.assertIn("elige el chat de Marta", h["texto"])
        self.assertEqual(self.brazo.hechas("web.abrir")[-1][1], {"url": "https://wa.me/?text=Llego%20tarde"})
        self.assertEqual(self.ia.pedidos, [], "sin IA")

    async def test_le_da_el_numero_y_lo_guarda(self):
        await self.cara.pedir("escríbele a Marta por WhatsApp que llego tarde")
        await self.aviso()
        await self.cara.pedir("300 123 4567")
        h = await self.hecho()
        self.assertIn("Me apunto el celular de Marta", h["texto"])
        self.assertEqual(self.brazo.hechas("web.abrir")[-1][1]["url"], "https://wa.me/573001234567?text=Llego%20tarde")
        self.assertEqual(perfil.buscar_contacto("Marta")[1]["celular"], "300 123 4567")
        self.assertEqual(self.ia.pedidos, [])

    async def test_por_la_ia_el_aviso_es_el_de_siempre(self):
        # «envía un mensaje a Marta»: la IA usa WhatsApp con su nombre; lo que se dice es el aviso tal cual, no
        # «dame el número» de la IA
        self.ia.guion = [herramienta("comunicar", {"accion": "whatsapp", "para": "Marta", "texto": "Hola"}),
                         "Dame su número de teléfono."]
        await self.cara.pedir("envía un mensaje a Marta")
        m = await self.aviso()
        self.assertIn("WhatsApp no me deja ver tus contactos", m["texto"])
        self.assertNotIn("Dame su número", json.dumps(self.cara.recibido, ensure_ascii=False))
        self.assertEqual(len(self.ia.pedidos), 1)
        await self.cara.pedir("ábrelo")
        h = await self.hecho()
        self.assertIn("Te abrí WhatsApp", h["texto"])


# ───────────────────────── 3. las carpetas, en español o en inglés ─────────────────────────
INGLES = "\n".join(f'XDG_{k}_DIR="$HOME/{v}"' for k, v in (
    ("DESKTOP", "Desktop"), ("DOWNLOAD", "Downloads"), ("DOCUMENTS", "Documents"), ("PICTURES", "Pictures"),
    ("MUSIC", "Music"), ("VIDEOS", "Videos"), ("PUBLICSHARE", "Public"), ("TEMPLATES", "Templates")))


class Carpetas(unittest.TestCase):
    def casa(self, carpetas, dirs=None):
        casa = pathlib.Path(tempfile.mkdtemp(prefix="casa-")).resolve()
        for c in carpetas:
            (casa / c).mkdir()
        if dirs is not None:
            (casa / ".config").mkdir()
            (casa / ".config" / "user-dirs.dirs").write_text(dirs + "\n")
        return casa

    def test_sistema_en_ingles(self):
        casa = self.casa(["Desktop", "Downloads", "Documents", "Pictures", "Public"], INGLES)
        self.assertEqual(herramientas.carpeta_de("DOWNLOAD", casa), casa / "Downloads")
        self.assertEqual(herramientas.carpeta_de("PICTURES", casa), casa / "Pictures")
        self.assertEqual(herramientas.carpeta_de("PUBLICSHARE", casa), casa / "Public")
        self.assertEqual(herramientas.ruta_normal("Descargas/fotos.zip", casa), "Downloads/fotos.zip")
        self.assertEqual(herramientas.ruta_normal("~/Documentos", casa), "Documents")
        self.assertEqual(herramientas.ruta_normal("Imágenes", casa), "Pictures")

    def test_en_ingles_sin_user_dirs(self):
        # sin ~/.config/user-dirs.dirs (no corrió xdg-user-dirs): las que existan, con cualquiera de sus nombres
        casa = self.casa(["Downloads", "Documents"])
        self.assertEqual(herramientas.carpeta_de("DOWNLOAD", casa), casa / "Downloads")
        self.assertEqual(herramientas.ruta_normal("Documentos/carta.odt", casa), "Documents/carta.odt")

    def test_en_espanol_y_vacia(self):
        casa = self.casa(["Descargas", "Imágenes"], 'XDG_DOWNLOAD_DIR="$HOME/Descargas"\nXDG_PICTURES_DIR="$HOME/Imágenes"')
        self.assertEqual(herramientas.carpeta_de("DOWNLOAD", casa), casa / "Descargas")
        self.assertEqual(herramientas.carpeta_de("PICTURES", casa), casa / "Imágenes")
        vacia = self.casa([])
        self.assertEqual(herramientas.carpeta_de("PICTURES", vacia), vacia / "Imágenes", "la que se crearía")

    def test_camino_rapido_en_ingles(self):
        casa = self.casa(["Downloads", "Documents"], INGLES)
        (casa / "Downloads" / "fotos.zip").write_bytes(b"PK")
        with mock.patch.object(herramientas, "TRABAJO", casa):
            self.assertEqual(rapido._ultimo_zip(), "Downloads/fotos.zip")
            self.assertEqual(rapido._archivo_dicho("fotos.zip"), "Downloads/fotos.zip")

    def test_la_iso_deja_las_carpetas_en_espanol_para_las_personas_nuevas(self):
        # sistema/carpetas-es.sh (lo corre hacer-iso-ubuntu.sh): defaults en español y /etc/skel con sus carpetas
        script = pathlib.Path(__file__).resolve().parents[2] / "sistema" / "carpetas-es.sh"
        raiz = pathlib.Path(tempfile.mkdtemp(prefix="raiz-"))
        (raiz / "etc" / "skel" / "Desktop").mkdir(parents=True)
        (raiz / "etc" / "skel" / "Desktop" / "instalar.desktop").write_text("[Desktop Entry]\n")
        subprocess.run(["bash", str(script), "es_CO.UTF-8", str(raiz)], check=True, capture_output=True)
        skel = raiz / "etc" / "skel"
        self.assertIn("DOWNLOAD=Descargas", (raiz / "etc" / "xdg" / "user-dirs.defaults").read_text())
        for nombre in ("Descargas", "Documentos", "Imágenes", "Escritorio", "Música", "Vídeos", "Público"):
            self.assertTrue((skel / nombre).is_dir(), nombre)
        self.assertFalse((skel / "Desktop").exists(), "nada en inglés")
        self.assertTrue((skel / "Escritorio" / "instalar.desktop").exists(), "lo del escritorio pasa a Escritorio")
        # y el agente las encuentra igual que en una casa de verdad
        self.assertEqual(herramientas.carpeta_de("DOWNLOAD", skel), skel.resolve() / "Descargas")
        # en otro idioma, no toca nada
        otra = pathlib.Path(tempfile.mkdtemp(prefix="raiz-"))
        subprocess.run(["bash", str(script), "en_US.UTF-8", str(otra)], check=True, capture_output=True)
        self.assertEqual(list(otra.iterdir()), [])

    def test_ningun_nombre_de_carpeta_pegado_a_mano(self):
        # nada de «casa / "Descargas"» o «~/Público»: siempre por carpeta_de / ruta_normal (user-dirs.dirs)
        nombres = "Descargas|Documentos|Imágenes|Escritorio|Música|Vídeos|Público|Plantillas"
        malo = re.compile(rf'/\s*["\'](?:{nombres})["\']|["\']~/(?:{nombres})')
        for archivo in pathlib.Path(__file__).parent.glob("*.py"):
            if archivo.name.startswith(("prueba_", "test_")) or archivo.name == "dobles.py":
                continue
            for n, linea in enumerate(archivo.read_text().splitlines(), 1):
                if malo.search(linea.split("#")[0]):
                    self.fail(f"{archivo.name}:{n}: carpeta escrita a mano: {linea.strip()}")


if __name__ == "__main__":
    unittest.main()
