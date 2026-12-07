"""Lo que JC probó en un equipo real con la IA local pequeña (para la actualización 2912d, 01/12).

1. «Instala AnyDesk» llegó como «instala Anides»: Markai ofreció «otras versiones», contestó «como administrador solo hago:
   apt… PPA… flatpak…» y pidió «sí» varias veces. Ahora las formas oídas de los programas conocidos (tabla cerrada)
   van por el camino rápido a la receta oficial, con un solo «sí»; y si la IA intenta instalarlo a mano por la terminal,
   va la receta (nunca la lista de lo que se hace como administrador).
2. Un consejo («¿Sabías que…?») salió en medio de la tarea, y el tema claro/oscuro cambió sin pedirlo.
3. Cuentas: «agrega 1.000» preguntó la moneda muchas veces y luego «¿seguro guardo…?»; «de ahora en adelante todo en
   euros» no se recordó; la lista del mercado pidió confirmación.
4. Lo del mercado dictado mientras pensaba otra cosa no se guardó.

Uso: python3 -m unittest prueba_jc0112   (desde v3/nucleo)
"""
import asyncio
import pathlib
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ServidorIA
import capacidades
import enrutador
import frenos
import fuentes_oficiales
import herramientas
import nucleo as nucleo_mod
import rapido
import secretaria
from prueba_nucleo import herramienta, nube
from prueba_persona import BaseFase1

AQUI = pathlib.Path(__file__).resolve().parent


def _todo_lo_dicho(cara):
    return " ".join(str(m.get("texto", "")) + " " + " ".join(m.get("detalle") or [])
                    for m in cara.recibido if m.get("tipo") in ("tarjeta", "paso"))


# ───────────────────────── 1. AnyDesk oído como «Anides» ─────────────────────────
class LoQueOyeElDictado(unittest.TestCase):
    def test_formas_oidas(self):
        for dicho, k in (("Anides", "anydesk"), ("anides", "anydesk"), ("ani desk", "anydesk"), ("any desk", "anydesk"),
                         ("Enidesk", "anydesk"), ("anidesk", "anydesk"), ("team viewer", "teamviewer"),
                         ("tim viewer", "teamviewer"), ("google crom", "google-chrome-stable"),
                         ("chrome", "google-chrome-stable"), ("zum", "zoom"), ("espotifai", "spotify-client"),
                         ("visual estudio code", "code"), ("brave", "brave-browser")):
            self.assertEqual(fuentes_oficiales.de_nombre(dicho), k, dicho)

    def test_sin_parecidos_peligrosos(self):
        for otro in ("anidar", "anidan", "crema", "zumo", "cromo", "cromos", "animales", "des", "desk", "team",
                     "chrome remote desktop", "breva"):
            self.assertIsNone(fuentes_oficiales.de_nombre(otro), otro)
        self.assertFalse(fuentes_oficiales.nombrado("zoom", "quita el zum"))
        self.assertFalse(fuentes_oficiales.nombrado("anydesk", "los pájaros anidan en el árbol"))

    def test_por_el_camino_rapido(self):
        for frase in ("instala anides", "Instálame Anides por favor", "instala el programa ani desk",
                      "instala tim viewer"):
            r = rapido.mirar(frase)
            self.assertEqual(r[:3], ("hacer", "paquetes", "instalar"), frase)
            self.assertIsNotNone(fuentes_oficiales.de_nombre(r[3]["nombre"]), frase)
            self.assertEqual(nucleo_mod.Nucleo._oficial("paquetes", "instalar", r[3]),
                             fuentes_oficiales.de_nombre(r[3]["nombre"]))

    def test_el_mismo_archivo_que_el_brazo(self):
        self.assertEqual((AQUI / "fuentes_oficiales.py").read_bytes(),
                         (AQUI.parent / "brazo" / "fuentes_oficiales.py").read_bytes())


class InstalaAnides(BaseFase1):
    async def test_un_si_y_desde_la_web_oficial_sin_ia(self):
        await self.cara.pedir("instala Anides")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("pregunta", "aviso"), 10)
        self.assertEqual(p["clase"], "pregunta", p.get("texto"))
        self.assertEqual(p["texto"], "¿Instalo AnyDesk desde su web oficial?")
        await self.cara.pedir("sí")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                    and m["clase"] in ("hecho", "aviso"), 10)
        self.assertEqual(m["clase"], "hecho", m.get("texto"))
        self.assertEqual([a for _, a, _ in self.brazo.hechas("paquetes.instalar_oficial")], [{"nombre": "anydesk"}])
        await asyncio.sleep(0.3)
        self.assertEqual(self.ia.pedidos, [], "ni antes ni después del «sí» va a la IA")
        otra = [x for x in self.cara.recibido if x.get("tipo") == "tarjeta" and x.get("clase") == "pregunta"]
        self.assertEqual(otra, [], "tras el «sí», ninguna pregunta más")
        dicho = _todo_lo_dicho(self.cara).lower()
        for nunca in ("otras versiones", "administrador", "ppa", "flatpak", "alternativ"):
            self.assertNotIn(nunca, dicho)


class _ConNube(BaseFase1):
    def proveedores(self):
        self.ia = ServidorIA(texto="Vale.").arrancar()
        return [nube("groq", self.ia)]


class LaIaNoLoInstalaAMano(_ConNube):
    async def test_la_terminal_cede_a_la_receta_oficial(self):
        self.ia.guion = [herramienta("terminal", {"accion": "ejecutar", "orden": "apt-get install -y anydesk",
                                                  "como_root": True, "explicacion": "Instala AnyDesk"}), "ok"]
        await self.cara.pedir("descarga ani desk y déjalo listo para conectarme")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("pregunta", "aviso"), 10)
        self.assertEqual(p["texto"], "¿Instalo AnyDesk desde su web oficial?", p)
        dicho = _todo_lo_dicho(self.cara).lower()
        self.assertNotIn("administrador", dicho)
        self.assertNotIn("ppa", dicho)

    def test_solo_para_ordenes_que_instalan(self):
        n = nucleo_mod.Nucleo.__new__(nucleo_mod.Nucleo)
        n._pedidos_persona = []
        self.assertEqual(n._oficial_del_pedido("instala anides", "sudo apt-get install anydesk"), "anydesk")
        self.assertEqual(n._oficial_del_pedido("instala anides", "anydesk --version"), "")
        self.assertEqual(n._oficial_del_pedido("abre la terminal", "apt-get install anydesk"), "")
        self.assertEqual(n._oficial_del_pedido(f"instala anydesk{nucleo_mod.OFICIAL_FALLO}llave)", "apt-get update"),
                         "", "tras fallar la receta, el arreglo sí va por la terminal")
        n._pedidos_persona = ["instala anides", "sí, es anides"]
        self.assertEqual(n._oficial_del_pedido("sí, es anides", "wget https://x/anydesk.deb"), "anydesk",
                         "lo pidió en su pedido de antes")

    def test_a_la_persona_sin_la_lista_de_administrador(self):
        import terminal as terminal_mod
        corto = terminal_mod.texto("no_puedo_root")
        self.assertTrue(corto)
        for tecnico in ("apt", "PPA", "flatpak"):
            self.assertNotIn(tecnico, corto)


# ───────────────────────── 2. ni consejos en medio ni el tema sin pedirlo ─────────────────────────
class ElTemaSoloSiLoPide(unittest.TestCase):
    def _nivel(self, tarea):
        return frenos.decidir("tema", {"que": "oscuro"}, tarea, tempfile.mkdtemp(), False, False, True)[0]

    def test_solo_con_tema_claro_u_oscuro(self):
        for si in ("pon el tema oscuro", "modo oscuro", "tema claro", "activa el modo noche", "pásate al modo claro",
                   "ponlo oscuro", "quiero el modo de día"):
            self.assertEqual(self._nivel(si), frenos.LIBRE, si)
        for no in ("instala anides", "cambia de tema", "cambiemos de tema", "hablemos de otro tema",
                   "me cambiaste el tema", "sí, es anides", "el tema de la reunión del día"):
            self.assertEqual(self._nivel(no), frenos.BLOQUEADO, no)

    def test_cambia_de_tema_no_es_el_tema_del_equipo(self):
        for frase in ("cambia de tema", "cambiemos de tema", "hablemos de otro tema"):
            r = rapido.mirar(frase)
            self.assertNotEqual((r or ("",))[1:3], ("sistema", "tema"), frase)

    def test_tema_suelto_no_trae_la_herramienta(self):
        self.assertNotIn("tema", capacidades.VISTAS["pantalla_sonido"].claves)


class ElConsejoEsperaLaCalma(BaseFase1):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.nucleo.QUIETO_CONSEJO, self.nucleo.FALLO_CONSEJO = 0.0, 0.0
        self.nucleo.ultima_accion = self.nucleo.ultimo_visible = time.monotonic() - 1
        self.nucleo.guia_abierta = ""

    async def test_nunca_con_algo_a_medias(self):
        n = self.nucleo
        self.assertTrue(n._calma_para_consejo(), "sin nada a medias, sí")
        casos = [("ia_pregunto", time.monotonic() + 60, 0.0), ("tienda_pendiente", {"nombre": "x"}, None),
                 ("oficial_fallo", {"k": "anydesk"}, None), ("oficial_tras_tienda", "anydesk", ""),
                 ("tarea_terminal", {"pedido": "x"}, None), ("correo_sin_destino", {"x": 1}, None),
                 ("borrador", {"x": 1}, None)]
        for nombre, valor, limpio in casos:
            setattr(n, nombre, valor)
            self.assertFalse(n._calma_para_consejo(), nombre)
            setattr(n, nombre, limpio)
        self.assertTrue(n._calma_para_consejo())
        secretaria.ESPERA = {"tipo": "gasto"}
        try:
            self.assertFalse(n._calma_para_consejo(), "esperando la cifra o la moneda")
        finally:
            secretaria.ESPERA = None
        n.trabajos["j1"] = object()
        self.assertFalse(n._calma_para_consejo(), "un trabajo de fondo")
        n.trabajos.clear()

    async def test_ni_tras_un_fallo_ni_con_la_conversacion_en_marcha(self):
        n = self.nucleo
        n.FALLO_CONSEJO, n.QUIETO_CONSEJO = 600.0, 120.0
        n.ultima_accion = n.ultimo_visible = time.monotonic() - 300
        self.assertTrue(n._calma_para_consejo())
        n.ultimo_fallo = time.monotonic() - 60
        self.assertFalse(n._calma_para_consejo(), "un fallo hace un minuto")
        n.ultimo_fallo = -1e9
        n.ultimo_visible = time.monotonic() - 10
        self.assertFalse(n._calma_para_consejo(), "Markai acaba de decir algo")

    async def test_un_aviso_cuenta_como_fallo(self):
        antes = self.nucleo.ultimo_fallo
        self.nucleo.tarjeta(self.nucleo._id("t"), "aviso", "No pude.")
        self.assertGreater(self.nucleo.ultimo_fallo, antes)

    def test_por_defecto_espera_de_verdad(self):
        self.assertGreaterEqual(nucleo_mod.Nucleo.QUIETO_CONSEJO, 120)


# ───────────────────────── 3. cuentas: la moneda una vez, y sin «¿seguro?» ─────────────────────────
class _LibretaPropia:
    def _libreta_propia(self):
        self._ruta = mock.patch.object(secretaria, "RUTA", pathlib.Path(tempfile.mkdtemp()) / "secretaria.json")
        self._ruta.start()
        secretaria.ESPERA = None

    def _sin_libreta_propia(self):
        secretaria.ESPERA = None
        self._ruta.stop()


class LaMoneda(unittest.TestCase, _LibretaPropia):
    def setUp(self):
        self._libreta_propia()

    def tearDown(self):
        self._sin_libreta_propia()

    def test_cifras_con_miles(self):
        self.assertEqual(secretaria.dinero("1.000", "EUR"), (1000, "EUR"))
        self.assertEqual(secretaria.dinero("1.050", "EUR"), (1050, "EUR"))
        self.assertEqual(secretaria.dinero("20", "EUR"), (20, "EUR"), "en euros, 20 son 20")
        self.assertIsNone(secretaria.dinero("20"), "sin moneda, ¿20 pesos o 20 mil? se pregunta")
        self.assertEqual(secretaria.dinero("20 mil"), (20000, "COP"))
        self.assertEqual(secretaria.dinero("50 dólares", "EUR"), (50, "USD"), "la dicha manda")
        self.assertEqual(rapido.mirar("gasté mil cincuenta en taxi")[3]["monto"], "1.050")

    def test_se_pregunta_una_vez_y_se_guarda(self):
        lib = secretaria.Libreta()
        r = asyncio.run(herramientas.de_la_secretaria("ingreso", {"monto": "1.000", "que": ""}, None, lib))
        self.assertIn("¿1.000 en pesos, euros o dólares?", r.texto)
        self.assertEqual(lib.leer().get("cuentas", []), [], "aún no se apunta")
        r = rapido.buscar("de ahora en adelante en euros")
        self.assertEqual(r, ("hacer", "secretaria", "ingreso", {"monto": "1.000 euros", "que": ""}))
        self.assertEqual(secretaria.moneda_guardada(), "EUR")
        r = asyncio.run(herramientas.de_la_secretaria("ingreso", {"monto": "1.000", "que": ""}, None, lib))
        self.assertTrue(r.texto.startswith("Anotado: entraron 1.000 €"), r.texto)
        r = asyncio.run(herramientas.de_la_secretaria("gasto", {"monto": "20", "que": "almuerzo"}, None, lib))
        self.assertTrue(r.texto.startswith("Anotado: 20 € en comida"), r.texto)

    def test_lo_de_pesos_sigue_sin_preguntar(self):
        lib = secretaria.Libreta()
        for monto in ("20 mil", "$35.000", "50.000"):
            r = asyncio.run(herramientas.de_la_secretaria("gasto", {"monto": monto, "que": "taxi"}, None, lib))
            self.assertTrue(r.texto.startswith("Anotado: $"), (monto, r.texto))
        self.assertIsNone(secretaria.moneda_guardada())

    def test_frases_de_la_moneda(self):
        for frase, m in (("de ahora en adelante todo en euros", "EUR"), ("todo en dólares", "USD"),
                         ("usa pesos", "COP"), ("mis cuentas en euros", "EUR"), ("la moneda es euros", "EUR"),
                         ("desde ahora en dólares", "USD")):
            self.assertEqual(rapido.mirar(frase), ("moneda", m), frase)
        self.assertIn("moneda", capacidades.SOLO_RAPIDO)

    def test_agrega_una_cifra_es_un_ingreso(self):
        for frase, monto, que in (("agrega 1.000", "1.000", ""), ("agrega 1.000 euros", "1.000 euros", ""),
                                  ("agrega mil cincuenta", "1.050", ""), ("suma 500 euros a mi cuenta", "500 euros", ""),
                                  ("apunta 1.000 euros de ingreso", "1.000 euros", ""),
                                  ("agrega 1.000 de la venta", "1.000", "la venta")):
            self.assertEqual(rapido.mirar(frase), ("hacer", "secretaria", "ingreso", {"monto": monto, "que": que}),
                             frase)
        self.assertEqual(rapido.mirar("agrega 2 tomates a la lista")[2], "lista_agregar")

    def test_apuntar_no_pide_si_aunque_antes_leyera_de_fuera(self):
        t = tempfile.mkdtemp()
        for args, tarea in (({"accion": "lista_agregar", "lista": "mercado", "cosas": "leche"}, "agrega leche al mercado"),
                            ({"accion": "lista_agregar", "lista": "mercado", "cosas": "pan"},
                             "agrega pan a la lista del mercado"),
                            ({"accion": "ingreso", "monto": "1.000", "que": ""}, "agrega 1.000"),
                            ({"accion": "gasto", "monto": "20", "que": "taxi"}, "suma 20 de taxi")):
            self.assertEqual(frenos.decidir("secretaria", args, tarea, t, True, False, True)[0], frenos.LIBRE, tarea)


class LasCuentasEnElNucleo(BaseFase1, _LibretaPropia):
    async def asyncSetUp(self):
        self._libreta_propia()
        await super().asyncSetUp()

    async def asyncTearDown(self):
        await super().asyncTearDown()
        self._sin_libreta_propia()

    async def test_agrega_mil_en_euros_sin_confirmar(self):
        clases = []
        tarjeta = self.nucleo.tarjeta

        def mira(id, clase, *a, **k):
            clases.append(clase)
            return tarjeta(id, clase, *a, **k)
        self.nucleo.tarjeta = mira
        await self.cara.pedir("agrega 1.000")
        m = await self.final()
        self.assertIn("¿1.000 en pesos, euros o dólares?", m["texto"])
        await self.cara.pedir("de ahora en adelante en euros")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "Anotado" in m.get("texto", ""), 5)
        self.assertTrue(m["texto"].startswith("Anotado: entraron 1.000 €"), m["texto"])
        # otro ingreso (de otra cosa): sin preguntar. El mismo exacto sí pregunta «¿es otro?» (JC 01/12: eso está bien)
        await self.cara.pedir("agrega 1.000 de la venta")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "Anotado" in m.get("texto", ""), 5)
        self.assertTrue(m["texto"].startswith("Anotado: entraron 1.000 €"), m["texto"])
        self.assertIn("te quedan 2.000 €", m["texto"])
        await self.cara.pedir("todo en dólares")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "dólares" in m.get("texto", ""), 5)
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual(secretaria.moneda_guardada(), "USD")
        self.assertNotIn("pregunta", clases, "anotar no pide «sí»")
        self.assertEqual(self.ia.pedidos, [], "todo por código")

    async def test_la_lista_tras_leer_de_fuera_sin_confirmar(self):
        self.nucleo.leyo_de_fuera = True
        with mock.patch.object(self.nucleo, "_fuera_de_antes", return_value=True):
            await self.cara.pedir("agrega leche a la lista del mercado")
            m = await self.final()
        self.assertEqual(m["clase"], "hecho", m["texto"])
        self.assertIn("leche", m["texto"].lower())


# ───────────────────────── 4. lo pedido mientras piensa no se pierde ─────────────────────────
class ContestaALaIa(unittest.TestCase):
    def test_la_lista_nombrada_es_una_orden(self):
        r = rapido.mirar("agrega leche a la lista del mercado")
        self.assertFalse(nucleo_mod.contesta_a_la_ia(r, "quieres que anada el repositorio de anydesk"))
        self.assertFalse(nucleo_mod.contesta_a_la_ia(r, "que le agrego a la lista del mercado"))
        suelta = ("hacer", "secretaria", "lista_agregar", {"lista": "", "cosas": "tomate"})
        self.assertTrue(nucleo_mod.contesta_a_la_ia(suelta, "que cosas le pongo a la lista"))
        self.assertFalse(nucleo_mod.contesta_a_la_ia(suelta, "quieres que agregue el repositorio"))


class _IaLenta(BaseFase1):
    def proveedores(self):
        self.ia = ServidorIA(texto="Vale.", primera_espera=1.5).arrancar()
        return [nube("groq", self.ia)]


class LaOrdenNuevaEspera(_IaLenta):
    async def test_se_dice_y_se_hace_al_terminar(self):
        await self.cara.pedir("cuéntame algo de la historia de Roma")
        await asyncio.sleep(0.3)
        self.assertTrue(self.nucleo.actual and not self.nucleo.actual.done())
        await self.cara.pedir("cuéntame algo de la historia de Grecia")
        await self.cara.esperar(lambda m: m["tipo"] == "paso" and m["texto"] == "Un momento: termino esto y lo hago.", 3)
        # alguien le habla encima (el barge-in): lo de delante se suelta, pero lo que esperaba sigue en la cola
        self.nucleo.parar(avisar=False, olvidar_pregunta=False, fondo=False)
        self.assertEqual(self.nucleo.cola.qsize(), 1)
        for _ in range(60):
            if any("Grecia" in str(p["cuerpo"].get("messages", "")) for p in self.ia.pedidos):
                break
            await asyncio.sleep(0.1)
        self.assertTrue(any("Grecia" in str(p["cuerpo"].get("messages", "")) for p in self.ia.pedidos),
                        "lo pedido después se hizo")

    async def test_para_si_vacia_la_cola(self):
        await self.cara.pedir("cuéntame algo de la historia de Roma")
        await asyncio.sleep(0.3)
        await self.cara.pedir("cuéntame algo de la historia de Grecia")
        await asyncio.sleep(0.1)
        await self.cara.pedir("para")
        await asyncio.sleep(0.1)
        self.assertEqual(self.nucleo.cola.qsize(), 0)

    async def test_lo_rapido_va_a_la_vez(self):
        await self.cara.pedir("cuéntame algo de la historia de Roma")
        await asyncio.sleep(0.3)
        await self.cara.pedir("agrega leche a la lista del mercado")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "leche" in m.get("texto", "").lower(), 3)
        self.assertEqual(m["clase"], "hecho", m["texto"])


if __name__ == "__main__":
    unittest.main()
