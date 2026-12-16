# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_ingles · el camino rápido en inglés (rama idioma-en, 14/12): cada orden conocida llega a una regla de verdad
y las respuestas fijas salen en inglés."""
import datetime
import re
import unittest

import ingles
import rapido
import rutas

AHORA = datetime.datetime(2026, 12, 14, 10, 0)

# inglés → lo que tiene que hacer el camino rápido (herramienta, acción y, si importa, los datos)
CASOS = {
    "Markai, turn on dark mode": ("sistema", "tema", {"que": "oscuro"}),
    "switch to light mode": ("sistema", "tema", {"que": "claro"}),
    "turn the volume up": ("sistema", "volumen", {"modo": "subir"}),
    "turn it down": ("sistema", "volumen", {"modo": "bajar"}),
    "mute": ("sistema", "volumen", {"modo": "silenciar"}),
    "set the volume to 40%": ("sistema", "volumen", None),
    "turn the brightness up": ("sistema", "brillo", {"modo": "subir"}),
    "dim the screen": ("sistema", "brillo", {"modo": "bajar"}),
    "open the calculator": ("apps", "abrir", None),
    "open my documents": ("archivos", "abrir", None),
    "open youtube": ("web", "abrir", None),
    "close firefox": ("apps", "cerrar", None),
    "install vlc": ("paquetes", "instalar", {"nombre": "vlc"}),
    "please install OBS Studio": ("paquetes", "instalar", None),
    "uninstall vlc": ("paquetes", "quitar", {"nombre": "vlc"}),
    "set a timer for 5 minutes": ("sistema", "temporizador", {"segundos": "300"}),
    "ten minute timer": ("sistema", "temporizador", {"segundos": "600"}),
    "set an alarm for 7": ("sistema", "recordatorio", None),
    "wake me up at 6:30 am": ("sistema", "recordatorio", None),
    "remind me to take my medicine in 1 minute": ("sistema", "recordatorio", None),
    "remind me at 7 pm to call mom": ("sistema", "recordatorio", None),
    "add bread and milk to my shopping list": ("secretaria", "lista_agregar", {"lista": "mercado"}),
    "what's on my shopping list": ("secretaria", "lista_ver", {"lista": "mercado"}),
    "what's the weather in New York": ("web", "clima", None),
    "take a screenshot": ("sistema", "captura", {}),
    "lock the screen": ("sistema", "bloquear", {}),
    "turn off the wifi": ("red", "apagar", {}),
    "turn on bluetooth": ("equipo", "bluetooth", {"que": "encender"}),
    "shut down the computer": ("sistema", "apagar", {}),
    "restart the computer": ("sistema", "reiniciar", {}),
    "how much space is left": ("sistema", "estado", {"que": "disco"}),
    "empty the trash": ("archivos", "vaciar_papelera", {}),
}


class OrdenesEnIngles(unittest.TestCase):
    def test_cada_orden_llega_a_su_regla(self):
        for en, (herramienta, accion, datos) in CASOS.items():
            with self.subTest(en):
                es = ingles.a_espanol(en)
                self.assertIsNotNone(es, en)
                r = rapido.buscar(es, AHORA)
                self.assertIsNotNone(r, f"{en} → {es}")
                self.assertEqual(r[:3], ("hacer", herramienta, accion), f"{en} → {es} → {r}")
                if datos:
                    for k, v in datos.items():
                        self.assertEqual(r[3].get(k), v, f"{en} → {es} → {r}")

    def test_hora_fecha_parar_deshacer(self):
        self.assertEqual(rapido.buscar(ingles.a_espanol("what time is it"), AHORA)[0], "decir")
        self.assertEqual(rapido.buscar(ingles.a_espanol("what's today's date"), AHORA)[0], "decir")
        self.assertEqual(rapido.buscar(ingles.a_espanol("stop")), ("parar",))
        self.assertEqual(rapido.buscar(ingles.a_espanol("undo that")), ("deshacer",))

    def test_lo_desconocido_va_a_la_ia(self):
        for en in ("write me a poem about the sea", "what is the capital of Italy", "delete the folder Old Photos",
                   "hello", ""):
            self.assertIsNone(ingles.a_espanol(en), en)

    def test_los_datos_no_se_pierden(self):
        self.assertEqual(ingles.a_espanol("remind me to take my medicine in 10 minutes"),
                         "recuérdame take my medicine en 10 minutos")
        r = rapido.buscar(ingles.a_espanol("add eggs to my shopping list"), AHORA)
        self.assertIn("eggs", r[3]["cosas"])


class RespuestasEnIngles(unittest.TestCase):
    def test_respuestas(self):
        casos = {
            "Listo, tema oscuro.": "Done, dark mode.",
            "Ya tienes el tema claro.": "You already have light mode.",
            "Volumen al 40 %.": "Volume at 40%.",
            "Brillo subido.": "Brightness up.",
            "Listo, ya tienes Calculadora en pantalla.": "Done, the calculator is open.",
            "Listo, te aviso en 5 minutos.": "Done, I'll let you know in 5 minutes.",
            "Listo: mañana a las 07:00 te recuerdo «Alarma».": "Done: tomorrow at 07:00 I'll remind you “Alarma”.",
            "Son las 15:22.": "It's 15:22.",
            "Hoy es lunes, 14 de diciembre de 2026.": "Today is Monday, December 14, 2026.",
            "Pantalla bloqueada.": "Screen locked.",
        }
        for es, en in casos.items():
            self.assertEqual(ingles.a_ingles(es), en)

    def test_lo_que_ya_esta_en_ingles_no_cambia(self):
        for t in ("Done.", "Hi, I'm Markai OS.", "", None):
            self.assertEqual(ingles.a_ingles(t), t)

    def test_lo_que_falta_sale_igual_y_se_apunta(self):
        with self.assertLogs("markai.ingles", "INFO"):
            self.assertEqual(ingles.a_ingles("Dime cuál prefieres de las tres."), "Dime cuál prefieres de las tres.")


# (español, inglés esperado) por familia de respuesta; None = solo se exige que no quede español
FAMILIAS = [
    ("Listo, ya tienes la calculadora en pantalla.", "Done, the calculator is open."),
    ("No encuentro ningún programa que se llame «Zorro»."  , "I can't find any app called “Zorro”."),
    ("No he podido abrir Firefox.", "I couldn't open Firefox."),
    ("No veo abierta la ventana de Firefox.", "I don't see a window of Firefox open."),
    ("Listo, cerré Firefox.", "Done, I closed Firefox."),
    ("No veo programas abiertos.", "I don't see any open apps."),
    ("Tienes abiertos: Firefox, Calculadora.", "You have these open: Firefox, Calculadora."),
    ("Ahí tienes Informe.pdf.", "Here is Informe.pdf."),
    ("Te abrí la papelera. Tiene 3 cosas.", "I opened the trash. It has 3 items."),
    ("La papelera ya está vacía.", "The trash is already empty."),
    ("Papelera vacía: borré para siempre 4 cosas.", "Trash emptied: I permanently deleted 4 items."),
    ("Listo: pasé 2 archivos de Descargas a la papelera. Puedes recuperarlos.",
     "Done: I moved 2 files from Descargas to the trash. You can get them back."),
    ("No encuentro «nota.txt» en tu carpeta personal. En tu carpeta personal hay: a.txt, b.txt.",
     "I can't find “nota.txt” in your personal folder. In your personal folder there are: a.txt, b.txt."),
    ("Te quedan 120 GB libres en el disco.", "You have 120 GB free on the disk."),
    ("Te queda el 80 % de batería y se está cargando.", "You have 80% battery left and it's charging."),
    ("Dime si lo subo, lo bajo o a cuánto lo pongo.", "Tell me whether to turn it up, down, or to what level."),
    ("Apagando el equipo. Hasta luego.", "Shutting down. See you later."),
    ("Reiniciando el equipo. Vuelvo enseguida.", "Restarting. I'll be right back."),
    ("No he podido bloquear la pantalla.", "I couldn't lock the screen."),
    ("No he podido hacer la captura.", "I couldn't take the screenshot."),
    ("Dime cuánto tiempo: por ejemplo, 5 minutos.", "Tell me how long: for example, 5 minutes."),
    ("No tienes ningún temporizador puesto.", "You don't have any timer set."),
    ("Faltan 2 min (el temporizador de 5 min).", "2 min left (the 5 min timer)."),
    ("Quitado el temporizador de 5 min. Si fue sin querer, dime «deshaz».",
     "Removed the 5 min timer. If that was a mistake, say “undo”."),
    ("Listo: cada día a las 8:00 te recuerdo «pastilla». Para quitarlo, dime «ya no me recuerdes pastilla».",
     "Done: every day at 8:00 I'll remind you “pastilla”. To remove it, say “stop reminding me pastilla”."),
    ("Dime qué te recuerdo.", "Tell me what to remind you of."),
    ("No tienes recordatorios pendientes.", "You have no reminders set."),
    ("Quitado: «pastilla» (cada día a las 8:00). Si fue sin querer, dime «deshaz».",
     None),
    ("Agregado a la lista mercado: pan, leche. Ahora tiene 2.", "Added to the mercado list: pan, leche. It now has 2."),
    ("En la lista mercado hay 1 cosa.", "The mercado list has 1 item."),
    ("No tienes ninguna lista todavía. Dime, por ejemplo, «agrega leche a la lista del mercado».",
     "You don't have any list yet. Say, for example, “add milk to the shopping list”."),
    ("En Cali: 24 °C, con lluvia suave (se siente como 28 °C). Hoy entre 18 y 28 °C; lluvia: 30 %.", None),
    ("En Cali: 24 °C, despejado. Hoy entre 18 y 28 °C.", "In Cali: 24 °C, clear. Today between 18 and 28 °C."),
    ("Mañana en Cali: entre 9 y 18 °C, nublado. Probabilidad de lluvia: 60 %.",
     "Tomorrow in Cali: between 9 and 18 °C, cloudy. Chance of rain: 60%."),
    ("No encuentro la ciudad «Xyz». Dímela de otra forma, por ejemplo «Cali, Colombia».", None),
    ("Son las 3:05.", "It's 3:05."),
    ("Estás conectado al wifi «Casa».", "You're connected to the wifi “Casa”."),
    ("Estás conectado por cable, pero sin internet.", "You're connected by cable, but there's no internet."),
    ("Wifi apagado.", "Wifi off."),
    ("Bluetooth apagado.", "Bluetooth off."),
    ("No veo redes wifi cerca.", "I don't see any wifi networks nearby."),
    ("Instalado vlc.", "Installed vlc."),
    ("vlc ya estaba instalado.", "vlc was already installed."),
    ("«vlc» no está instalado.", "“vlc” isn't installed."),
    ("Ahora no tengo internet, así que no puedo ponerte «Shakira». Revisa el wifi (arriba a la derecha) y pídemelo otra vez.", None),
    ("La pantalla está bloqueada. Desbloquéala y lo hago.", "The screen is locked. Unlock it and I'll do it."),
    ("Eso lo hace el administrador del equipo.", "The computer's administrator does that."),
]
# Las que salen de los camino rápido sin IA y no deben quedar en español (ejemplos de cada familia)
SIN_IA = [t for t, _ in FAMILIAS]


class FamiliasNuevas(unittest.TestCase):
    def test_familias(self):
        for es, en in FAMILIAS:
            with self.subTest(es):
                r = ingles.a_ingles(es)
                if en:
                    self.assertEqual(r, en)

    def test_nada_queda_en_espanol(self):
        for es in SIN_IA:
            with self.subTest(es):
                self.assertIsNone(ingles._ESPANOL.search(re.sub(r"“[^”]*”|\S+\.(?:txt|pdf)", "", ingles.a_ingles(es))),
                                  ingles.a_ingles(es))

    def test_varias_frases_seguidas(self):
        self.assertEqual(ingles.a_ingles("Pantalla bloqueada. Listo."), "Screen locked. Done.")

    def test_hora_fecha_reales(self):
        self.assertEqual(ingles.a_ingles(rutas._hora(None, AHORA)[1]), "It's 10:00.")


if __name__ == "__main__":
    unittest.main()
