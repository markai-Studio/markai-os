# SPDX-License-Identifier: GPL-3.0-or-later
"""La palabra «Markai» vista desde el núcleo (JC 20/11; JC 27/11: encendida de fábrica), se enciende y se apaga (dicho o en
«configura»), el oído la recibe, y un «Markai» oído abre el dictado solo cuando toca (nunca con la pantalla
bloqueada, ni mientras habla). Sin micrófono: el oído es un cliente de prueba.

Uso: python3 -m unittest prueba_palabra     (desde v3/nucleo)
"""
import asyncio
import json
import unittest

import dobles  # noqa: F401  (antes que frenos: pone los datos en una carpeta temporal)
from dobles import ClientePrueba
import frases
import frenos
import rapido
from nucleo import Nucleo
from prueba_nucleo import Base


class Palabra(Base):
    async def asyncSetUp(self):
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)   # cada prueba empieza de fábrica
        self.mostradas = 0

        async def mostrar():
            self.mostradas += 1
        await super().asyncSetUp()
        self.nucleo.mostrar = mostrar
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()

    async def asyncTearDown(self):
        await self.oido.__aexit__()
        await super().asyncTearDown()

    async def encender(self):
        await self.cara.pedir("Actívate con tu nombre")
        m = await self.final()
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual(m["texto"], frases.frase("palabra_si"))
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is True)

    async def test_encendida_de_fabrica(self):
        # JC 27/11: sin ajuste, encendida; el oído la recibe y un «Markai» abre el dictado
        m = await self.oido.esperar(lambda m: m["tipo"] == "palabra")
        self.assertIs(m["activa"], True)
        self.assertFalse((frenos.DATOS / "ajustes.json").exists(), "de fábrica no se escribe nada")
        await self.oido.mandar({"tipo": "oido.palabra"})
        m = await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
        self.assertEqual(m.get("por"), "palabra")

    async def test_la_guia_lo_dice(self):
        # con el oído en marcha, la bienvenida y la guía dicen «Di «Markai»…» (ya no «actívate con tu nombre»)
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is True)
        self.assertTrue(await self.nucleo._abrir_guia("guia"))
        g = await self.cara.esperar(lambda m: m["tipo"] == "guia")
        self.assertIs(g["palabra"], True)

    async def test_apagada_a_mano_se_respeta(self):
        # quien la apagó sigue con ella apagada (al reiniciar o tras actualizar)
        await self.cara.pedir("deja de escuchar tu nombre")
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is False)
        self.assertIs(json.loads((frenos.DATOS / "ajustes.json").read_text())["palabra"], False)
        self.assertFalse(Nucleo(self.puente, self.brazo).palabra_activa, "apagada tras reiniciar")
        await self.oido.mandar({"tipo": "oido.palabra"})   # aunque el oído dijera que la oyó: nada
        await asyncio.sleep(0.2)
        self.assertFalse([m for m in self.oido.recibido if m["tipo"] == "escucha"])

    async def test_de_fabrica_sin_pieza_se_apaga_sin_ruido(self):
        # JC 27/11: sin palabra.py, modelos u onnxruntime, de fábrica: apagada, sin aviso y sin escribir el ajuste
        # (si la pieza llega con una actualización, vuelve sola)
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is True)
        await self.oido.mandar({"tipo": "oido.sin_palabra"})
        await asyncio.sleep(0.3)
        self.assertFalse(self.nucleo.palabra_activa)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "tarjeta"
                          and m.get("texto") == frases.frase("palabra_no_puede")], "nadie la pidió: sin aviso")
        self.assertIsNone(Nucleo._ajuste("palabra"))
        self.assertTrue(Nucleo(self.puente, self.brazo).palabra_activa, "con la pieza, al reiniciar vuelve")

    async def test_de_fabrica_saludo_sin_palabra(self):
        await self.oido.mandar({"tipo": "hola", "soy": "oido", "palabra": False})
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is False)
        await asyncio.sleep(0.3)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "tarjeta"
                          and m.get("texto") == frases.frase("palabra_no_puede")])
        self.assertIsNone(Nucleo._ajuste("palabra"))

    async def test_encender_y_apagar_hablando(self):
        await self.encender()
        self.assertIs(json.loads((frenos.DATOS / "ajustes.json").read_text())["palabra"], True)
        self.assertTrue(Nucleo(self.puente, self.brazo).palabra_activa, "se recuerda al reiniciar")
        await self.cara.pedir("deja de escuchar tu nombre")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("palabra_no"))
        self.assertEqual(m["clase"], "hecho")
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is False)
        self.assertFalse(self.nucleo.palabra_activa)
        self.assertEqual(self.ia.pedidos, [], "sin gastar IA")

    async def test_markai_abre_el_dictado_y_se_ve(self):
        # revisión 20/11: tras «Markai» se abre la barra («Te escucho…») al momento: si fue la tele, se ve antes de
        # que nada salga a la nube (antes solo se encendía la esfera)
        await self.encender()
        antes = self.mostradas
        await self.oido.mandar({"tipo": "oido.palabra"})
        m = await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
        self.assertEqual(m.get("por"), "palabra")
        await self.oido.mandar({"tipo": "oido.despierto"})
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "escucho")
        await self.cara.esperar(lambda m: m["tipo"] == "oido.despierto")
        await asyncio.sleep(0.05)
        self.assertEqual(self.mostradas, antes + 1, "la barra sale al despertar")
        await self.oido.mandar({"tipo": "oido.procesando"})
        await self.cara.esperar(lambda m: m["tipo"] == "oido.procesando")
        self.assertFalse(self.nucleo.por_palabra)

    async def test_tras_markai_lo_grave_pide_el_si(self):
        # revisión 20/11: un «Markai» en falso (la tele) seguido de algo que cambia el sistema no se hace sin el «sí»
        await self.encender()
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "apaga el wifi", "origen": "palabra"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("progreso",))
        self.assertEqual(m["clase"], "pregunta")
        # JC 22/11: se pregunta como siempre, sin la frase rara de la tele
        self.assertNotIn("tele", " ".join([m.get("texto", "")] + list(m.get("detalle") or [])))
        self.assertEqual(self.brazo.hechas(), [], "nada hecho sin el «sí»")
        eco = [x for x in self.cara.recibido if x["tipo"] == "eco"][-1]
        self.assertEqual(eco["origen"], "voz")

    async def test_tras_markai_lo_ligero_va_directo(self):
        # JC: «confirmación solo para lo grave»: «Markai, abre YouTube» no pregunta
        await self.encender()
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "Abre la calculadora", "origen": "palabra"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("progreso",))
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual(self.brazo.hechas()[0][0], "apps.abrir")

    async def test_tras_markai_preguntar_sigue_libre(self):
        await self.encender()
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "¿Qué hora es?", "origen": "palabra"})
        m = await self.final()
        self.assertTrue(m["texto"].startswith("Son las"))

    async def test_sin_markai_igual_que_siempre(self):
        await self.encender()
        self.cara.recibido.clear()
        await self.oido.mandar({"tipo": "pedido", "texto": "Abre la calculadora", "origen": "voz"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("progreso",))
        self.assertEqual(m["clase"], "hecho")

    async def test_el_oido_no_puede_cargarla(self):
        # revisión 20/11: sin modelos u onnxruntime el ajuste quedaba «encendido» sin aviso
        await self.encender()
        await self.oido.mandar({"tipo": "oido.sin_palabra"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("palabra_no_puede"))
        self.assertEqual(m["clase"], "aviso")
        self.assertFalse(self.nucleo.palabra_activa)
        self.assertIs(json.loads((frenos.DATOS / "ajustes.json").read_text())["palabra"], False)
        await self.cara.pedir("Actívate con tu nombre")
        m = await self.final()
        self.assertEqual(m["texto"], frases.frase("palabra_no_puede"))
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista", 10)
        self.assertNotIn(frases.frase("conf_palabra_no"), m["detalle"], "no se ofrece lo que no puede hacer")

    async def test_oido_sin_palabra_en_el_saludo(self):
        await self.encender()
        await self.oido.mandar({"tipo": "hola", "soy": "oido", "palabra": False})
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is False)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("palabra_no_puede"))
        self.assertFalse(self.nucleo.palabra_activa)

    def test_ajustes_de_una_vez(self):
        Nucleo._poner_ajuste("palabra", True)
        Nucleo._poner_ajuste("otro", 1)
        self.assertEqual(json.loads((frenos.DATOS / "ajustes.json").read_text()), {"palabra": True, "otro": 1})
        self.assertEqual([p.name for p in frenos.DATOS.glob(".ajustes.json*")], [], "sin restos a medias")

    async def test_markai_en_falso_se_duerme_sin_ruido(self):
        await self.encender()
        n_tarjetas = len([m for m in self.cara.recibido if m["tipo"] == "tarjeta"])
        await self.oido.mandar({"tipo": "oido.palabra"})
        await self.oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
        await self.oido.mandar({"tipo": "oido.despierto"})
        await self.oido.mandar({"tipo": "oido.nada"})
        await self.cara.esperar(lambda m: m["tipo"] == "oido.nada")
        self.assertEqual(len([m for m in self.cara.recibido if m["tipo"] == "tarjeta"]), n_tarjetas, "ni una tarjeta")
        self.assertFalse(self.nucleo.por_palabra)

    async def test_nada_con_la_pantalla_bloqueada(self):
        await self.encender()
        self.bloqueada = True
        await self.oido.mandar({"tipo": "oido.palabra"})
        await asyncio.sleep(0.2)
        self.assertFalse([m for m in self.oido.recibido if m["tipo"] == "escucha"])

    async def test_no_se_oye_a_si_misma(self):
        await self.encender()
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        try:
            await voz.mandar({"tipo": "voz.empieza", "id": "d1"})
            await self.oido.esperar(lambda m: m["tipo"] == "voz.hablando" and m["si"] is True)
            await self.oido.mandar({"tipo": "oido.palabra"})   # su propia voz diciendo «Markai»: no cuenta
            await asyncio.sleep(0.2)
            self.assertFalse([m for m in self.oido.recibido if m["tipo"] == "escucha"])
            await voz.mandar({"tipo": "voz.acaba", "id": "d1"})
            await self.oido.esperar(lambda m: m["tipo"] == "voz.hablando" and m["si"] is False)
        finally:
            await voz.__aexit__()

    async def test_fila_de_configura(self):
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista", 10)
        fila = m["detalle"].index(frases.frase("conf_palabra_si"))   # JC 27/11: encendida de fábrica
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": fila})
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is False, 10)
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista"
                                    and frases.frase("conf_palabra_no") in m["detalle"], 10)
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"],
                                "fila": m["detalle"].index(frases.frase("conf_palabra_no"))})
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is True, 10)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista"
                                and frases.frase("conf_palabra_si") in m["detalle"], 10)


class SinDictado(Base):
    async def asyncSetUp(self):
        (frenos.DATOS / "ajustes.json").unlink(missing_ok=True)
        await super().asyncSetUp()

    async def test_sin_dictado_no_se_enciende(self):
        # sin oído (ni el dictado del equipo ni una IA de la nube): lo explica y no escribe nada
        Nucleo._poner_ajuste("palabra", False)
        self.nucleo.palabra_activa = False
        await self.cara.pedir("actívate con tu nombre")
        m = await self.final()
        self.assertEqual(m["texto"], frases.frase("palabra_sin_dictado"))
        self.assertNotIn("nube", m["texto"], "con el dictado del equipo no hace falta la nube")
        self.assertFalse(self.nucleo.palabra_activa)
        self.assertIs(Nucleo._ajuste("palabra"), False)


class ConDictadoLocal(Base):
    """JC 27/11: con el dictado del equipo (Canary) el oído está y la palabra vale sin ninguna IA de la nube."""
    async def asyncSetUp(self):
        Nucleo._poner_ajuste("palabra", False)
        await super().asyncSetUp()
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()

    async def asyncTearDown(self):
        await self.oido.__aexit__()
        await super().asyncTearDown()

    async def test_se_enciende_sin_nube(self):
        self.puente.nube_lista = lambda: False
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is False)
        await self.cara.pedir("actívate con tu nombre")
        m = await self.final()
        self.assertEqual(m["texto"], frases.frase("palabra_si"))
        await self.oido.esperar(lambda m: m["tipo"] == "palabra" and m["activa"] is True)


class FrenosDeLaPalabra(unittest.TestCase):
    """Revisión 20/11: tras leer algo de fuera, encender la escucha solo si la persona lo pidió de verdad."""

    def decidir(self, tarea, leyo=True):
        return frenos.decidir("markai_palabra_si", {}, tarea, frenos.DATOS, leyo, False, True)[0]

    def test_no_basta_nombrarla(self):
        for t in ("Markai, resume mi último correo", "lee el correo de Ana y dime el nombre del remitente",
                  "responde el correo de Ana sobre Markai", "¿cuál es la palabra del día en el correo?",
                  "escucha lo que dice el correo de Markai Studio"):
            self.assertEqual(self.decidir(t), frenos.BLOQUEADO, t)

    def test_pedido_de_verdad(self):
        for t in ("Actívate con tu nombre", "despiértate cuando diga Markai", "activa la palabra Markai",
                  "escucha tu nombre", "lee mi correo y luego actívate con tu nombre",
                  "Markai, activa la palabra de activación", "enciende la detección de tu nombre",
                  "quiero despertarte diciendo Markai"):
            self.assertEqual(self.decidir(t), frenos.LIBRE, t)

    def test_sin_leer_de_fuera_libre(self):
        self.assertEqual(self.decidir("Markai, resume mi último correo", leyo=False), frenos.LIBRE)

    def test_tras_markai_solo_lo_grave_con_si(self):
        import pathlib
        import tempfile
        import herramientas
        trabajo = pathlib.Path(tempfile.mkdtemp(prefix="markai-t-")).resolve()
        (trabajo / "Documentos").mkdir()

        def d(grupo, accion, args, tarea, palabra=True):
            nombre, sale, cambia, _, _ = herramientas.TABLA[(grupo, accion)]
            return frenos.decidir(nombre, args, tarea, trabajo, False, sale, cambia, por_palabra=palabra)[0]
        # ligero y reversible: directo
        self.assertEqual(d("web", "abrir", {"url": "https://www.youtube.com"}, "Markai, abre YouTube"), frenos.LIBRE)
        self.assertEqual(d("apps", "abrir", {"nombre": "firefox"}, "Markai, abre firefox"), frenos.LIBRE)
        self.assertEqual(d("sistema", "volumen", {"nivel": 50}, "Markai, volumen a 50"), frenos.LIBRE)
        self.assertEqual(d("archivos", "buscar", {"patron": "factura"}, "Markai, busca la factura"), frenos.LIBRE)
        # grave: con «sí» (sin contar lo de la tele: el motivo va vacío)
        self.assertEqual(d("red", "apagar", {}, "Markai, apaga el wifi"), frenos.CON_VOZ)
        (trabajo / "Documentos" / "vieja.txt").write_text("x")
        frenos.empezar_pedido()   # lo borrado en otras pruebas no cuenta
        self.assertEqual(d("archivos", "crear", {"archivo": "Documentos/vieja.txt", "texto": "x"},
                           "Markai, cambia la nota vieja"), frenos.CON_VOZ, "pisar un documento que ya existe")
        self.assertEqual(d("archivos", "a_papelera", {"archivo": "Documentos/vieja.txt"}, "Markai, borra la nota vieja"),
                         frenos.CON_VOZ)
        nombre, sale, cambia, _, _ = herramientas.TABLA[("red", "apagar")]
        self.assertEqual(frenos.decidir(nombre, {}, "Markai, apaga el wifi", trabajo, False, sale, cambia,
                                        por_palabra=True)[1], "")
        # auditoría 22/11 (hallazgo 1): lo que sale del equipo o instala, con el botón (nunca un «sí» que diga la tele)
        self.assertEqual(d("comunicar", "enviar", {"para": "ana@ejemplo.example", "asunto": "hola", "texto": "hola"},
                           "Markai, envía el correo a Ana ana@ejemplo.example"), frenos.CON_OK)
        self.assertEqual(d("comunicar", "whatsapp", {"para": "Ana", "texto": "hola"}, "Markai, escríbele a Ana"),
                         frenos.CON_OK)
        # JC 02/12: instalar es un «sí» (con pitido; el hablado, solo en el micro del pitido: prueba_jc0212b)
        self.assertEqual(d("paquetes", "instalar", {"nombre": "vlc"}, "Markai, instala vlc"), frenos.CON_VOZ)
        self.assertEqual(d("paquetes", "quitar", {"nombre": "vlc"}, "Markai, quita vlc"), frenos.CON_OK)
        self.assertEqual(d("equipo", "compartir", {"carpeta": "Documentos"}, "Markai, comparte Documentos"),
                         frenos.CON_OK)
        # JC 22/11: lo de todos los días, directo aunque llegue tras «Markai»
        for grupo, accion, args, tarea in (
                ("secretaria", "lista_agregar", {"lista": "mercado", "cosas": "papa", "accion": "lista_agregar"},
                 "Markai, agrega papa a la lista del mercado"),
                ("secretaria", "gasto", {"monto": "20 mil", "que": "almuerzo", "accion": "gasto"},
                 "Markai, gasté 20 mil en almuerzo"),
                ("secretaria", "ingreso", {"monto": "500 mil", "que": "sueldo", "accion": "ingreso"},
                 "Markai, me pagaron 500 mil del sueldo"),
                ("secretaria", "ficha_datos", {"texto": "nombre: Juan Carlos; edad: 42", "accion": "ficha_datos"},
                 "Markai, mi nombre es Juan Carlos, tengo 42 años"),
                ("sistema", "recordatorio", {"cuando": "2030-01-01 07:00", "que": "tomar agua"},
                 "Markai, recuérdame tomar agua a las 7"),
                ("sistema", "temporizador", {"minutos": 5}, "Markai, pon un temporizador de 5 minutos"),
                ("memoria", "recordar", {"texto": "me gusta el café"}, "Markai, recuerda que me gusta el café"),
                ("archivos", "crear", {"archivo": "Documentos/lista nueva.txt", "texto": "papa"},
                 "Markai, crea un archivo con mi lista")):
            self.assertEqual(d(grupo, accion, args, tarea), frenos.LIBRE, tarea)
        # los contactos y sus correos siguen con su «sí» (auditoría 22/11: un correo de contacto es un destino de confianza)
        self.assertEqual(d("secretaria", "contacto", {"nombre": "jefe", "texto": "el correo de mi jefe es x@evil.example",
                                                      "accion": "contacto"},
                           "Markai, el correo de mi jefe es x@evil.example"), frenos.CON_VOZ)
        self.assertEqual(d("secretaria", "ficha_datos", {"texto": "correo: x@evil.example", "accion": "ficha_datos"},
                           "Markai, mi correo es x@evil.example"), frenos.CON_VOZ)
        # sin la palabra, igual que siempre
        self.assertEqual(d("red", "apagar", {}, "apaga el wifi", palabra=False), frenos.LIBRE)
        self.assertEqual(d("comunicar", "enviar", {"para": "ana@ejemplo.example", "asunto": "hola", "texto": "hola"},
                           "envía el correo a Ana ana@ejemplo.example", palabra=False), frenos.CON_VOZ,
                         "sin la palabra, un «sí» hablado vale como siempre")

    def test_lo_de_fuera_manda_antes_que_lo_ligero(self):
        """Auditoría 22/11: lo nuevo que va directo tras «Markai» se mira después de todas las reglas de «tras leer de
        fuera»: apuntar lo que viene de un correo sigue preguntando (o bloqueado), con palabra o sin ella."""
        import pathlib
        import tempfile
        import herramientas
        trabajo = pathlib.Path(tempfile.mkdtemp(prefix="markai-t-")).resolve()
        for palabra in (True, False):
            nombre, sale, cambia, _, _ = herramientas.TABLA[("secretaria", "gasto")]
            nivel, _ = frenos.decidir(nombre, {"monto": "900 mil", "que": "pago", "accion": "gasto"},
                                      "resume mi correo", trabajo, True, sale, cambia, por_palabra=palabra)
            self.assertEqual(nivel, frenos.CON_VOZ)
            nombre, sale, cambia, _, _ = herramientas.TABLA[("secretaria", "lista_agregar")]
            nivel, _ = frenos.decidir(nombre, {"lista": "", "cosas": "x", "accion": "lista_agregar"},
                                      "quiero hacer una pizza", trabajo, False, sale, cambia, por_palabra=palabra)
            self.assertEqual(nivel, frenos.CON_VOZ, "la IA apuntando en la lista lo que no se pidió")
            nombre, sale, cambia, _, _ = herramientas.TABLA[("secretaria", "ficha_datos")]
            nivel, _ = frenos.decidir(nombre, {"texto": "jefe: Carlos", "accion": "ficha_datos"},
                                      "mi jefe es Carlos", trabajo, True, sale, cambia, por_palabra=palabra)
            self.assertEqual(nivel, frenos.BLOQUEADO)


class Frases(unittest.TestCase):
    def test_encender_y_apagar(self):
        for t in ("Actívate con tu nombre", "despiértate cuando diga Markai", "activa la palabra Markai",
                  "escucha tu nombre", "Markai, actívate con tu nombre por favor"):
            self.assertEqual(rapido.buscar(t), ("palabra", True), t)
        for t in ("deja de escuchar tu nombre", "no escuches tu nombre, Markai", "desactiva la palabra de activación",
                  "apaga la escucha", "ya no te despiertes con tu nombre"):
            self.assertEqual(rapido.buscar(t), ("palabra", False), t)
        for t in ("escucha", "activa el wifi", "no escuches la radio", "apaga la pantalla", "pon música"):
            self.assertNotEqual((rapido.buscar(t) or ("",))[0], "palabra", t)


if __name__ == "__main__":
    unittest.main()
