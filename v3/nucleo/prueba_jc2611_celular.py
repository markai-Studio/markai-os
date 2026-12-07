"""El celular de JC es un iPhone (Asus 26/11, la 2511), cada arreglo con su prueba:

1. iPhone: iOS duerme la app KDE Connect y su red cuando no está abierta (README de invent.kde.org/network/kdeconnect-ios).
   Si no se alcanza: «Abre la app en tu iPhone y vuelvo a intentarlo», y la guía lo reintenta sola un minuto (y hace lo
   pedido en cuanto aparece). Sonar con la app cerrada no existe en iOS: se dice («Buscar» de Apple). El QR de la App
   Store si dijo «iPhone»; dónde queda lo mandado (Fotos / Archivos › KDE Connect).
3. El ratón a distancia seguía encendido (12:34, kdeconnect.plugin.mousepad): se emparejó desde el celular y
   apagar_plugins solo corría al emparejar con Markai. Ahora se apaga al arrancar para todo emparejado (y se reintenta
   si no sale), salvo el que la persona encendió con su botón.
4. Tras un «no_alcanzable», ni el camino rápido se lo pasa a la IA ni la IA hace su «plan B» (captura, copia…).
(El 2, los desvíos fuera de /etc/xdg/autostart, está en v3/sistema/prueba_actualizacion.py.)

Uso: python3 -m unittest prueba_jc2611_celular   (desde v3/nucleo)
"""
import asyncio
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import celular
import rutas
from prueba_ecosistema import CEL, CelularFalso, ConCelular
from prueba_jc2511 import _formato_qr
from prueba_nucleo import herramienta
from prueba_persona import BaseFase1

IOS = '"kdeconnect_battery" "kdeconnect_clipboard" "kdeconnect_findmyphone" "kdeconnect_ping" "kdeconnect_share"'
ANDROID = IOS + ' "kdeconnect_sftp" "kdeconnect_notifications" "kdeconnect_telephony" "kdeconnect_sms"'


class CelularDeVerdad(CelularFalso):
    """Como CelularFalso, y además contesta lo que KDE Connect dice del aparato (supportedPlugins) y el ratón."""

    def __init__(self, *a, plugins="", raton_falla=0, sin_respuesta=0, **k):
        super().__init__(*a, **k)
        self.plugins, self.raton_falla = plugins, raton_falla
        self.sin_respuesta = sin_respuesta   # vueltas en que isPluginEnabled no contesta
        self.encendidos = {p: True for p in celular.PLUGINS_APAGADOS}   # KDE Connect los trae encendidos

    @property
    def raton(self):
        return self.encendidos["kdeconnect_mousepad"]

    def __call__(self, argv, espera=15):
        r = super().__call__(argv, espera)
        if argv[-1:] == ["supportedPlugins"]:
            n = self.plugins.count('"')
            return (0, f"as {n // 2} {self.plugins}") if self.plugins else (1, "")
        if argv[-4:-2] == ["setPluginEnabled", "sb"]:
            if argv[-2] == "kdeconnect_mousepad" and self.raton_falla:   # aún no está su objeto en D-Bus
                self.raton_falla -= 1
                return 1, ""
            self.encendidos[argv[-2]] = argv[-1] == "true"
        if argv[-3:-1] == ["isPluginEnabled", "s"]:
            if self.sin_respuesta:
                if argv[-1] == celular.PLUGINS_APAGADOS[-1]:
                    self.sin_respuesta -= 1
                return 0, ""
            return 0, f"b {'true' if self.encendidos.get(argv[-1], True) else 'false'}"
        return r


# ───────────────────────── 1. el iPhone ─────────────────────────
class EsIphone(ConCelular):
    def test_por_el_nombre(self):
        self.assertTrue(celular.es_iphone(CEL, "iPhone di Marco", CelularDeVerdad()))
        self.assertTrue(celular.es_iphone(CEL, "iPad de Ana", CelularDeVerdad()))
        self.assertFalse(celular.es_iphone(CEL, "Galaxy A54", CelularDeVerdad()))

    def test_por_lo_que_trae_y_se_apunta(self):
        self.assertFalse(celular.es_iphone(CEL, "Mi teléfono", CelularDeVerdad(plugins=ANDROID)))
        self.assertTrue(celular.es_iphone(CEL, "Mi teléfono", CelularDeVerdad(plugins=IOS)))
        # luego, sin alcanzarlo (KDE Connect ya no dice qué trae), se sabe igual
        self.assertTrue(celular.es_iphone(CEL, "Mi teléfono", CelularDeVerdad()))


class IphoneDormido(ConCelular):
    def setUp(self):
        super().setUp()
        self.emparejar("iPhone di Marco")
        self.correr = CelularDeVerdad(lista=f"- iPhone di Marco: {CEL} (paired)\n")

    def test_sonar_dice_que_abra_la_app_y_reintenta_un_minuto(self):
        r = asyncio.run(celular.celular({"que": "sonar"}, None, self.correr))
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "no_alcanzable")
        self.assertIn("Abre la app en tu iPhone y vuelvo a intentarlo", r.texto)
        self.assertIn("«Buscar» de Apple", r.texto, "con la app cerrada no suena: se dice claro")
        self.assertNotIn("No pude", r.texto)
        guia = r.datos["guia_celular"]
        self.assertEqual(guia["tope"], 60.0)
        self.assertEqual(guia["despues"], {"herramienta": "respaldo", "accion": "celular", "args": {"que": "sonar"}})
        self.assertNotIn("--ring", sum(self.correr.ordenes, []))

    def test_mandar_un_archivo_tambien(self):
        (self.casa / "Descargas" / "playa.jpg").write_text("jpg")
        r = asyncio.run(celular.enviar({"archivo": "Descargas/playa.jpg"}, self.casa, self.correr))
        self.assertEqual(r.motivo, "no_alcanzable")
        self.assertIn("Abre la app en tu iPhone", r.texto)
        self.assertEqual(r.datos["guia_celular"]["despues"]["accion"], "enviar_celular")

    def test_un_android_dormido_tambien_tiene_su_guia(self):
        self.emparejar("Galaxy A54")
        correr = CelularDeVerdad(lista=f"- Galaxy A54: {CEL} (paired)\n")
        r = asyncio.run(celular.celular({"que": "bateria"}, None, correr))
        self.assertEqual(r.motivo, "no_alcanzable")
        self.assertIn("Abre KDE Connect en tu celular", r.texto)
        self.assertNotIn("iPhone", r.texto)
        self.assertEqual(r.datos["guia_celular"]["tope"], 60.0)


class IphoneDespierto(ConCelular):
    def setUp(self):
        super().setUp()
        self.emparejar("iPhone di Marco")
        self.correr = CelularDeVerdad(lista=f"- iPhone di Marco: {CEL} (paired and reachable)\n")

    def test_suena_con_la_app_abierta(self):
        r = asyncio.run(celular.celular({"que": "sonar"}, None, self.correr))
        self.assertTrue(r.ok, r.texto)
        self.assertIn(["kdeconnect-cli", "-d", CEL, "--ring"], self.correr.ordenes)
        self.assertIn("app KDE Connect está abierta", r.texto)

    def test_lo_mandado_dice_donde_queda_en_el_iphone(self):
        (self.casa / "Descargas" / "playa.jpg").write_text("jpg")
        r = asyncio.run(celular.enviar({"archivo": "Descargas/playa.jpg"}, self.casa, self.correr))
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Fotos", r.texto)
        self.assertIn("Archivos › KDE Connect", r.texto)
        self.assertNotIn("Descargas)", r.texto)

    def test_los_avisos_dicen_que_en_iphone_solo_con_la_app_abierta(self):
        r = asyncio.run(celular.celular({"que": "avisos_si"}, None, self.correr))
        self.assertIn("En iPhone solo llegan con la app KDE Connect abierta", r.texto)


class QrDeLaAppStore(ConCelular):
    def test_forma_y_formato(self):
        m = celular.QR_KDECONNECT_IPHONE
        self.assertEqual(len(m), 33, "versión 4")
        self.assertTrue(all(len(f) == 33 and set(f) <= {"0", "1"} for f in m))
        buscador = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
        self.assertEqual([f[:7] for f in m[:7]], buscador)
        self.assertEqual([f[-7:] for f in m[:7]], buscador)
        self.assertEqual([f[:7] for f in m[-7:]], buscador)
        d = _formato_qr(m)
        self.assertIsNotNone(d)
        self.assertEqual(d >> 3, 0, "corrección M")
        self.assertEqual(celular.URL_APP_IPHONE, "https://apps.apple.com/app/kde-connect/id1580245991")

    def test_empareja_mi_iphone_lleva_el_de_la_app_store(self):
        self.assertEqual(celular.entender(rutas.normal("empareja mi iPhone")),
                         ("hacer", "respaldo", "celular", {"que": "emparejar", "iphone": True}))
        self.assertEqual(celular.entender(rutas.normal("empareja mi celular")),
                         ("hacer", "respaldo", "celular", {"que": "emparejar"}))
        correr = CelularDeVerdad(lista="")
        r = asyncio.run(celular.celular({"que": "emparejar", "iphone": True}, None, correr))
        self.assertEqual(r.datos["qr"], list(celular.QR_KDECONNECT_IPHONE))
        self.assertIn("App Store", r.texto)
        r = asyncio.run(celular.celular({"que": "emparejar"}, None, correr))
        self.assertEqual(r.datos["qr"], list(celular.QR_KDECONNECT))
        self.assertIn("Con un iPhone, búscala en la App Store", r.texto)


# ───────────────────────── 3. el ratón a distancia ─────────────────────────
class RatonSiempreApagado(ConCelular):
    def setUp(self):
        super().setUp()
        celular.RATON_APAGADO.clear()
        celular.SIN_RESPUESTA.clear()
        self.addCleanup(celular.RATON_APAGADO.clear)
        self.addCleanup(celular.SIN_RESPUESTA.clear)
        celular._poner_ajuste("celular_redes", ["Casa"])

    def test_emparejado_desde_el_celular_se_apaga_al_arrancar(self):
        # el emparejamiento no pasó por Markai (lo pidió el iPhone): apagar_plugins nunca corrió
        self.emparejar("iPhone di Marco")
        correr = CelularDeVerdad(en_marcha=False)
        self.assertTrue(celular.mantener(correr))
        self.assertFalse(correr.raton, "apagado")
        self.assertIn(CEL, celular.RATON_APAGADO)
        i = [o[0] for o in correr.ordenes].index("systemd-run")
        apagar = [n for n, o in enumerate(correr.ordenes) if o[-2:] == ["kdeconnect_mousepad", "false"]]
        self.assertTrue(apagar and apagar[0] > i)

    def test_si_no_sale_se_reintenta(self):
        self.emparejar()
        correr = CelularDeVerdad(raton_falla=2)
        celular.mantener(correr)
        self.assertTrue(correr.raton, "la primera vez KDE Connect aún no lo dejaba")
        self.assertNotIn(CEL, celular.RATON_APAGADO)
        celular.mantener(correr)
        celular.mantener(correr)
        self.assertFalse(correr.raton, "en la vuelta siguiente, sí")
        self.assertIn(CEL, celular.RATON_APAGADO)
        n = len(correr.ordenes)
        celular.mantener(correr)
        self.assertFalse([o for o in correr.ordenes[n:] if "kdeconnect_mousepad" in o], "ya comprobado: no se repite")

    def test_el_que_ella_encendio_con_su_boton_sigue(self):
        self.emparejar()
        correr = CelularDeVerdad()
        celular.mantener(correr)
        asyncio.run(celular.celular({"que": "raton_si"}, None, correr))
        self.assertTrue(correr.raton)
        celular.mantener(correr)
        self.assertTrue(correr.raton, "antes de las 2 horas sigue encendido")
        celular.RATON_HASTA[CEL] = 0.0
        celular.mantener(correr)
        self.assertFalse(correr.raton, "a las 2 horas, apagado")

    def test_todo_lo_delicado_se_apaga_no_solo_el_raton(self):
        """Revisión 26/11: emparejado desde el celular, también el portapapeles, el presentador y el bloqueo."""
        self.emparejar("iPhone di Marco")
        correr = CelularDeVerdad(en_marcha=False)
        celular.mantener(correr)
        self.assertEqual({p for p in celular.PLUGINS_APAGADOS if correr.encendidos[p]}, set(),
                         "nada de PLUGINS_APAGADOS encendido")
        self.assertIn(CEL, celular.RATON_APAGADO)

    def test_con_su_boton_el_raton_sigue_y_lo_demas_se_apaga(self):
        self.emparejar()
        correr = CelularDeVerdad()
        asyncio.run(celular.celular({"que": "raton_si"}, None, correr))
        correr.encendidos["kdeconnect_clipboard"] = True   # p. ej., el celular lo volvió a encender
        celular.RATON_APAGADO.discard(CEL)
        celular.mantener(correr)
        self.assertTrue(correr.raton, "el ratón que encendió ella sigue")
        self.assertFalse(correr.encendidos["kdeconnect_clipboard"], "el portapapeles, apagado")

    def test_sin_respuesta_se_reintenta_con_tope(self):
        self.emparejar()
        correr = CelularDeVerdad(sin_respuesta=2)
        with self.assertLogs("markai.nucleo", "INFO") as log:
            celular.mantener(correr)
            self.assertNotIn(CEL, celular.RATON_APAGADO, "sin respuesta no se da por apagado")
            celular.mantener(correr)
            self.assertNotIn(CEL, celular.RATON_APAGADO)
            celular.mantener(correr)
        self.assertIn(CEL, celular.RATON_APAGADO, "cuando contesta, comprobado")
        self.assertTrue(any("no confirma" in m for m in log.output), "apuntado en el registro")
        celular.RATON_APAGADO.clear()
        correr.sin_respuesta = 10 ** 6   # nunca contesta: se deja tras el tope (y se apunta)
        with self.assertLogs("markai.nucleo", "WARNING"):
            for _ in range(celular.SIN_RESPUESTA_TOPE):
                celular.mantener(correr)
        self.assertIn(CEL, celular.RATON_APAGADO)
        n = len(correr.ordenes)
        celular.mantener(correr)
        self.assertFalse([o for o in correr.ordenes[n:] if "setPluginEnabled" in o], "tras el tope, no insiste")

    def test_al_parar_kdeconnect_el_boton_no_sobrevive(self):
        self.emparejar()
        correr = CelularDeVerdad()
        asyncio.run(celular.celular({"que": "raton_si"}, None, correr))
        celular.parar_kdeconnect(correr)
        self.assertEqual(celular.RATON_HASTA, {})
        correr.en_marcha = False
        celular.mantener(correr)
        self.assertFalse(correr.raton)


# ───────────────────────── 1 y 4. en el núcleo ─────────────────────────
class IphoneEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        import tempfile
        import pathlib
        self.config = pathlib.Path(tempfile.mkdtemp(prefix="markai-kdec-"))
        (self.config / "trusted_devices").write_text(f"[{CEL}]\nname=iPhone di Marco\ntype=phone\n")
        self.correr = CelularDeVerdad(lista=f"- iPhone di Marco: {CEL} (paired)\n")
        for p in (mock.patch.object(celular, "CONFIG", self.config), mock.patch.object(celular, "CORRER", self.correr),
                  mock.patch.object(celular, "ESPERA_RED", 0), mock.patch.object(celular, "ESPERA_DAEMON", 0),
                  mock.patch.object(type(self.nucleo), "GUIA_CELULAR_PASO", 0.05),
                  mock.patch.object(self.nucleo.puente, "nube_lista", lambda: True)):   # con nube, el camino rápido
            p.start()                                                                   # se lo pasaba a la IA
            self.addCleanup(p.stop)

    def sonado(self):
        return ["kdeconnect-cli", "-d", CEL, "--ring"] in self.correr.ordenes

    async def test_haz_sonar_dormido_guia_sin_ia_y_suena_al_abrir_la_app(self):
        await self.cara.pedir("haz sonar mi celular")
        m = await self.final(espera=10)
        self.assertIn("Abre la app en tu iPhone y vuelvo a intentarlo", m["texto"])
        self.assertEqual(self.ia.pedidos, [], "ni la IA ni su plan B")
        self.assertFalse(self.sonado())
        # abre la app: la guía lo ve y lo hace sonar sola
        self.correr.lista = f"- iPhone di Marco: {CEL} (paired and reachable)\n"
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "Haciendo sonar" in m.get("texto", ""), 10)
        self.assertEqual(fin["clase"], "hecho")
        self.assertTrue(self.sonado())
        self.assertEqual(self.ia.pedidos, [])
        self.assertIsNone(self.nucleo.guia_celular)

    async def test_si_no_aparece_en_un_minuto_lo_dice_y_no_lo_guarda(self):
        with mock.patch.object(celular, "REINTENTO", 0.3):
            await self.cara.pedir("haz sonar mi celular")
            await self.final(espera=10)
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "sigue sin contestar" in m.get("texto", ""),
                                        5)
        self.assertIn("hacer sonar tu celular", m["texto"])
        self.assertIsNone(self.nucleo.celular_pedido, "no suena media hora después")
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "no ofrece emparejar nada")

    async def test_la_ia_no_hace_plan_b_si_no_se_alcanza(self):
        # Asus 26/11 12:32: «negativa con […]: plan B con celular, copias.copia, pantalla_sonido.captura»
        self.ia.texto = "No pude hacer sonar tu celular."
        self.ia.guion = [herramienta("celular", {"accion": "celular", "que": "sonar"}), "ok", "ok", "ok"]
        await self.cara.pedir("oye, no sé dónde dejé el teléfono, ayúdame a encontrarlo")
        await self.final(espera=10)
        await asyncio.sleep(0.3)
        avisos = [m for m in self.cara.recibido if m["tipo"] == "tarjeta" and "Abre la app en tu iPhone" in m["texto"]]
        self.assertTrue(avisos, [(m.get("clase"), m.get("texto")) for m in self.cara.recibido if m["tipo"] == "tarjeta"])
        self.assertEqual(len(self.ia.pedidos), 1, "tras el no_alcanzable, ni una vuelta más de la IA")
        self.assertIsNotNone(self.nucleo.guia_celular, "la guía sigue")


if __name__ == "__main__":
    unittest.main()
