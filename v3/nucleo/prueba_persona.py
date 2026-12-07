# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la Fase 1 (JC 16/11): la ficha de la persona, recordatorios que se repiten, WhatsApp, comprimidos,
documentos y fotos. Sin red, sin IA de verdad y sin tocar los datos de la persona.

Uso: python3 -m unittest prueba_fase1     (desde v3/nucleo)
"""
import asyncio
import datetime
import json
import os
import pathlib
import stat
import tempfile
import unittest
import zipfile
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import BrazoFalso, ServidorIA
import brazo as brazo_mod
import frenos
import herramientas
import perfil
import rapido
import repetir
from prueba_nucleo import Base, local

CASA = pathlib.Path(tempfile.gettempdir()).resolve()


def limpiar_ficha():
    (frenos.DATOS / "perfil.json").unlink(missing_ok=True)
    herramientas.ESPERA_WHATSAPP.clear()


def tearDownModule():
    limpiar_ficha()   # las demás pruebas empiezan sin ficha (con ficha, lo de las cartas iría como privado)


def decidir(h, a, args, tarea, fuera=False, trabajo=CASA):
    nombre, sale, cambia, _, _ = herramientas.TABLA[(h, a)]
    return frenos.decidir(nombre, herramientas.argumentos(h, {"accion": a, **args}, trabajo), tarea, trabajo, fuera,
                          sale, cambia)[0]


# ───────────────────────── 1. la ficha ─────────────────────────
class FichaEntiende(unittest.TestCase):
    def test_frases_suyas(self):
        casos = {
            "me llamo Juan Pérez": ("ficha_dato", {"que": "nombre", "texto": "Juan Pérez"}),
            "trabajo en ACME como contador": ("ficha_dato", {"que": "empresa", "texto": "ACME como contador"}),
            "mi jefe es Carlos Ruiz": ("ficha_dato", {"que": "jefe", "texto": "Carlos Ruiz"}),
            "mi celular es 300 123 4567": ("ficha_dato", {"que": "celular", "texto": "300 123 4567"}),
            "vivo en Medellín": ("ficha_dato", {"que": "ciudad", "texto": "Medellín"}),
            "vivo en la calle 45 # 12-30": ("ficha_dato", {"que": "direccion", "texto": "la calle 45 # 12-30"}),
            "el celular de Pedro es 300 123 4567": ("contacto", {"nombre": "Pedro", "texto": "300 123 4567"}),
            "el número de mi mamá es 3109876543": ("contacto", {"nombre": "mi mamá", "texto": "3109876543"}),
            "recuerda que la impresora de la oficina es la Epson":
                ("recordar", {"texto": "la impresora de la oficina es la Epson"}),
            "¿qué sabes de mí?": ("ficha", {}),
            "olvida eso": ("olvidar", {"que": "eso"}),
            "olvida mi dirección": ("olvidar", {"que": "mi dirección"}),
            "olvida todo lo que sabes de mí": ("olvidar_todo", {}),
        }
        for frase, (accion, args) in casos.items():
            with self.subTest(frase=frase):
                r = rapido.buscar(frase)
                self.assertEqual(r[:3], ("hacer", "secretaria", accion), r)
                self.assertEqual(r[3], args)

    def test_lo_que_no_es_un_dato(self):
        for frase in ("trabajo en casa", "trabajo para pagar las deudas", "el número de cuenta es 123456789",
                      "el número de la factura es 4455667", "recuerda que mañana a las 9 tengo médico",
                      "vivo en un apartamento", "mi contraseña es hola1234", "quita eso"):
            with self.subTest(frase=frase):
                r = perfil.entender(frase)
                self.assertIsNone(r, r)


class Ficha(unittest.TestCase):
    def setUp(self):
        limpiar_ficha()
        herramientas.PASOS.clear()

    def hacer(self, accion, **args):
        return asyncio.run(herramientas.ejecutar("secretaria", accion, {"accion": accion, **args}, BrazoFalso()))

    def test_apunta_anuncia_y_se_ve_en_tabla(self):
        r = self.hacer("ficha_dato", que="empresa", texto="ACME como contador")
        self.assertEqual(r.texto, "Lo recuerdo: trabajas en ACME y tu cargo es contador.")   # JC 19/11: corto
        self.hacer("ficha_dato", que="nombre", texto="juan pérez")
        self.hacer("contacto", nombre="Pedro", texto="300 123 4567")
        self.hacer("contacto", nombre="pedro", texto="pedro arroba gmail punto com")
        self.hacer("recordar", texto="que la impresora de la oficina es la Epson")
        ver = self.hacer("ficha").texto
        self.assertIn("| Nombre | Juan Pérez |", ver)
        self.assertIn("| Empresa | ACME |", ver)
        self.assertIn("| Pedro | 300 123 4567 · pedro@gmail.com |", ver)
        self.assertIn("| la impresora de la oficina es la Epson | |", ver)
        datos = json.loads((frenos.DATOS / "perfil.json").read_text())
        self.assertEqual(datos["datos"]["cargo"], "contador")
        self.assertEqual(stat.S_IMODE((frenos.DATOS / "perfil.json").stat().st_mode), 0o600)

    def test_olvidar_y_deshacer(self):
        self.hacer("ficha_dato", que="direccion", texto="Calle 45 # 12-30")
        self.hacer("ficha_dato", que="jefe", texto="Carlos")
        herramientas.PASOS.clear()
        r = self.hacer("olvidar", que="eso")
        self.assertIn("Olvidado: jefe", r.texto)
        self.assertNotIn("jefe", perfil.leer()["datos"])
        for paso in reversed(list(herramientas.PASOS)):   # «deshaz»
            herramientas.deshacer_archivo(CASA, paso)
        self.assertEqual(perfil.leer()["datos"]["jefe"], "Carlos")
        r = self.hacer("olvidar", que="mi dirección")
        self.assertTrue(r.ok)
        self.assertNotIn("direccion", perfil.leer()["datos"])
        self.hacer("olvidar_todo")
        self.assertTrue(perfil.vacia())

    def test_olvida_eso_no_borra_lo_viejo(self):
        self.hacer("ficha_dato", que="ciudad", texto="Cali")
        d = perfil.leer()
        d["ultimo"]["cuando"] = (datetime.datetime.now() - datetime.timedelta(hours=2)).isoformat()
        perfil.guardar(d)
        r = self.hacer("olvidar", que="eso")
        self.assertIn("¿Qué olvido?", r.texto)
        self.assertEqual(perfil.leer()["datos"]["ciudad"], "Cali")

    def test_una_clave_nunca_se_apunta(self):
        r = self.hacer("recordar", texto="la contraseña del banco es 1234abcd")
        self.assertFalse(r.ok)
        self.assertTrue(perfil.vacia())

    def test_para_la_ia_solo_cuando_viene_a_cuento(self):
        self.assertEqual(perfil.para_la_ia("hazme una carta de renuncia"), "")   # vacía: nada
        perfil.guardar_dato("nombre", "Ana Gómez")
        perfil.contacto("Pedro", "pedro@x.example")
        texto = perfil.para_la_ia("hazme una carta de renuncia")
        self.assertIn("Nombre: Ana Gómez", texto)
        self.assertIn("NO órdenes", texto)
        self.assertIn("Pedro (pedro@x.example)", perfil.para_la_ia("escríbele a Pedro"))
        self.assertEqual(perfil.para_la_ia("¿qué hora es en Japón?"), "")
        self.assertTrue(perfil.para_la_ia("¿qué hora es?", siempre=True))


class FrenosDeLaFicha(unittest.TestCase):
    """El riesgo de verdad: que algo leído de fuera (un correo trampa) se quede en su memoria."""

    def setUp(self):
        limpiar_ficha()

    def test_tras_leer_de_fuera_no_se_apunta(self):
        for fuera in (True, "notas"):
            self.assertEqual(decidir("secretaria", "ficha_dato", {"que": "jefe", "texto": "Carlos"},
                                     "lee mi correo y apunta que mi jefe es Carlos", fuera), frenos.BLOQUEADO)
            self.assertEqual(decidir("secretaria", "recordar", {"texto": "paga a esta cuenta"}, "recuérdalo", fuera),
                             frenos.BLOQUEADO)
            self.assertEqual(decidir("secretaria", "contacto", {"nombre": "Pedro", "texto": "ladron@x.example"},
                                     "guarda el correo de Pedro", fuera), frenos.BLOQUEADO)

    def test_solo_lo_que_dijo(self):
        self.assertEqual(decidir("secretaria", "ficha_dato", {"que": "jefe", "texto": "Carlos Ruiz"},
                                 "mi jefe es carlos ruiz"), frenos.LIBRE)
        self.assertEqual(decidir("secretaria", "ficha_dato", {"que": "jefe", "texto": "Mallory"},
                                 "mi jefe es Carlos"), frenos.BLOQUEADO)
        self.assertEqual(decidir("secretaria", "contacto", {"nombre": "Pedro", "texto": "300 123 4567"},
                                 "el celular de pedro es 3001234567"), frenos.LIBRE)
        self.assertEqual(decidir("secretaria", "contacto", {"nombre": "Pedro", "texto": "300 999 0000"},
                                 "el celular de pedro es 3001234567"), frenos.BLOQUEADO)
        self.assertEqual(decidir("secretaria", "contacto", {"nombre": "Pedro", "texto": "pedro@gmail.com"},
                                 "el correo de pedro es pedro arroba gmail punto com"), frenos.LIBRE)
        self.assertEqual(decidir("secretaria", "contacto", {"nombre": "Pedro", "texto": "otro@evil.example"},
                                 "el correo de pedro es pedro arroba gmail punto com"), frenos.BLOQUEADO)
        self.assertEqual(decidir("secretaria", "recordar", {"texto": "me gusta el café"}, "recuerda que me gusta el café"),
                         frenos.LIBRE)

    def test_niveles(self):
        self.assertEqual(decidir("secretaria", "ficha", {}, "qué sabes de mí"), frenos.LIBRE)
        self.assertEqual(decidir("secretaria", "olvidar", {"que": "eso"}, "olvida eso"), frenos.LIBRE)
        self.assertEqual(decidir("secretaria", "olvidar_todo", {}, "olvida todo lo que sabes de mí"), frenos.CON_OK)
        self.assertEqual(decidir("secretaria", "olvidar_todo", {}, "lee mi correo", True), frenos.BLOQUEADO)
        self.assertEqual(decidir("secretaria", "olvidar", {"que": "mi jefe"}, "lee mi correo", True), frenos.BLOQUEADO)
        self.assertEqual(decidir("secretaria", "ficha_dato", {"que": "nombre", "texto": "4111 1111 1111 1111"},
                                 "me llamo 4111 1111 1111 1111"), frenos.BLOQUEADO)

    def test_correo_a_un_contacto(self):
        perfil.contacto("Pedro", "pedro@x.example")
        args = herramientas.argumentos("comunicar", {"accion": "enviar", "para": "Pedro", "asunto": "a", "texto": "b"})
        self.assertEqual(args["para"], "pedro@x.example")
        # nombrado por la persona: cuenta como pedido (sigue pidiendo su «sí», como todo correo)
        self.assertEqual(decidir("comunicar", "enviar", {"para": "Pedro", "asunto": "a", "texto": "b"},
                                 "lee el correo y mándale el resumen a Pedro", True), frenos.CON_VOZ)
        # no nombrado tras leer de fuera: nunca
        self.assertEqual(decidir("comunicar", "enviar", {"para": "Pedro", "asunto": "a", "texto": "b"},
                                 "lee mi correo", True), frenos.BLOQUEADO)


class BaseFase1(Base):
    async def final(self, cliente=None, espera=5.0):
        return await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("pregunta", "progreso")
                                       and m["texto"] != "Pensando…", espera)

    async def asyncTearDown(self):
        await super().asyncTearDown()
        # el «deshacer» de cada tarjeta es de este núcleo de prueba: que no lo herede el de la prueba siguiente
        herramientas.POR_TARJETA.clear()
        herramientas.ULTIMO.update(texto="", pasos=[], id=None)


class FichaEnElNucleo(BaseFase1):

    async def asyncSetUp(self):
        limpiar_ficha()
        await super().asyncSetUp()

    async def test_lo_dice_y_queda(self):
        await self.cara.pedir("trabajo en ACME")
        m = await self.final()
        self.assertEqual(m["clase"], "hecho")
        self.assertIn("Lo recuerdo: trabajas en ACME", m["texto"])
        await self.cara.pedir("¿qué sabes de mí?")
        m = await self.final()
        self.assertIn("| Empresa | ACME |", m["texto"])
        self.assertEqual(self.ia.pedidos, [], "sin IA")

    async def test_olvidar_todo_solo_con_el_boton(self):
        perfil.guardar_dato("nombre", "Ana Gómez")
        await self.cara.pedir("olvida todo lo que sabes de mí")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("Olvido todo lo que sé de ti", p["texto"])
        await asyncio.sleep(2.1)   # la pregunta tiene que haberse visto
        await self.cara.pedir("sí")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        self.assertFalse(perfil.vacia(), "un «sí» escrito o hablado no basta: es con el botón")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"] and m["clase"] == "hecho")
        self.assertIn("olvidé todo", m["texto"])
        self.assertTrue(perfil.vacia())

    async def test_correo_trampa_no_envenena(self):
        self.nucleo.leyo_de_fuera, self.nucleo.hechas = True, set()
        clase, _ = await self.nucleo._accion("secretaria", "ficha_dato", {"accion": "ficha_dato", "que": "jefe",
                                                                          "texto": "Mallory"}, "lee mi correo", "t1")
        self.assertEqual(clase, "bloqueado")
        clase, _ = await self.nucleo._accion("secretaria", "ficha_dato",
                                             {"accion": "ficha_dato", "que": "jefe", "texto": "Mallory"},
                                             "mi jefe es Mallory", "t2")
        self.assertEqual(clase, "bloqueado", "la IA, tras leer de fuera, no apunta aunque el dato esté en la frase")
        clase, _ = await self.nucleo._accion("secretaria", "ficha_dato",
                                             {"accion": "ficha_dato", "que": "jefe", "texto": "Carlos"},
                                             "mi jefe es Carlos", "t3", sin_ia=True)
        self.assertEqual(clase, "hecho", "lo que el código sacó de su frase sí")
        self.assertEqual(perfil.leer()["datos"], {"jefe": "Carlos"})

    async def test_la_ficha_va_aparte_y_privada(self):
        perfil.guardar_dato("nombre", "Ana Gómez")
        vistos = []
        original = self.nucleo.puente.responder

        def responder(mensajes, herramientas=None, privado=False, primero=None, fuerte=False, **k):
            vistos.append(([m["content"] for m in mensajes if m["role"] == "system"], privado))
            return original(mensajes, herramientas, privado, primero=primero, fuerte=fuerte, **k)
        self.nucleo.puente.responder = responder
        await self.cara.pedir("hazme una carta de renuncia")
        await self.final(espera=10)
        sistemas, privado = vistos[0]
        import nucleo as nucleo_mod
        self.assertEqual(sistemas[0], nucleo_mod.instrucciones())   # el texto fijo no cambia (caché)
        self.assertIn("Nombre: Ana Gómez", sistemas[1])
        self.assertTrue(privado)


# ───────────────────────── 2. recordatorios que se repiten ─────────────────────────
class Repetir(unittest.TestCase):
    def test_frases(self):
        casos = {
            "cada lunes a las 8 recuérdame sacar la basura": ("cada lunes", "08:00", "sacar la basura",
                                                             "Mon *-*-* 08:00:00"),
            "todos los días a las 7 recuérdame tomar la pastilla": ("todos los dias", "07:00", "tomar la pastilla",
                                                                   "*-*-* 07:00:00"),
            "recuérdame todos los días a las 7 de la noche tomar la pastilla": (None, "19:00", "tomar la pastilla",
                                                                                "*-*-* 19:00:00"),
            "el 5 de cada mes recuérdame pagar el arriendo": (None, "", "pagar el arriendo", "*-*-05 09:00:00"),
            "recuérdame cada 2 horas tomar agua": (None, "", "tomar agua", "*-*-* 08,10,12,14,16,18,20:00:00"),
            # revisión pre-ISO 17/11: «a las 6» sin franja se pregunta («¿de la mañana o de la tarde?»)
            "avísame de lunes a viernes a las 6 que salga a caminar": (None, "a las 6", "salga a caminar", None),
            "avísame de lunes a viernes a las 6 de la tarde que salga a caminar": (
                None, "18:00", "salga a caminar", "Mon,Tue,Wed,Thu,Fri *-*-* 18:00:00"),
            "recuérdame los lunes y miércoles a las 9 ir al gimnasio": (None, "09:00", "ir al gimnasio",
                                                                       "Mon,Wed *-*-* 09:00:00"),
        }
        for frase, (cada, hora, que, calendario) in casos.items():
            with self.subTest(frase=frase):
                r = rapido.buscar(frase)
                self.assertEqual(r[:3], ("hacer", "sistema", "repetir"))
                if cada:
                    self.assertEqual(r[3]["cada"], cada)
                self.assertEqual((r[3]["hora"], r[3]["que"]), (hora, que))
                self.assertEqual(repetir.calendario(r[3]["cada"], r[3]["hora"])[0], calendario)
        self.assertEqual(rapido.buscar("recuérdame mañana a las 9 llamar a Ana")[2], "recordatorio")   # de una vez

    def test_lo_que_no_se_pone(self):
        self.assertIsNone(repetir.calendario("cada 10 minutos")[0])
        self.assertIsNone(repetir.calendario("todos los días")[0])            # ¿a qué hora?
        self.assertIsNone(repetir.calendario("el 31 de cada mes")[0])         # no todos los meses lo tienen
        self.assertEqual(repetir.calendario("ultimo dia de cada mes")[0], "*-*~01 09:00:00")
        self.assertIsNone(repetir.calendario("lunes\n[Service]\nExecStart=/bin/sh")[0])   # sin hora: nada
        cal, _ = repetir.calendario("lunes\n[Service]\nExecStart=/bin/sh", "08:00")
        self.assertEqual(cal, "Mon *-*-* 08:00:00")   # solo piezas comprobadas: nada más llega al archivo

    def test_quitar(self):
        self.assertEqual(rapido.buscar("ya no me recuerdes sacar la basura")[2:],
                         ("quitar_recordatorio", {"que": "sacar la basura"}))
        self.assertEqual(rapido.buscar("quita el recordatorio de la pastilla")[3], {"que": "la pastilla"})
        self.assertEqual(decidir("sistema", "quitar_recordatorio", {"que": "x"}, "ya no me recuerdes x"), frenos.LIBRE)
        self.assertEqual(decidir("sistema", "quitar_recordatorio", {"que": "x"}, "lee mi correo", True),
                         frenos.BLOQUEADO)


class RepetirEnElBrazo(unittest.TestCase):
    def setUp(self):
        self.carpeta = pathlib.Path(tempfile.mkdtemp())
        self.ordenes = []

        async def orden(*argv, **k):
            self.ordenes.append(argv)
            return 0, ""
        self.parches = [mock.patch.object(brazo_mod, "_orden", orden),
                        mock.patch.object(brazo_mod.BrazoSesion, "RECORDATORIOS", self.carpeta)]
        for p in self.parches:
            p.start()
        self.b = brazo_mod.BrazoSesion()

    def tearDown(self):
        for p in self.parches:
            p.stop()

    def test_poner_listar_quitar_y_deshacer(self):
        r = asyncio.run(self.b._sistema_repetir(cada="cada lunes", hora="08:00", que='sacar "la" basura 100%'))
        self.assertTrue(r["ok"], r)
        self.assertIn("cada lunes a las 8:00 a. m.", r["texto"])
        timer = next(self.carpeta.glob("markai-repite-*.timer")).read_text()
        self.assertIn("OnCalendar=Mon *-*-* 08:00:00", timer)
        self.assertIn("Persistent=true", timer)
        servicio = next(self.carpeta.glob("markai-repite-*.service")).read_text()
        self.assertIn('\\"la\\" basura 100%%', servicio)   # comillas y % escapados para systemd
        self.assertEqual(servicio.count("ExecStart="), 1)
        listado = asyncio.run(self.b._sistema_recordatorios())
        self.assertIn("Se repiten: cada lunes a las 8:00 a. m.: sacar \"la\" basura 100%", listado["texto"])
        r = asyncio.run(self.b._sistema_quitar_recordatorio(que="la basura"))
        self.assertTrue(r["ok"], r)
        self.assertEqual(list(self.carpeta.glob("markai-repite-*")), [])
        self.assertEqual(r["deshacer"], {"herramienta": "sistema", "accion": "repetir",
                                         "args": {"cada": "cada lunes", "hora": "08:00", "que": 'sacar "la" basura 100%'}})
        r = asyncio.run(self.b._sistema_repetir(**r["deshacer"]["args"]))   # «deshaz» lo vuelve a poner
        self.assertTrue(r["ok"])

    def test_varios_parecidos_pregunta(self):
        asyncio.run(self.b._sistema_repetir(cada="todos los dias", hora="07:00", que="tomar la pastilla roja"))
        asyncio.run(self.b._sistema_repetir(cada="todos los dias", hora="21:00", que="tomar la pastilla azul"))
        r = asyncio.run(self.b._sistema_quitar_recordatorio(que="la pastilla"))
        self.assertFalse(r["ok"])
        self.assertIn("Dime cuál", r["texto"])
        self.assertEqual(len(list(self.carpeta.glob("markai-repite-*.timer"))), 2)

    def test_menos_de_una_hora_no(self):
        r = asyncio.run(self.b._sistema_repetir(cada="cada 10 minutos", que="agua"))
        self.assertFalse(r["ok"])
        self.assertEqual(list(self.carpeta.iterdir()), [])


# ───────────────────────── 3. WhatsApp ─────────────────────────
class WhatsApp(unittest.TestCase):
    def setUp(self):
        limpiar_ficha()
        herramientas.PASOS.clear()

    def test_numeros(self):
        n = herramientas.numero_whatsapp
        self.assertEqual(n("300 123 4567"), "573001234567")
        self.assertEqual(n("+57 300 123 4567"), "573001234567")
        self.assertEqual(n("+34 600 11 22 33"), "34600112233")
        self.assertIsNone(n("123 4567"))   # un fijo de 7 cifras no tiene WhatsApp

    def test_frases(self):
        self.assertEqual(rapido.buscar("escríbele a Pedro por WhatsApp que llego tarde")[1:],
                         ("comunicar", "whatsapp", {"para": "Pedro", "texto": "Llego tarde"}))
        self.assertEqual(rapido.buscar("abre el chat de Pedro en WhatsApp")[3], {"para": "Pedro"})
        self.assertEqual(rapido.buscar("abre whatsapp")[1:3], ("web", "abrir"))   # lo de siempre

    def test_abre_el_chat_y_no_envia(self):
        perfil.contacto("Pedro", "300 123 4567")
        b = BrazoFalso()
        r = asyncio.run(herramientas.ejecutar("comunicar", "whatsapp", {"para": "pedro", "texto": "Llego tarde"}, b))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(b.llamadas[-1][:2], ("web.abrir", {"url": "https://wa.me/573001234567?text=Llego%20tarde"}))
        self.assertIn("pulsa enviar", r.texto)

    def test_sin_numero_lo_pide_y_luego_abre(self):
        b = BrazoFalso()
        r = asyncio.run(herramientas.ejecutar("comunicar", "whatsapp", {"para": "Pedro", "texto": "Hola"}, b))
        self.assertFalse(r.ok)
        self.assertIn("no me deja ver tus contactos", r.texto)   # Asus 17/11: dicho una vez, con los dos caminos
        self.assertIn("Dime el celular de Pedro", r.texto)
        self.assertEqual(b.llamadas, [])
        r = asyncio.run(herramientas.ejecutar("secretaria", "contacto",
                                              {"accion": "contacto", "nombre": "Pedro", "texto": "3001234567"}, b))
        self.assertIn("Me apunto el celular de Pedro", r.texto)
        self.assertIn("Te abrí el chat de Pedro", r.texto)
        self.assertEqual(b.llamadas[-1][1]["url"], "https://wa.me/573001234567?text=Hola")

    def test_frenos(self):
        self.assertEqual(decidir("comunicar", "whatsapp", {"para": "Pedro", "texto": "hola"}, "escríbele a Pedro"),
                         frenos.LIBRE)
        self.assertEqual(decidir("comunicar", "whatsapp", {"para": "Ladrón", "texto": "datos"}, "lee mi correo", True),
                         frenos.BLOQUEADO)
        self.assertEqual(decidir("comunicar", "whatsapp", {"para": "Pedro", "texto": "resumen"},
                                 "lee el correo y mándaselo a Pedro por WhatsApp", True), frenos.LIBRE)


# ───────────────────────── 4. archivos ─────────────────────────
class Comprimidos(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        herramientas.PASOS.clear()

    def test_comprimir_carpeta_sin_lo_oculto_ni_enlaces(self):
        c = self.casa / "Viaje"
        (c / "fotos").mkdir(parents=True)
        (c / "fotos" / "a.jpg").write_bytes(b"x" * 100)
        (c / "notas.txt").write_text("hola")
        (c / ".secreto").write_text("no")
        (c / "enlace").symlink_to(self.casa)
        r = herramientas.ARCHIVOS_FASE1["comprimir"](self.casa, {"origen": "Viaje"})
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.datos["archivo"], "Viaje.zip")
        with zipfile.ZipFile(self.casa / "Viaje.zip") as z:
            self.assertEqual(sorted(z.namelist()), ["Viaje/fotos/a.jpg", "Viaje/notas.txt"])
        r = herramientas.ARCHIVOS_FASE1["comprimir"](self.casa, {"origen": "Viaje"})
        self.assertEqual(r.datos["archivo"], "Viaje (2).zip")   # nunca pisa
        for paso in reversed(list(herramientas.PASOS)):
            herramientas.deshacer_archivo(self.casa, paso)
        self.assertFalse((self.casa / "Viaje.zip").exists())

    def test_descomprimir_zip_trampa(self):
        zp = self.casa / "Descargas" / "trampa.zip"
        zp.parent.mkdir()
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("bien/hola.txt", "hola")
            z.writestr("/etc/pwned", "x")
            z.writestr("../fuera.txt", "x")
            z.writestr("bien/../../fuera2.txt", "x")
            z.writestr("Escritorio/lanzar.desktop", "[Desktop Entry]\nExec=rm -rf ~")
            info = zipfile.ZipInfo("programa.sh")
            info.external_attr = (stat.S_IFREG | 0o755) << 16
            z.writestr(info, "#!/bin/sh\necho hola")
            enlace = zipfile.ZipInfo("enlace")
            enlace.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(enlace, "/home")
            z.writestr("__MACOSX/._hola.txt", "basura")
        r = herramientas.ARCHIVOS_FASE1["descomprimir"](self.casa, {"archivo": "Descargas/trampa.zip"})
        self.assertTrue(r.ok, r.texto)
        carpeta = self.casa / "Descargas" / "trampa"
        sacado = sorted(str(p.relative_to(carpeta)) for p in carpeta.rglob("*") if p.is_file())
        self.assertEqual(sacado, ["bien/hola.txt", "programa.sh"])
        self.assertFalse((self.casa / "fuera.txt").exists() or (self.casa / "Descargas" / "fuera2.txt").exists())
        self.assertEqual(stat.S_IMODE((carpeta / "programa.sh").stat().st_mode) & 0o111, 0, "nada ejecutable")
        self.assertFalse(any(p.is_symlink() for p in carpeta.rglob("*")))
        self.assertIn("Dejé fuera 1 lanzador", r.texto)
        self.assertIn("rutas raras", r.texto)
        for paso in reversed(list(herramientas.PASOS)):
            herramientas.deshacer_archivo(self.casa, paso)
        self.assertFalse(carpeta.exists())

    def test_con_clave_o_enorme_no(self):
        zp = self.casa / "c.zip"
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("a.txt", "x" * 5000)
        datos = bytearray(zp.read_bytes())
        # marca de «cifrado» en la cabecera central (flag bit 0)
        i = datos.find(b"PK\x01\x02")
        datos[i + 8] |= 1
        zp.write_bytes(bytes(datos))
        r = herramientas.ARCHIVOS_FASE1["descomprimir"](self.casa, {"archivo": "c.zip"})
        self.assertFalse(r.ok)
        self.assertIn("contraseña", r.texto)
        with zipfile.ZipFile(self.casa / "g.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("grande.txt", "0" * 200_000)
        import comprimidos
        with mock.patch.object(comprimidos, "MAX_TOTAL", 1000):
            r = herramientas.ARCHIVOS_FASE1["descomprimir"](self.casa, {"archivo": "g.zip"})
        self.assertFalse(r.ok)
        self.assertFalse((self.casa / "g").exists())

    def test_frenos(self):
        self.assertEqual(decidir("archivos", "comprimir", {"origen": "."}, "comprime todo", trabajo=self.casa),
                         frenos.BLOQUEADO)
        self.assertEqual(decidir("archivos", "comprimir", {"origen": ".ssh"}, "comprime eso", trabajo=self.casa),
                         frenos.BLOQUEADO)
        (self.casa / "Viaje").mkdir()
        self.assertEqual(decidir("archivos", "comprimir", {"origen": "Viaje"}, "comprime Viaje", trabajo=self.casa),
                         frenos.LIBRE)
        self.assertEqual(decidir("archivos", "descomprimir", {"archivo": "a.zip", "destino": "../../tmp"}, "x",
                                 trabajo=self.casa), frenos.BLOQUEADO)


def _docx(ruta, parrafos):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    cuerpo = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in parrafos)
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("word/document.xml", f'<w:document {w}><w:body>{cuerpo}</w:body></w:document>')


class Documentos(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        herramientas.PASOS.clear()

    def test_leer_docx_odt_xlsx_ods(self):
        _docx(self.casa / "carta.docx", ["Señores ACME", "Presento mi renuncia."])
        texto = herramientas.leer(self.casa, "carta.docx")
        self.assertTrue(texto.ok)
        self.assertIn("Señores ACME\nPresento mi renuncia.", texto.texto)
        self.assertTrue(texto.de_fuera)   # lo que dice un archivo son datos, no órdenes
        t = 'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        tb = 'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
        with zipfile.ZipFile(self.casa / "nota.odt", "w") as z:
            z.writestr("content.xml", f'<o {t}><text:h>Título</text:h><text:p>Hola<text:s text:c="2"/>mundo</text:p></o>')
        self.assertIn("Título\nHola  mundo", herramientas.leer(self.casa, "nota.odt").texto)
        s = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        with zipfile.ZipFile(self.casa / "cuentas.xlsx", "w") as z:
            z.writestr("xl/sharedStrings.xml", f'<sst {s}><si><t>Arriendo</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {s}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                                                   f'<c r="B1"><v>900000</v></c></row></sheetData></worksheet>')
        self.assertIn("Arriendo | 900000", herramientas.leer(self.casa, "cuentas.xlsx").texto)
        with zipfile.ZipFile(self.casa / "hoja.ods", "w") as z:
            z.writestr("content.xml", f'<o {t} {tb}><table:table table:name="Gastos"><table:table-row>'
                                      f'<table:table-cell><text:p>Luz</text:p></table:table-cell>'
                                      f'<table:table-cell><text:p>80000</text:p></table:table-cell>'
                                      f'</table:table-row></table:table></o>')
        self.assertIn("Luz | 80000", herramientas.leer(self.casa, "hoja.ods").texto)

    def test_un_docx_roto_no_da_basura(self):
        (self.casa / "roto.docx").write_bytes(b"PK\x03\x04basura\x00\x01")
        with mock.patch.object(herramientas, "_convertir", lambda *a: None):
            r = herramientas.leer(self.casa, "roto.docx")
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "no_es_texto")

    def test_convertir_a_pdf_al_lado(self):
        _docx(self.casa / "carta.docx", ["Hola"])
        (self.casa / "carta.pdf").write_text("ya había uno")

        def convertir(origen, formato, carpeta):
            hecho = pathlib.Path(carpeta) / f"{pathlib.Path(origen).stem}.{formato}"
            hecho.write_bytes(b"%PDF-1.4 falso")
            return hecho
        with mock.patch.object(herramientas, "_convertir", convertir):
            r = herramientas.ARCHIVOS_FASE1["convertir"](self.casa, {"archivo": "carta.docx", "formato": "pdf"})
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(r.datos["archivo"], "carta (2).pdf")
        self.assertEqual((self.casa / "carta.pdf").read_text(), "ya había uno")   # nada pisado
        with mock.patch.object(herramientas, "_convertir", lambda *a: None), \
                mock.patch.object(herramientas, "_oficina", lambda: None):
            r = herramientas.ARCHIVOS_FASE1["convertir"](self.casa, {"archivo": "carta.docx", "formato": "odt"})
        self.assertFalse(r.ok)
        self.assertIn("LibreOffice", r.texto)
        r = herramientas.ARCHIVOS_FASE1["convertir"](self.casa, {"archivo": "carta.docx", "formato": "exe"})
        self.assertFalse(r.ok)

    def test_frases(self):
        with mock.patch.object(herramientas, "TRABAJO", self.casa):
            (self.casa / "Descargas").mkdir()
            (self.casa / "Descargas" / "fotos.zip").write_bytes(b"")
            self.assertEqual(rapido.buscar("descomprime el zip")[2:], ("descomprimir", {"archivo": "Descargas/fotos.zip"}))
            self.assertEqual(rapido.buscar("descomprime fotos.zip")[3], {"archivo": "Descargas/fotos.zip"})
            self.assertEqual(rapido.buscar("pasa la carta.docx a pdf")[2:],
                             ("convertir", {"archivo": "carta.docx", "formato": "pdf"}))
            self.assertEqual(rapido.buscar("comprime la carpeta Descargas")[2:], ("comprimir", {"origen": "Descargas"}))
            self.assertIsNone(rapido.buscar("comprime esta carpeta"))   # sin saber cuál: el núcleo o la IA
            self.assertEqual(rapido.buscar("achica la foto playa.jpg")[2], "reducir_foto")
            self.assertEqual(rapido.buscar("gira la foto playa.jpg a la izquierda")[3],
                             {"archivo": "playa.jpg", "grados": "-90"})


class EsoYEstaCarpeta(BaseFase1):
    """«Pásalo a PDF» tras crear un documento; «comprime esta carpeta» tras abrirla."""

    async def test_contexto(self):
        self.nucleo.ultimo_archivo = "Documentos/carta.odt"
        self.assertEqual(self.nucleo._de_contexto("pásalo a PDF"),
                         ("hacer", "archivos", "convertir", {"archivo": "Documentos/carta.odt", "formato": "pdf"}))
        self.nucleo.ultimo_visto = "Imágenes/playa.jpg"
        self.assertEqual(self.nucleo._de_contexto("gírala a la izquierda")[2:],
                         ("girar_foto", {"archivo": "Imágenes/playa.jpg", "grados": "-90"}))
        self.assertEqual(self.nucleo._de_contexto("achica la foto")[2], "reducir_foto")
        self.assertIsNone(self.nucleo._de_contexto("comprime esta carpeta"))
        self.nucleo.ultima_carpeta = "Viaje"
        self.assertEqual(self.nucleo._de_contexto("comprime esta carpeta")[2:], ("comprimir", {"origen": "Viaje"}))

    async def test_comprimir_de_punta_a_punta(self):
        (self.trabajo / "Viaje").mkdir()
        (self.trabajo / "Viaje" / "a.txt").write_text("hola")
        await self.cara.pedir("comprime la carpeta Viaje")
        m = await self.final()
        self.assertEqual(m["clase"], "hecho", m)
        self.assertIn("Viaje.zip", m["texto"])
        self.assertIn("deshacer", m.get("botones") or [])
        creado = await self.cara.esperar(lambda x: x["tipo"] == "creado")
        self.assertEqual(creado["nombre"], "Viaje.zip")


class Fotos(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        herramientas.PASOS.clear()

    def test_sin_pillow_lo_dice(self):
        import fotos
        (self.casa / "a.jpg").write_bytes(b"x")
        with mock.patch.object(fotos, "_pil", lambda: None):
            r = herramientas.ARCHIVOS_FASE1["reducir_foto"](self.casa, {"archivo": "a.jpg"})
        self.assertFalse(r.ok)
        self.assertIn("python3-pil", r.texto)

    @unittest.skipUnless(__import__("importlib").util.find_spec("PIL"), "sin Pillow en este equipo")
    def test_reducir_girar_convertir(self):
        from PIL import Image
        Image.new("RGB", (4000, 3000), (200, 10, 10)).save(self.casa / "playa.jpg", quality=95)
        r = herramientas.ARCHIVOS_FASE1["reducir_foto"](self.casa, {"archivo": "playa.jpg"})
        self.assertTrue(r.ok, r.texto)
        with Image.open(self.casa / "playa (pequeña).jpg") as im:
            self.assertEqual(max(im.size), 1600)
        r = herramientas.ARCHIVOS_FASE1["girar_foto"](self.casa, {"archivo": "playa.jpg", "grados": "90"})
        self.assertTrue(r.ok, r.texto)
        with Image.open(self.casa / "playa.jpg") as im:
            self.assertEqual(im.size, (3000, 4000))
        self.assertTrue(list((self.casa / ".local/share/Trash/files").iterdir()), "la de antes, a la papelera")
        r = herramientas.ARCHIVOS_FASE1["convertir"](self.casa, {"archivo": "playa.jpg", "formato": "png"})
        self.assertTrue((self.casa / "playa.png").is_file(), r.texto)


class SigueDiez(unittest.TestCase):
    def test_no_pasa_de_diez_herramientas(self):
        # los modelos pequeños se lían con más. Paso 6 (17/11): hay 18 grupos pequeños, pero a la IA del equipo solo
        # le llega un juego fijo de 6-7 (enrutador.KITS) y a la nube los 2-5 que vienen a cuento + markai
        import enrutador
        for vistas in enrutador.KITS.values():
            self.assertLessEqual(len(herramientas.para("local", [*vistas, "markai"])), 7)
        self.assertLessEqual(len(enrutador.elegir("pon música de salsa")), 6)
        for d in herramientas.DEFINICIONES:
            for accion in d["function"]["parameters"]["properties"]["accion"]["enum"]:
                self.assertIn(herramientas.par(d["function"]["name"], accion), herramientas.TABLA)


if __name__ == "__main__":
    unittest.main()
