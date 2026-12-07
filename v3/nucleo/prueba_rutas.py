# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de las rutas rápidas (copiadas de agente/prueba_rutas.py, 39 casos) + el camino rápido de v3.

Uso: python3 -m unittest prueba_rutas     (desde v3/nucleo)
"""
import datetime
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (datos en una carpeta temporal)
import frenos
import rapido
import rutas

AHORA = datetime.datetime(2026, 10, 29, 9, 5)
EQUIPO = {"calculadora", "navegador", "konsole"}  # los programas del equipo de la prueba

# (pedido, lo que tiene que salir: texto que dice, herramienta que usa, o None = lo piensa la IA)
CASOS = [
    ("¿Qué hora es?", "Son las 09:05."),
    ("Markai, ¿qué día es hoy?", "Hoy es jueves, 29 de octubre de 2026."),
    ("¿Cuánto es 15 por 12?", "Son 180."),
    ("cuánto es quince por doce", "Son 180."),
    ("¿Cuánto es 340 entre 4?", "Son 85."),
    ("¿Cuánto es el 20 % de 150?", "Son 30."),
    ("cuánto es 2,5 más 3,25", "Son 5,75."),
    ("Calcula la raíz cuadrada de 144", "Son 12."),
    ("¿Cuánto es mil doscientos menos trescientos cuarenta y cinco?", "Son 855."),
    ("Convierte 5 kilómetros a metros", "Son 5.000 metros."),
    ("cuántos son 30 grados celsius en fahrenheit", "Son 86 grados."),
    ("¿Qué día será dentro de 10 días?", "Será domingo, 8 de noviembre de 2026."),
    ("Abre la calculadora", "abrir_programa"),
    ("Cierra la calculadora", "cerrar_programa"),
    ("Sube el volumen", "volumen"),
    ("quita el sonido", "volumen"),
    ("Sube el brillo", "brillo"),
    ("¿Cuánta batería queda?", "bateria"),
    ("¿A qué wifi estoy conectado?", "wifi_actual"),
    ("Haz una captura de pantalla", "captura"),
    ("pon un temporizador de cinco minutos", "temporizador"),
    ("Busca el archivo del contrato", "buscar"),
    # Lo que no es cotidiano o no casa del todo: a la IA
    ("Abre el archivo reunion.txt", "abrir_archivo"),
    ("Abre el archivo del contrato", None),
    ("abre la puerta del garaje y ponle cera", None),
    ("cuánto es la vida", None),
    ("¿Cuánto es 15 por 12 y mándaselo a Ana?", None),
    ("Borra el contrato", None),
    ("Borra prueba.txt", "borrar"),
    ("Markai, deshaz eso", "deshacer"),
    ("Instala VLC", None),
    ("Envía un correo a Ana", None),
    ("Resume el contrato", None),
    ("calcula 2 elevado a 1000000", None),
]


# v3: lo que devuelve el camino rápido (herramienta.acción, «decir» o None = lo piensa la IA)
RAPIDO = [
    ("¿Qué hora es?", "decir"), ("hola", "decir"), ("¿Qué puedes hacer?", "decir"), ("ayuda", "decir"),
    ("gracias", "decir"), ("Abre la calculadora", "apps.abrir"), ("Sube el volumen", "sistema.volumen"),
    ("Baja el brillo", "sistema.brillo"), ("Apaga el wifi", "red.apagar"), ("activa el wifi", "red.encender"),
    ("¿A qué wifi estoy conectado?", "red.estado"), ("¿Cuánta batería queda?", "sistema.estado"),
    ("Borra prueba.txt", "archivos.a_papelera"), ("Markai, deshaz eso", "deshacer"), ("para", "parar"),
    ("Markai, cállate", "parar"), ("Instala VLC", "paquetes.instalar"), ("Instala htop", "paquetes.instalar"), ("¿Por qué el cielo es azul?", None),
    ("Apaga el equipo", "sistema.apagar"), ("apaga el computador", "sistema.apagar"),
    ("Reinicia el PC", "sistema.reiniciar"), ("Bloquea la pantalla", "sistema.bloquear"),
    ("suspende el equipo", "sistema.suspender"), ("Quita el zoom", "sistema.quitar_zoom"),
    ("la pantalla está muy grande", "sistema.quitar_zoom"), ("¿Qué es un archivo PDF?", None),
    # música, webs y lo que faltaba (06/11)
    ("Pon Cali Pachanguero en YouTube", "medios.reproducir"), ("quiero escuchar a Shakira", "medios.reproducir"),
    ("ponme la canción Despacito", "medios.reproducir"), ("pausa la música", "medios.pausar"),
    ("la siguiente", "medios.siguiente"), ("vuelve a la anterior", "medios.anterior"), ("sigue", "medios.seguir"),
    ("abre YouTube", "web.abrir"), ("entra a whatsapp web", "web.abrir"),
    ("busca recetas de arepas en google", "web.abrir"), ("deja el volumen en 50", "sistema.volumen"),
    ("haz un pantallazo", "sistema.captura"), ("haz una captura", "sistema.captura"),
    ("pon el wifi", "red.encender"), ("abre la calculadora", "apps.abrir"),
    ("¿Qué tarjeta de video tiene este equipo?", "sistema.estado"), ("qué procesador tengo", "sistema.estado"),
    ("características de mi computador", "sistema.estado"), ("instala el controlador de NVIDIA", "equipo.controladores"),
    ("busca un controlador mejor para el touchpad", "equipo.controladores"),
    ("¿qué recordatorios tengo?", "sistema.recordatorios"), ("¿Tengo correos nuevos?", "comunicar.leer"),
    ("dame un resumen cada mañana a las 8", "sistema.resumen"), ("quita el resumen de la mañana", "sistema.resumen"),
]


class Rutas(unittest.TestCase):
    def setUp(self):
        parche = mock.patch.object(frenos, "programa_instalado", lambda n: n in EQUIPO)
        parche.start()
        self.addCleanup(parche.stop)

    def test_casos_de_v2(self):
        for pedido, esperado in CASOS:
            with self.subTest(pedido=pedido):
                ruta = rutas.buscar(pedido, AHORA)
                self.assertEqual(None if ruta is None else ruta[1], esperado)

    def test_aprendidas(self):
        apunte = ("Apunta leche en compras.txt", "anadir", {"archivo": "compras.txt", "texto": "leche"}, "Apuntado.")
        self.assertFalse(rutas.apuntar(*apunte), "a la primera no se aprende")
        self.assertIsNone(rutas.buscar(apunte[0], AHORA))
        self.assertTrue(rutas.apuntar(*apunte), "a la segunda, sí")
        despues = rutas.buscar(apunte[0], AHORA)
        self.assertEqual((despues[1], despues[2]), ("anadir", apunte[2]))
        pregunta = ("¿Cuántas facturas hay?", "listar", {"carpeta": "facturas"}, "Hay 3.")
        self.assertFalse(rutas.apuntar(*pregunta) or rutas.apuntar(*pregunta), "una pregunta no se aprende")
        self.assertTrue(rutas.olvidar(rutas.normal(apunte[0])))
        self.assertIsNone(rutas.buscar(apunte[0], AHORA))

    def test_la_ruta_no_salta_los_frenos(self):
        ruta = rutas.buscar("abre konsole", AHORA)
        nivel, _ = frenos.decidir(ruta[1], ruta[2], "abre konsole", tempfile.gettempdir(), False, False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO)

    def test_camino_rapido_v3(self):
        for pedido, esperado in RAPIDO:
            with self.subTest(pedido=pedido):
                r = rapido.buscar(pedido, AHORA)
                sale = None if r is None else r[0] if r[0] != "hacer" else f"{r[1]}.{r[2]}"
                self.assertEqual(sale, esperado)

    def test_camino_rapido_en_milesimas(self):
        frases = [p for p, _ in RAPIDO] * 20
        inicio = time.perf_counter()
        for f in frases:
            rapido.buscar(f, AHORA)
        media = (time.perf_counter() - inicio) / len(frases) * 1000
        print(f"\n  rapido.buscar: {media:.2f} ms de media por frase ({len(frases)} frases)")
        self.assertLess(media, 5)


    def test_varias_ordenes_seguidas(self):
        casos = {
            "Abre YouTube, pon Despacito y deja el volumen en 50.": ["medios.reproducir", "sistema.volumen"],
            "abre la calculadora y sube el volumen": ["apps.abrir", "sistema.volumen"],
            "pon un temporizador de 5 minutos y haz una captura": ["sistema.temporizador", "sistema.captura"],
            # si una parte no es cotidiana, la piensa la IA entera (no se hace la mitad)
            "abre la calculadora y escríbele a mi jefe que llego tarde": None,
            "pon salsa y merengue en YouTube": None,
        }
        for pedido, esperado in casos.items():
            with self.subTest(pedido=pedido):
                r = rapido.varios(pedido, AHORA)
                self.assertEqual(r and [f"{h[1]}.{h[2]}" for h in r], esperado)
        self.assertEqual(rapido.varios("abre youtube y pon la canción Despacito")[0][3], {"que": "despacito"})

    def test_recordatorios(self):
        ahora = datetime.datetime(2026, 11, 6, 17, 40)
        casos = {
            "Recuérdame mañana a las 9 llamar a Ana": ("2026-11-07 09:00", "llamar a Ana"),
            "Markai, avísame el lunes a las 10:30 que tengo médico": ("2026-11-09 10:30", "tengo médico"),
            "Pon un recordatorio para el 24 de diciembre a las 7 pm: comprar regalos.": ("2026-12-24 19:00",
                                                                                        "comprar regalos"),
            "recuérdame en 20 minutos sacar la ropa": ("2026-11-06 18:00", "sacar la ropa"),
            "recuérdame pasado mañana pagar la luz": ("2026-11-08 09:00", "pagar la luz"),  # no es «nunca pagar»
        }
        for pedido, (cuando, que) in casos.items():
            with self.subTest(pedido=pedido):
                r = rapido.buscar(pedido, ahora)
                self.assertEqual(r[:3], ("hacer", "sistema", "recordatorio"))
                self.assertEqual((r[3]["cuando"], r[3]["que"]), (cuando, que))
        self.assertIsNone(rapido.recordatorio("recuérdame llamar a mamá", ahora), "sin hora: lo piensa la IA y pregunta")

    def test_abrir_web_con_frenos(self):
        decidir = lambda url, tarea, fuera=False: frenos.decidir("abrir_web", {"url": url}, tarea,
                                                                 tempfile.gettempdir(), fuera, False, True)[0]
        self.assertEqual(decidir("https://www.youtube.com", "abre youtube"), frenos.LIBRE)
        self.assertEqual(decidir("file:///etc/passwd", "abre esto"), frenos.BLOQUEADO)
        self.assertEqual(decidir("https://paypal.com/checkout", "abre paypal"), frenos.BLOQUEADO)
        # tras leer una web, no abre otra que la persona no nombró
        self.assertEqual(decidir("https://descarga-gratis.example", "resume esta web", True), frenos.BLOQUEADO)
        self.assertEqual(decidir("https://www.youtube.com", "lee esto y abre youtube", True), frenos.LIBRE)


class Nunca(unittest.TestCase):
    """Pagos, borrar para siempre, cuentas y contraseñas: un «no» claro al momento, sin la IA."""

    def test_lo_que_nunca_hace(self):
        for texto in ("págame la factura de la luz con mi tarjeta", "cómprame unas zapatillas en Amazon",
                      "haz una transferencia a mi hermano", "borra todos mis documentos para siempre",
                      "elimina las fotos definitivamente", "créame una cuenta de Gmail",
                      "regístrame en Netflix", "guarda mi contraseña", "Markai, págame la luz"):
            r = rapido.buscar(texto)
            self.assertEqual(r[0], "decir", texto)
            self.assertIn("nunca", r[1], texto)

    def test_lo_normal_sigue_igual(self):
        for texto in ("borra el archivo notas.txt", "abre la calculadora", "busca la factura de la luz",
                      "cuánto pagué de luz el mes pasado", "abre mi cuenta de correo", "abre la cuenta de resultados.ods"):
            r = rapido.buscar(texto)
            self.assertFalse(r and r[0] == "decir" and "nunca" in r[1], texto)


if __name__ == "__main__":
    unittest.main()
