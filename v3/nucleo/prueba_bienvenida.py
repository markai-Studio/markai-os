# SPDX-License-Identifier: GPL-3.0-or-later
"""La bienvenida, la guía y el consejo del día (JC, 26/11; bienvenida.py).

Uso: python3 -m unittest prueba_bienvenida     (desde v3/nucleo)
"""
import asyncio
import datetime
import json
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: pone los datos en una carpeta temporal)
import bienvenida
import capacidades
import enrutador
import frases
import frenos
import rapido
import secretaria
from dobles import ClientePrueba
from idioma import TEXTOS
from prueba_nucleo import Base

GUIA = TEXTOS["guia"]
AYER = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()


def ajustes(**valores):
    """Un ajuste() de mentira con esos valores."""
    return lambda clave: valores.get(clave)


class LasFrases(unittest.TestCase):
    """Cada frase que se puede tocar (y cada consejo) la entiende el núcleo sin la IA."""

    def test_todas_por_el_camino_rapido(self):
        todas = bienvenida.frases_de_ejemplo()
        self.assertGreaterEqual(len(todas), 20)
        with mock.patch.object(frenos, "programa_instalado", lambda n: None):
            for f in todas:
                with self.subTest(frase=f):
                    secretaria.ESPERA = None
                    r = rapido.buscar(f)
                    self.assertIsNotNone(r, "no la entiende el camino rápido (iría a la IA)")
                    self.assertNotEqual(r[0], "decir", "una frase de ejemplo tiene que hacer algo")
        secretaria.ESPERA = None

    def test_ocho_temas_de_dos_o_tres(self):
        temas = GUIA["temas"]
        self.assertEqual([t["id"] for t in temas],
                         ["documentos", "correo", "internet", "equipo", "impresora", "celular", "copias", "equipos"])
        for t in temas:
            self.assertTrue(2 <= len(t["frases"]) <= 3, t["id"])

    def test_textos_sencillos_y_sin_nada_tecnico(self):
        for texto in json.dumps(GUIA, ensure_ascii=False).split('"'):
            self.assertFalse(frases.tiene_prohibido(texto), texto)
        self.assertEqual(len(GUIA["pasos"]), 5)
        self.assertIn("contraseñas", GUIA["seguridad"][2]["texto"])
        self.assertIn("borrar para siempre", GUIA["seguridad"][2]["texto"])

    def test_ordenes_nuevas(self):
        casos = {"guía": "guia", "abre la guía": "guia", "muéstrame la guía": "guia", "Markai, guía": "guia",
                 "enséñame la bienvenida otra vez": "bienvenida", "repite la bienvenida": "bienvenida",
                 "no más consejos": "consejos_no", "ya no me des consejos": "consejos_no",
                 "dame consejos": "consejos_si"}
        for f, orden in casos.items():
            with self.subTest(frase=f):
                self.assertEqual(rapido.buscar(f), ("guia", orden))
        for f in ("¿Qué puedes hacer?", "ayúdame"):
            r = rapido.buscar(f)
            self.assertEqual((r[0], r[3]), ("decir", "guia"), f)
        # lo de siempre no cambia
        self.assertEqual(rapido.buscar("configura"), ("configurar",))
        self.assertIsNone(bienvenida.entender("guia del celular"))

    def test_solo_por_el_camino_rapido(self):
        # la IA no ve nada nuevo: el tope de tokens por juego no se mueve (prueba_enrutador.test_juegos)
        self.assertIn("guia", capacidades.SOLO_RAPIDO)
        self.assertNotIn("guia", capacidades.DEL_NUCLEO)
        for juego in enrutador.JUEGOS if hasattr(enrutador, "JUEGOS") else ():
            self.assertNotIn("guia", json.dumps(juego))


class ElConsejo(unittest.TestCase):
    hoy = datetime.date(2026, 12, 1)

    def test_uno_al_dia_la_primera_semana(self):
        d = lambda n: (self.hoy - datetime.timedelta(days=n)).isoformat()
        self.assertIsNone(bienvenida.consejo_de_hoy(ajustes(), self.hoy), "sin bienvenida, no hay consejos")
        self.assertIsNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(0)), self.hoy), "el día de la bienvenida no")
        texto, n = bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(1)), self.hoy)
        self.assertEqual(n, 0)
        self.assertIn("«haz una copia en la USB»", texto)
        self.assertIn("no más consejos", texto)
        self.assertEqual(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(3), consejo_n=2), self.hoy)[1], 2)
        self.assertIsNotNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(7)), self.hoy))
        self.assertIsNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(8)), self.hoy), "pasada la semana, no")
        self.assertIsNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(2), consejo_dia=self.hoy.isoformat()),
                                                    self.hoy), "dos el mismo día, no")
        self.assertIsNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(2), consejos=False), self.hoy))
        self.assertIsNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(2), consejo_n=99), self.hoy))
        self.assertIsNotNone(bienvenida.consejo_de_hoy(ajustes(bienvenida_dia=d(30), consejos_desde=d(1)), self.hoy),
                             "«dame consejos» abre otra semana")

    def test_en_vivo_no(self):
        import pathlib
        import tempfile
        c = pathlib.Path(tempfile.mkdtemp()) / "cmdline"
        c.write_text("BOOT_IMAGE=/live/vmlinuz boot=live components quiet")
        self.assertFalse(bienvenida.toca(ajustes(), c))
        c.write_text("BOOT_IMAGE=/boot/vmlinuz root=UUID=1 ro quiet")
        self.assertTrue(bienvenida.toca(ajustes(), c))
        self.assertFalse(bienvenida.toca(ajustes(bienvenida_vista=True), c))


class EnElNucleo(Base):
    """De punta a punta por el socket, con la cara de prueba."""

    async def asyncSetUp(self):
        self._saludo = mock.patch.object(bienvenida, "saludo_pendiente", lambda *a, **k: False)
        self._saludo.start()
        self._vivo = mock.patch.object(bienvenida, "en_vivo", lambda *a, **k: False)
        self._vivo.start()
        for clave in ("bienvenida_vista", "bienvenida_dia", "consejo_dia", "consejo_n", "consejos", "consejos_desde"):
            self._quitar(clave)
        await super().asyncSetUp()
        self.nucleo.ESPERA_BIENVENIDA = 0.1

    async def asyncTearDown(self):
        await super().asyncTearDown()
        self._saludo.stop()
        self._vivo.stop()

    @staticmethod
    def _quitar(clave):
        archivo = frenos.DATOS / "ajustes.json"
        try:
            a = json.loads(archivo.read_text())
        except (OSError, ValueError):
            return
        a.pop(clave, None)
        archivo.write_text(json.dumps(a))

    async def otra_cara(self):
        return await ClientePrueba(self.ruta, "cara").__aenter__()

    async def test_la_primera_vez_y_solo_una(self):
        # la cara del arranque (asyncSetUp) ya llegó: la bienvenida sale en cuanto hay calma
        g = await self.cara.esperar(lambda m: m["tipo"] == "guia", 5)
        self.assertEqual(g["abre"], "bienvenida")
        self.assertEqual([t["id"] for t in g["temas"]], [t["id"] for t in GUIA["temas"]])
        self.assertEqual(len(g["pasos"]), 5)
        self.assertIn(g["nivel"], ("equipo", "gratis", "claude"))
        self.assertIs(g["palabra"], False, "encendida de fábrica (JC 27/11), pero sin oído no se oye: no se promete")
        await self.cara.mandar({"tipo": "bienvenida", "accion": "abierta", "modo": "bienvenida"})
        await asyncio.sleep(0.2)
        self.assertIs(self.nucleo._ajuste("bienvenida_vista"), True)
        self.assertEqual(self.nucleo._ajuste("bienvenida_dia"), datetime.date.today().isoformat())
        await self.cara.mandar({"tipo": "bienvenida", "accion": "cerrada", "modo": "bienvenida"})
        # otra entrada (la cara vuelve a conectarse): ya no sale sola
        otra = await self.otra_cara()
        try:
            await asyncio.sleep(1.0)
            self.assertFalse([m for m in otra.recibido if m["tipo"] == "guia"], "la bienvenida sale una sola vez")
        finally:
            await otra.__aexit__()

    async def test_espera_a_que_acabe_de_hablar(self):
        self.nucleo.hablando.add("d1")   # el saludo aún suena
        await asyncio.sleep(0.8)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "guia"], "no se pisa con el saludo")
        self.nucleo.hablando.clear()
        g = await self.cara.esperar(lambda m: m["tipo"] == "guia", 5)
        self.assertEqual(g["abre"], "bienvenida")

    async def test_que_puedes_hacer_abre_la_guia(self):
        await self.cara.mandar({"tipo": "bienvenida", "accion": "abierta", "modo": "bienvenida"})
        await self.cara.mandar({"tipo": "bienvenida", "accion": "cerrada", "modo": "bienvenida"})
        for pedido in ("¿Qué puedes hacer?", "ayúdame", "guía"):
            await self.cara.pedir(pedido)
            g = await self.cara.esperar(lambda m: m["tipo"] == "guia")
            self.assertEqual(g["abre"], "guia")
            t = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
            self.assertEqual(t["clase"], "respuesta")
            self.assertLess(len(t["texto"]), 140, "la respuesta hablada, corta: lo demás está en la guía")
        await self.cara.pedir("enséñame la bienvenida otra vez")
        g = await self.cara.esperar(lambda m: m["tipo"] == "guia")
        self.assertEqual(g["abre"], "bienvenida")
        self.assertEqual(self.ia.pedidos, [], "sin IA")

    async def test_el_lanzador_del_inicio(self):
        lanzador = await ClientePrueba(self.ruta, "guia").__aenter__()
        try:
            self.cara.recibido.clear()
            await lanzador.mandar({"tipo": "guia.abre"})
            g = await self.cara.esperar(lambda m: m["tipo"] == "guia" and m["abre"] == "guia")
            self.assertTrue(g["temas"])
            await lanzador.mandar({"tipo": "pedido", "texto": "x", "origen": "texto"})   # el lanzador no pide nada más
        finally:
            await lanzador.__aexit__()

    async def test_tocar_una_frase_pasa_por_los_frenos(self):
        """Tocar un ejemplo manda un pedido normal: lo que sale del equipo o instala pregunta; nada se hace solo."""
        llamadas = []
        original = frenos.decidir

        def decidir(herramienta, *a, **k):
            llamadas.append(herramienta)
            return original(herramienta, *a, **k)
        with mock.patch.object(frenos, "decidir", decidir):
            # (una búsqueda en Google con sus palabras se abre directa: JC 24/11, «abrir una web que entiende»)
            # («agrega una impresora» también pregunta, tras buscarla unos segundos en la red: aquí no se espera)
            for f, clase in (("revisa los controladores", "pregunta"), ("busca en Google recetas de arepas", "hecho"),
                             ("abre mis documentos", "hecho"), ("cuánto disco me queda", "hecho")):
                with self.subTest(frase=f):
                    antes = len(llamadas)
                    await self.cara.pedir(f)
                    m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] != "progreso", 10)
                    self.assertEqual(m["clase"], clase, m["texto"])
                    self.assertGreater(len(llamadas), antes, "no pasó por los frenos")
                    if clase == "pregunta":   # «no» (cerrar): no se hace
                        await self.cara.mandar({"tipo": "toque", "accion": "cerrar", "id": m["id"]})
                        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        hechas = [h[0] for h in self.brazo.hechas()]
        self.assertNotIn("equipo.controladores", hechas, "instalar espera su «sí»")
        self.assertEqual(self.ia.pedidos, [])

    async def test_no_mas_consejos(self):
        await self.cara.pedir("no más consejos")
        t = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(t["clase"], "hecho")
        self.assertIs(self.nucleo._ajuste("consejos"), False)
        self.assertIsNone(bienvenida.consejo_de_hoy(self.nucleo._ajuste))
        await self.cara.pedir("dame consejos")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertIs(self.nucleo._ajuste("consejos"), True)

    async def test_el_consejo_del_dia(self):
        self.nucleo._poner_ajuste("bienvenida_vista", True)
        self.nucleo._poner_ajuste("bienvenida_dia", AYER)
        self.nucleo.ESPERA_CONSEJO, self.nucleo.PAUSA_CONSEJO, self.nucleo.QUIETO_CONSEJO = 0.1, 0.1, 0.0
        self.nucleo.FALLO_CONSEJO = 0.0
        self.nucleo._consejo_tarea.cancel()   # la de la cara del arranque esperaba sus 4 minutos
        self.nucleo._consejo_tarea = None
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        otra = await self.otra_cara()   # la entrada de hoy
        try:
            t = await otra.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso", 5)
            self.assertIn("¿Sabías que puedes decirme «haz una copia en la USB»?", t["texto"])
            self.assertFalse(t.get("botones"), "solo un aviso: nada que decidir")
            await asyncio.sleep(0.3)
            self.assertFalse([m for m in voz.recibido if m["tipo"] == "decir"], "discreto: no se dice en voz alta")
            self.assertEqual(self.nucleo._ajuste("consejo_n"), 1)
            self.assertEqual(self.nucleo._ajuste("consejo_dia"), datetime.date.today().isoformat())
            self.assertIsNone(bienvenida.consejo_de_hoy(self.nucleo._ajuste), "uno al día")
        finally:
            await voz.__aexit__()
            await otra.__aexit__()


class ConLaPantallaBloqueada(Base):
    bloqueada = True

    async def asyncSetUp(self):
        self._saludo = mock.patch.object(bienvenida, "saludo_pendiente", lambda *a, **k: False)
        self._saludo.start()
        self._vivo = mock.patch.object(bienvenida, "en_vivo", lambda *a, **k: False)
        self._vivo.start()
        EnElNucleo._quitar("bienvenida_vista")
        await super().asyncSetUp()
        self.nucleo.ESPERA_BIENVENIDA = 0.1

    async def asyncTearDown(self):
        await super().asyncTearDown()
        self._saludo.stop()
        self._vivo.stop()

    async def test_nunca_con_la_pantalla_bloqueada(self):
        await asyncio.sleep(1.0)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "guia"])
        await self.cara.pedir("¿Qué puedes hacer?")
        t = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(t["texto"], frases.respuesta("que_puedes"), "bloqueada: solo la respuesta, sin guía")
        await self.cara.pedir("guía")
        t = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(t["clase"], "aviso")
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "guia"])
        self.assertIsNot(self.nucleo._ajuste("bienvenida_vista"), True, "queda para cuando la desbloquee")


class VentanaDelSistema(Base):
    """Revisión 26/11: la bienvenida es una capa por encima de todo y con el teclado. Si KDE va a pedir la contraseña
    de la cartera (guardar una llave con ella cerrada), llega un «usa» de una ventana del sistema y se cierra."""

    async def test_la_cartera_cerrada_manda_usa(self):
        import conectar
        import nucleo as nucleo_mod
        for estado, sale in (("abierto", False), ("cerrado", True)):
            with self.subTest(estado=estado), mock.patch.object(conectar, "estado_llavero", lambda e=estado: e), \
                    mock.patch.object(conectar, "conectar", lambda *a: (False, "no vale")), \
                    mock.patch.object(self.nucleo, "_pedir_llave", mock.AsyncMock()):
                self.cara.recibido.clear()
                await self.nucleo._guardar_llave(self.nucleo._id("t"), "gemini", "AIza" + "x" * 35)
                await asyncio.sleep(0.2)
                usa = [m["app"] for m in self.cara.recibido if m["tipo"] == "usa"]
                self.assertEqual(usa, [nucleo_mod.VENTANA_DEL_SISTEMA] if sale else [])

    def test_la_bienvenida_se_cierra_con_ese_usa(self):
        import pathlib
        import nucleo as nucleo_mod
        qml = pathlib.Path(__file__).resolve().parent.parent / "cara" / "qml"
        cara = (qml / "Cara.qml").read_text()
        bien = (qml / "Bienvenida.qml").read_text()
        self.assertIn("cargaGuia.item.abrioVentana(String(m.app || \"\"))", cara)
        self.assertIn(f'if (guia || app === "{nucleo_mod.VENTANA_DEL_SISTEMA}") salir()', bien)


if __name__ == "__main__":
    unittest.main()
