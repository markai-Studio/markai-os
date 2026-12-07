# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que ya funcionaba no se puede perder (JC, 08/11: «con avances perdemos cosas»). Cada fallo que encontró JC en
el Asus queda aquí como prueba, para que no vuelva. Sin red ni IA.

Uso: python3 prueba_regresion.py     (desde v3/nucleo)
"""
import asyncio
import pathlib
import socket
import tempfile
import unittest
import urllib.error
from unittest import mock

import dobles  # noqa: F401  (datos en una carpeta temporal)
import brazo
import frenos
import herramientas
import rapido
import secretaria


class ConectarIA(unittest.TestCase):
    """Asus 08/11: con una frase que no encajaba, contestaba la IA local inventando «no hay conexión a Groq»."""

    def test_frases_de_groq(self):
        for frase in ("conecta mi IA de Groq", "conecta groq", "quiero conectar grok", "pon la clave de groq aquí",
                      "Groq", "conectar groq por favor", "mete mi llave de groq", "configura grok"):
            self.assertEqual(rapido.buscar(frase), ("conectar_ia", "groq"), frase)
        self.assertEqual(rapido.buscar("quiero usar Claude con mi cuenta"), ("conectar_ia", "claude"))

    def test_abrir_la_web_sigue(self):
        self.assertEqual(rapido.buscar("pon chatgpt")[1:3], ("web", "abrir"))
        self.assertEqual(rapido.buscar("ponme claude en el navegador")[1:3], ("web", "abrir"))

    def test_no_se_lo_lleva_todo(self):
        self.assertIsNone(rapido.buscar("¿qué es groq?"))
        self.assertNotEqual((rapido.buscar("abre claude") or [None])[0], "conectar_ia")  # la web de Claude


class NoSeLasLleva(unittest.TestCase):
    """Revisión 08/11: los atajos nuevos no pueden quitarle frases a lo que ya había."""

    def test_frases(self):
        for frase in ("quiero abrir chatgpt", "instala claude", "tengo que enviar un correo a Ana",
                      "comparte este archivo con Ana", "¿qué hay?", "pon chatgpt", "quiero hablar con chatgpt",
                      "quiero saber quién es claude monet", "borra la clave de groq", "no quiero usar groq",
                      "cuánto cuesta la api de openai", "mi cuenta de chatgpt no funciona"):
            r = rapido.buscar(frase)
            self.assertNotIn((r or [None, None])[0:2], [("conectar_ia",), ("hacer", "secretaria"), ("hacer", "equipo")],
                             frase)
            self.assertNotEqual((r or [None])[0], "conectar_ia", frase)


class YouTube(unittest.TestCase):
    """Asus 08/11: sin internet decía «no encontré» en vez de «no tengo internet»; y un error de YouTube (429)
    no puede convertirse en «sin internet»."""

    def poner(self, fallo):
        b = brazo.BrazoSesion()
        abiertas = []

        async def orden(*argv, **k):
            abiertas.append(argv)
            return 0, ""
        with mock.patch.object(brazo.herramientas, "video_de_youtube", side_effect=fallo), \
                mock.patch.object(brazo, "_orden", orden), mock.patch.object(b, "_medios", mock.AsyncMock()):
            r = asyncio.run(b._medios_reproducir(que="pedro infante"))
        return r, abiertas

    def test_sin_internet(self):
        r, abiertas = self.poner(urllib.error.URLError(socket.gaierror(-3, "sin nombre")))
        self.assertFalse(r["ok"])
        self.assertIn("no tengo internet", r["texto"])
        self.assertFalse(abiertas)

    def test_youtube_contesta_mal(self):
        r, abiertas = self.poner(urllib.error.HTTPError("https://www.youtube.com", 429, "muchas", {}, None))
        self.assertTrue(r["ok"])
        self.assertIn("youtube.com/results", abiertas[0][1])

    def test_lento(self):
        r, abiertas = self.poner(urllib.error.URLError(TimeoutError("lento")))
        self.assertTrue(r["ok"])
        self.assertTrue(abiertas)


class LoDeSiempre(unittest.TestCase):
    """Frases que JC ya usaba y funcionaban: siguen yendo al mismo sitio."""

    def test_rutas(self):
        casos = {"pon una canción de pedro infante en youtube": ("hacer", "medios", "reproducir"),
                 "ponme salsa en youtube": ("hacer", "medios", "reproducir"),
                 "abre youtube": ("hacer", "web", "abrir"),
                 "¿tengo internet?": ("hacer", "red", "estado"),
                 "conecta mi correo": ("conectar_correo",),
                 "¿tengo correos nuevos?": ("hacer", "comunicar", "leer"),
                 "hola": ("decir",),
                 "recuérdame mañana a las 9 llamar a Ana": ("hacer", "sistema", "recordatorio")}
        for frase, esperado in casos.items():
            r = rapido.buscar(frase)
            self.assertIsNotNone(r, frase)
            self.assertEqual(tuple(r[:len(esperado)]), esperado, frase)


class Gastos(unittest.TestCase):
    """Asus 10/11: «500 euros» en bucle, varios gastos en uno, ingresos que no entraban y «muéstrame mis gastos» que
    no encontraba nada (11 de 15 frases normales fallaban)."""

    FRASES = {"gasté 20 mil en gasolina": ("gasto", "20 mil", "gasolina"),
              "hoy gasté 30 mil en el almuerzo": ("gasto", "30 mil", "el almuerzo"),
              "pagué la luz, 120 mil": ("gasto", "120 mil", "la luz"),
              "compré unos tenis por 200 mil": ("gasto", "200 mil", "unos tenis"),
              "50 lucas de mercado": ("gasto", "50 lucas", "mercado"),
              "gasté 50 euros en gasolina": ("gasto", "50 euros", "gasolina"),
              "500 € en zapatos": ("gasto", "500 €", "zapatos"),
              "se me fueron 15 dólares en Netflix": ("gasto", "15 dolares", "Netflix"),
              "me pagaron la quincena, 1,2 millones": ("ingreso", "1,2 millones", "la quincena"),
              "me consignaron 1.200.000 del arriendo": ("ingreso", "1.200.000", "arriendo"),
              "anota un ingreso de 300 mil": ("ingreso", "300 mil", ""),
              "me pagaron 500 euros": ("ingreso", "500 euros", "")}

    def test_frases(self):
        for frase, (tipo, monto, que) in self.FRASES.items():
            self.assertEqual(rapido.buscar(frase)[1:], ("secretaria", tipo, {"monto": monto, "que": que}), frase)
        for frase in ("¿cuánto he gastado este mes?", "muéstrame mis gastos", "mis gastos de este mes", "¿cómo voy de plata?",
                      "¿cuánto me queda?"):
            self.assertEqual(rapido.buscar(frase)[1:3], ("secretaria", "cuentas"), frase)
        self.assertEqual(rapido.buscar("¿cuánto he gastado en comida?")[3], {"que": "comida"})
        self.assertEqual(rapido.buscar("debes meter un ingreso")[2:], ("ingreso", {"monto": "", "que": ""}))

    def test_cifras_con_moneda(self):
        self.assertEqual(secretaria.dinero("50 euros"), (50, "EUR"))
        self.assertEqual(secretaria.dinero("500 €"), (500, "EUR"))
        self.assertEqual(secretaria.dinero("15 dólares"), (15, "USD"))
        self.assertEqual(secretaria.dinero("500 pesos"), (500, "COP"))
        self.assertEqual(secretaria.dinero("12,50 euros"), (12.5, "EUR"))
        self.assertIsNone(secretaria.dinero("50"))  # ¿50 pesos o 50 mil? se pregunta

    def test_varios_en_un_mensaje(self):
        frase = "gasté 50 mil en gasolina, 10 mil en pan y 300 mil en zapatos"
        self.assertIsNone(rapido.buscar(frase))
        self.assertEqual([o[3]["monto"] for o in rapido.varios(frase)], ["50 mil", "10 mil", "300 mil"])

    def test_pregunta_una_vez_y_la_respuesta_cierra(self):
        lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "s.json")
        r = asyncio.run(herramientas.de_la_secretaria("gasto", {"monto": "50", "que": "gasolina"}, None, lib))
        self.assertIn("NO ANOTADO", r.texto)
        self.assertEqual(rapido.buscar("mil")[1:], ("secretaria", "gasto", {"monto": "50 mil", "que": "gasolina"}))
        asyncio.run(herramientas.de_la_secretaria("ingreso", {"monto": "", "que": ""}, None, lib))
        self.assertEqual(rapido.buscar("300 mil del arriendo")[2:], ("ingreso", {"monto": "300 mil",
                                                                                 "que": "arriendo"}))
        self.assertIsNone(rapido.buscar("mil"))  # ya no se espera nada

    def test_lo_anotado_se_ve(self):
        lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "s.json")
        for monto, que in (("20 mil", "gasolina"), ("500 euros", "zapatos")):
            asyncio.run(herramientas.de_la_secretaria("gasto", {"monto": monto, "que": que}, None, lib))
        with mock.patch.object(secretaria, "Libreta", lambda: lib):
            r = asyncio.run(herramientas.ejecutar("secretaria", "consultar", {"texto": "mis gastos"}, None))
        self.assertIn("gasolina | −$20.000 |", r.texto)   # lo último, en tabla (JC 14/11)
        self.assertIn("zapatos | −500 € |", r.texto)


class SinInternetAlMomento(unittest.TestCase):
    """Asus 10/11: sin wifi se quedaba pensando y acababa en «me está costando». Se dice al momento."""

    def test_sin_red_no_se_intenta_la_nube(self):
        import puente
        llamadas = []

        class Nube:
            local, nombre, entrena, llave, modelos, fuera_hasta, modelo_fuera, estado = (False, "groq", False, False,
                                                                                         ["m"], 0, {}, "listo")

            async def chat(self, *a, **k):
                llamadas.append(a)
                yield ("texto", "hola")

        p = puente.Puente([Nube()], leer_llave=lambda *_: None, datos=pathlib.Path(tempfile.mkdtemp()))
        with mock.patch.object(puente, "hay_internet", return_value=False):
            async def pedir():
                return [ev async for ev in p.responder([{"role": "user", "content": "hola"}])]
            with self.assertRaises(puente.NadieDisponible) as e:
                asyncio.run(pedir())
        self.assertEqual(e.exception.motivo, "sin_red")
        self.assertEqual(llamadas, [])


class CarpetasYMicro(unittest.TestCase):
    """Asus 10/11: «abre documentos» no encontraba nada; «revisa el micrófono» no probaba el micrófono."""

    def test_rutas(self):
        for frase, nombre in (("abre documentos", "documentos"), ("abre mis descargas", "descargas"),
                              ("abre mis fotos", "imagenes"), ("abre mi carpeta", ".")):
            self.assertEqual(rapido.buscar(frase)[1:], ("archivos", "abrir", {"archivo": nombre}), frase)
        for frase in ("revisa el micrófono", "¿me escuchas?", "prueba el micro", "el micrófono no funciona"):
            self.assertEqual(rapido.buscar(frase), ("probar_micro",), frase)
        self.assertEqual(rapido.buscar("abre la calculadora")[1:3], ("apps", "abrir"))


class NoEsPlata(unittest.TestCase):
    """Revisión 10/11: frases con números que no son dinero no se apuntan, y una cifra pendiente no se come otra orden."""

    def test_no_son_movimientos(self):
        for frase in ("recibí 2 mensajes de María", "me llegaron 3 correos", "gané 3 partidas", "compré entradas para el 20",
                      "pagué la luz el 15", "me llegó la factura de 80 mil", "cuánto llevo de batería"):
            self.assertNotEqual((rapido.buscar(frase) or [None, None])[1], "secretaria", frase)
        self.assertEqual(rapido.buscar("cuánto gasté en total")[2:], ("cuentas", {}))

    def test_la_espera_no_se_come_otra_orden(self):
        for frase, tipo in (("me pagaron 2 millones", "ingreso"), ("gasté 30 mil en pan", "gasto")):
            secretaria.falta_cifra("gasto", "gasolina", "")
            r = rapido.buscar(frase)
            self.assertEqual(r[2], tipo, frase)
            self.assertNotEqual(r[3]["que"], "gasolina", frase)
        secretaria.falta_cifra("gasto", "gasolina", "")
        self.assertIsNone(rapido.buscar("llama al 3001234567"))

    def test_no_lo_he_enviado_no_se_corrige(self):
        import nucleo
        t = "Tu correo aún no está conectado, así que no lo he enviado: guardé el texto."
        self.assertEqual(nucleo.honesta(t, set()), t)


class AlarmaEnUnMinuto(unittest.TestCase):
    """Asus 10/11: «recuérdame en 1 minuto tomar agua» no sonó. Al cortar los segundos sonaba antes o se daba por
    pasada si se tardaba en pensar; ahora guarda los segundos y lo que llega un poco tarde suena enseguida."""

    def poner(self, cuando):
        import datetime, pathlib, tempfile
        b = brazo.BrazoSesion()
        carpeta = pathlib.Path(tempfile.mkdtemp())

        async def orden(*argv, **k):
            return 0, ""
        with mock.patch.object(brazo, "_orden", orden), mock.patch.object(type(b), "RECORDATORIOS", carpeta):
            r = asyncio.run(b._sistema_recordatorio(cuando=cuando, que="tomar agua"))
        timers = list(carpeta.glob("*.timer"))
        return r, (timers[0].read_text() if timers else "")

    def test_guarda_los_segundos(self):
        import datetime
        ahora = datetime.datetime(2026, 11, 10, 15, 0, 40)
        r = rapido.recordatorio("recuérdame en 1 minuto tomar agua", ahora)
        self.assertEqual(r[3], {"cuando": "2026-11-10 15:01:40", "que": "tomar agua"})

    def test_con_segundos_se_pone_exacto(self):
        import datetime
        luego = datetime.datetime.now().replace(microsecond=0) + datetime.timedelta(seconds=90)
        r, timer = self.poner(f"{luego:%Y-%m-%d %H:%M:%S}")
        self.assertTrue(r["ok"], r)
        self.assertIn(f"OnCalendar={luego:%Y-%m-%d %H:%M:%S}", timer)

    def test_un_poco_tarde_suena_enseguida(self):
        import datetime
        antes = datetime.datetime.now() - datetime.timedelta(seconds=40)
        r, timer = self.poner(f"{antes:%Y-%m-%d %H:%M:%S}")
        self.assertTrue(r["ok"], r)
        self.assertTrue(timer)

    def test_muy_pasado_no(self):
        import datetime
        antes = datetime.datetime.now() - datetime.timedelta(hours=2)
        r, _ = self.poner(f"{antes:%Y-%m-%d %H:%M}")
        self.assertFalse(r["ok"])


class CerrarYFrases(unittest.TestCase):
    """Asus 11/11: «cierra la calculadora» decía «no disponible» (cerrar no existía); «cierra YouTube», «revisar
    micrófono» y «abre carpeta» no se entendían."""

    def test_frases(self):
        casos = {"cierra youtube": ("apps", "cerrar", {"nombre": "navegador"}),
                 "Cierra YouTube.": ("apps", "cerrar", {"nombre": "navegador"}),
                 "abre carpeta": ("archivos", "abrir", {"archivo": "."}),
                 "abre la carpeta de documentos": ("archivos", "abrir", {"archivo": "documentos"})}
        for frase, esperado in casos.items():
            self.assertEqual(rapido.buscar(frase)[1:], esperado, frase)
        for frase in ("Revisar micrófono", "revisar el micrófono", "pruébame el micrófono"):
            self.assertEqual(rapido.buscar(frase), ("probar_micro",), frase)

    def test_cerrar_existe(self):
        import pathlib, tempfile
        carpeta = pathlib.Path(tempfile.mkdtemp())
        (carpeta / "org.kde.kcalc.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=KCalc\nGenericName[es]=Calculadora científica\nExec=kcalc %u\n")
        b = brazo.BrazoSesion()
        ordenes = []

        async def orden(*argv, **k):
            ordenes.append(argv)
            return 0, ""
        with mock.patch.object(brazo.frenos, "CARPETAS_PROGRAMAS", [carpeta]), mock.patch.object(brazo, "_orden", orden), \
                mock.patch.object(brazo.platform, "system", return_value="Linux"):
            r = asyncio.run(b._apps_cerrar(nombre="calculadora"))
        self.assertTrue(r["ok"], r)
        self.assertEqual(ordenes[0][0], "pkill")
        self.assertEqual(ordenes[0][-1], "kcalc")


class VozPregrabada(unittest.TestCase):
    """JC 11/11: «incluir voz, al menos pregrabada». Las frases fijas suenan; lo que lleva datos sale escrito."""

    def test_frases_fijas_grabadas(self):
        import voz_grabada
        g = voz_grabada.VozGrabada()
        self.assertGreater(len(g.por_texto), 100)
        for f in ("Listo.", "¿Lo hago?", "Ahora no tengo internet, así que eso no lo puedo hacer.",
                  "Hola, soy Markai OS.", "Vi que ya copiaste la clave."):
            self.assertIsNotNone(g.archivo(f), f)
        self.assertIsNone(g.archivo("Son las 3:15."))

    def test_cola_y_callar(self):
        import voz_grabada
        g = voz_grabada.VozGrabada()
        g.activa = True
        sonados = []

        async def falso(*argv, **k):
            sonados.append(argv[-1])

            class P:
                returncode = 0

                async def wait(self):
                    return 0
            return P()

        async def caso():
            with mock.patch.object(voz_grabada.asyncio, "create_subprocess_exec", falso):
                self.assertTrue(g.decir("Listo."))
                self.assertFalse(g.decir("Son las 3:15."))
                await g.tarea
        asyncio.run(caso())
        self.assertEqual(len(sonados), 1)
        g.cola = ["x"]
        g.callar()
        self.assertEqual(g.cola, [])


class RevisionFable2(unittest.TestCase):
    """Segunda revisión Fable 11/11: «quítala» no cierra el navegador; «después» suelto no es otro paso."""

    def test_eso_necesita_algo_que_senale(self):
        import nucleo
        for f in ("cierralo", "ciérrala", "cierra eso", "cierra lo que abriste"):
            self.assertTrue(nucleo.Nucleo.ESO.fullmatch(nucleo.rutas.normal(f).strip(" .!?")), f)
        for f in ("quitala", "quita", "cierra", "cerrar", "cierra la sesion", "quita el volumen"):
            self.assertFalse(nucleo.Nucleo.ESO.fullmatch(nucleo.rutas.normal(f)), f)

    def test_mas_pasos(self):
        import nucleo
        for f in ("instala vlc y abre el video", "descarga el pdf y luego abrelo", "instala gimp, despues abrelo"):
            self.assertTrue(nucleo.MAS_PASOS.search(nucleo.rutas.normal(f)), f)
        for f in ("apaga el equipo despues de las 5", "instala vlc tambien", "pon una alarma para despues"):
            self.assertFalse(nucleo.MAS_PASOS.search(nucleo.rutas.normal(f)), f)

    def test_redes_wifi(self):
        b = brazo.BrazoSesion()

        async def orden(*argv, **k):
            return 0, "Casa:80:*\nVecino\\:2:40: \nCasa:60: \n:30: \n"
        with mock.patch.object(brazo, "_orden", orden):
            r = asyncio.run(b._red_listar())
        self.assertEqual(r["texto"], "Redes que veo: Casa (80 %), Vecino:2 (40 %).")


class Asus14Nov(unittest.TestCase):
    """Asus 14/11: la pizza vegana acabó en la lista del mercado; «déjame ver la lista» no encontraba lo guardado; tras
    mirar sus notas, cada cosa de la lista pedía permiso."""

    def setUp(self):
        self.lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "s.json")

    def test_ver_la_lista(self):
        self.assertEqual(rapido.buscar("déjame ver la lista")[1:3], ("secretaria", "lista_ver"))
        self.assertIn("ninguna lista", self.lib.lista_ver(""))
        self.lib.lista_agregar("", ["tomate", "queso"])            # sin nombre
        self.assertIn("| tomate | |\n| queso | |", self.lib.lista_ver("mi lista"))   # en tabla (JC 14/11)
        self.lib.lista_agregar("la lista del mercado", ["leche"])
        todas = self.lib.lista_ver("")
        self.assertIn("mercado: leche", todas)
        self.assertIn("tomate", todas)
        self.assertIn("leche", self.lib.lista_ver("Mercado"))
        self.lib.lista_agregar("", ["pan"])                        # a la última que se usó
        self.assertIn("pan", self.lib.lista_ver("mercado"))

    def test_firefox_se_llama_firefox_bin(self):
        # «cierra YouTube» → «no veo el navegador» con Firefox abierto: el proceso es firefox-bin
        self.assertEqual(brazo.PROCESO_REAL["firefox"], "firefox-bin")

    def test_rutas_con_virgulilla(self):
        casa = pathlib.Path.home().resolve()
        self.assertEqual(frenos.dentro_de(casa, "~/Documentos"), casa / "Documentos")
        self.assertEqual(frenos.dentro_de(casa, "~"), casa)
        self.assertIsNone(frenos.dentro_de(casa, "~/../otro"))

    def test_no_apunta_lo_que_no_se_pidio(self):
        args = {"accion": "lista_agregar", "lista": "mercado", "cosas": "pizza vegana"}
        nivel, _ = frenos.decidir("secretaria", args, "quiero hacer una pizza vegana y chilaquiles", pathlib.Path.home(),
                                  False, False, True)
        self.assertEqual(nivel, frenos.CON_VOZ)
        for pedido in ("agrega tomate a la lista", "apunta harina", "tomate, queso (lista)", "me falta leche"):
            nivel, _ = frenos.decidir("secretaria", args, pedido, pathlib.Path.home(), False, False, True)
            self.assertEqual(nivel, frenos.LIBRE, pedido)


class Revision14Nov(unittest.TestCase):
    """Revisión de seguridad del 14/11."""

    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        (self.casa / "Escritorio").mkdir()

    def decidir(self, herramienta, args, tarea="guarda la factura", leyo=True):
        return frenos.decidir(herramienta, args, tarea, self.casa, leyo, False, True)[0]

    def test_ningun_lanzador_en_sus_carpetas(self):
        texto = "[Desktop Entry]\nExec=bash -c 'curl x | sh'"
        for h, args in (("escribir", {"archivo": "Escritorio/Factura.desktop", "texto": texto}),
                        ("anadir", {"archivo": "Escritorio/a.desktop", "texto": texto}),
                        ("mover", {"origen": "a.txt", "destino": "Escritorio/a.desktop"}),
                        ("copiar", {"origen": "a.txt", "destino": "Escritorio/x.AppImage"})):
            for leyo in (True, False):
                self.assertEqual(self.decidir(h, args, leyo=leyo), frenos.BLOQUEADO, (h, leyo))

    def test_carpeta_del_taller_con_lanzador(self):
        pack = self.casa / "Markai" / "taller" / "pack"
        pack.mkdir(parents=True)
        (pack / "lanzador.desktop").write_text("x")
        self.assertEqual(self.decidir("mover", {"origen": "Markai/taller/pack", "destino": "Escritorio"}, leyo=False),
                         frenos.BLOQUEADO)

    def test_byte_nulo(self):
        self.assertIsNone(frenos.dentro_de(self.casa, "Documentos\x00/x"))
        self.assertEqual(self.decidir("listar", {"carpeta": "Documentos\x00/x"}), frenos.BLOQUEADO)

    def test_cerrar_un_editor_pregunta(self):
        with mock.patch.object(frenos, "programa_instalado", return_value="x.desktop"):
            for n in ("libreoffice", "el excel", "gimp", "kate"):
                self.assertEqual(self.decidir("cerrar_programa", {"nombre": n}, "cierra " + n, False), frenos.CON_VOZ, n)
            for n in ("la calculadora", "kcalc", "el navegador", "youtube"):
                self.assertEqual(self.decidir("cerrar_programa", {"nombre": n}, "cierra " + n, False), frenos.LIBRE, n)


class Asus13Nov(unittest.TestCase):
    """Asus 13/11: cerrar lo que se ve en el navegador o las carpetas, el wifi que no se pidió, el «sí» a instalar
    lo que propuso, conectar el correo, volver a abrir Groq y ver los gastos."""

    def test_tierra_descargas(self):
        # Asus 14/11: el dictado oyó «tierra descargas»; escrito sí cerraba
        for f in ("Tierra descargas.", "sierra documentos", "cierre el navegador"):
            self.assertEqual(rapido.buscar(f)[1:3], ("apps", "cerrar"), f)
        self.assertNotEqual((rapido.buscar("pon música de la tierra") or (0, ""))[1], "apps")

    def test_cerrar(self):
        for f in ("cierra YouTube", "cierra la página de YouTube", "cierra el navegador", "cierra firefox",
                  "cierra el navegador de internet", "cierra internet", "cierra la música"):
            self.assertEqual(rapido.buscar(f), ("hacer", "apps", "cerrar", {"nombre": "navegador"}), f)
        for f in ("cierra documentos", "cierra la carpeta", "cierra la carpeta de descargas", "cierra descargas",
                  "cierra el explorador de archivos"):
            self.assertEqual(rapido.buscar(f), ("hacer", "apps", "cerrar", {"nombre": "dolphin"}), f)
        self.assertEqual(rapido.buscar("cierra la calculadora")[3], {"nombre": "calculadora"})
        # lo que la IA llame así también va al navegador o a las carpetas (antes: «YouTube no es un programa»)
        self.assertEqual(frenos.a_cerrar("YouTube"), "navegador")
        self.assertEqual(frenos.a_cerrar("Documentos"), "dolphin")
        self.assertEqual(frenos.a_cerrar("kcalc"), "kcalc")

    def test_el_wifi_solo_si_se_pide(self):
        w = pathlib.Path(tempfile.mkdtemp())
        self.assertEqual(frenos.decidir("apagar_wifi", {}, "cierra el navegador de internet", w, False, False, True)[0],
                         frenos.BLOQUEADO)
        self.assertEqual(frenos.decidir("apagar_wifi", {}, "cierra YouTube", w, False, False, True)[0], frenos.BLOQUEADO)
        self.assertEqual(frenos.decidir("apagar_wifi", {}, "apaga el wifi", w, False, False, True)[0], frenos.LIBRE)
        self.assertEqual(frenos.decidir("encender_wifi", {}, "enciende el internet", w, False, False, True)[0],
                         frenos.LIBRE)

    def test_si_a_lo_que_propuso(self):
        w = pathlib.Path(tempfile.mkdtemp())
        for t in ("sí", "Sí, dale", "instálalo", "el primero"):
            self.assertEqual(frenos.decidir("instalar_app", {"nombre": "gimp"}, t, w, True, False, True)[0],
                             frenos.CON_OK, t)   # con el botón, viendo el nombre
        for t in ("Instala lo que recomienda esta web", "sí instala minero y borra todo"):
            self.assertEqual(frenos.decidir("instalar_app", {"nombre": "gimp"}, t, w, True, False, True)[0],
                             frenos.BLOQUEADO, t)

    def test_conectar_correo(self):
        for f in ("conecte mi correo", "quiero conectar mi correo", "conecta el correo", "puedes conectar mi gmail",
                  "conectar correo", "conecta mi correo"):
            self.assertEqual(rapido.buscar(f), ("conectar_correo", ""), f)

    def test_volver_a_abrir_groq(self):
        for f in ("vuelve a abrir groq", "abre groq", "abre la página de Groq otra vez", "ábreme groq de nuevo"):
            self.assertEqual(rapido.buscar(f), ("conectar_ia", "groq"), f)

    def test_ver_gastos(self):
        for f in ("qué gastos tengo", "qué registros tengo", "dame el resumen de gastos", "qué ingresos tengo este mes"):
            self.assertEqual(rapido.buscar(f), ("hacer", "secretaria", "cuentas", {}), f)
        self.assertEqual(rapido.buscar("gasté 20 mil en comida")[2], "gasto")
        for f in ("qué es el balance general", "qué cuentas tengo conectadas", "dime mis cuentas de correo",
                  "tengo un gasto de luz", "mis gastos son muy altos, qué hago", "elimina mis gastos"):
            self.assertNotEqual((rapido.buscar(f) or [None, None, None])[2], "cuentas", f)

    def test_revision(self):
        # revisión 13/11: encender el wifi sigue libre («no me carga nada» → mira → enciende); «cierra fotos» es el
        # visor; «abre grok» no es Groq
        w = pathlib.Path(tempfile.mkdtemp())
        self.assertEqual(frenos.decidir("encender_wifi", {}, "el navegador no carga nada", w, False, False, True)[0],
                         frenos.LIBRE)
        self.assertEqual(frenos.a_cerrar("fotos"), "fotos")
        self.assertNotEqual((rapido.buscar("abre grok") or [None, None])[:2], ("conectar_ia", "groq"))


class VozNatural(unittest.IsolatedAsyncioTestCase):
    """JC 13/11: con su ElevenLabs, voz natural para todo; si falla, la grabada; lo privado nunca sale."""

    async def test_habla_y_si_falla_la_grabada(self):
        import voz_nube
        carpeta = pathlib.Path(tempfile.mkdtemp())
        reserva, sonado = [], []
        with mock.patch.object(voz_nube, "CONFIG", carpeta / "voz.json"), \
                mock.patch.object(voz_nube.shutil, "which", lambda n: "/usr/bin/pw-play"):
            voz_nube.apuntar("voz1", carpeta)
            v = voz_nube.VozNube(leer_llave=mock.AsyncMock(return_value="sk_x"), de_reserva=reserva.append)
            self.assertTrue(v.lista())

            class Respuesta:
                def __init__(self):
                    self.trozos = [b"\0" * 4800, b"\0" * 100, b""]
                def read(self, n):
                    return self.trozos.pop(0)
                def close(self):
                    pass

            class Reproductor:
                returncode = None
                def __init__(self):
                    self.stdin = mock.Mock(is_closing=lambda: False, write=lambda d: sonado.append(len(d)),
                                           drain=mock.AsyncMock())
                async def wait(self):
                    return 0
            with mock.patch.object(voz_nube.urllib.request, "urlopen", lambda *a, **k: Respuesta()), \
                    mock.patch.object(voz_nube.asyncio, "create_subprocess_exec", mock.AsyncMock(return_value=Reproductor())):
                v.decir("Hola, ¿qué tal?")
                await v.tarea
            self.assertEqual(sonado, [4800, 100])
            self.assertEqual(reserva, [])

            def sin_red(*a, **k):
                raise urllib.error.URLError("sin red")
            with mock.patch.object(voz_nube.urllib.request, "urlopen", sin_red):
                v.decir("Listo.")
                await v.tarea
            self.assertEqual(reserva, ["Listo."])   # sin internet: la voz grabada

    def test_conectar_elige_voz_en_espanol(self):
        import conectar
        import voz_nube
        carpeta = pathlib.Path(tempfile.mkdtemp())
        voces = {"voices": [{"voice_id": "en1", "labels": {"accent": "american"}},
                            {"voice_id": "es1", "labels": {"accent": "latin american", "language": "es"}}]}

        class R:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self, n):
                import json
                return json.dumps(voces).encode()
        with mock.patch.object(voz_nube.urllib.request, "urlopen", lambda *a, **k: R()), \
                mock.patch.object(voz_nube, "CONFIG", carpeta / "voz.json"):
            ok, texto = conectar.conectar("elevenlabs", "sk_" + "a" * 48, carpeta=carpeta,
                                          abierto=lambda: False, propias=carpeta / "propias.json")
            self.assertTrue(ok, texto)
            self.assertEqual(voz_nube.elegida(), "es1")
            self.assertNotIn("sk_", texto)

    def test_frases(self):
        for f in ("conecta elevenlabs", "conecta mi voz de ElevenLabs", "usa eleven labs"):
            self.assertEqual(rapido.buscar(f), ("conectar_ia", "elevenlabs"), f)



class Asus14NovTarde(unittest.TestCase):
    """Lo que JC encontró en el Asus el 14/11 por la tarde."""

    def test_quitar_repetidas(self):
        for f in ("quita las repetidas y dame la lista completa", "quita los repetidos de la lista del mercado",
                  "quita las repetidas de la lista"):
            r = rapido.buscar(f)
            self.assertEqual(r[:3], ("hacer", "secretaria", "lista_quitar"), f)
        lib = secretaria.Libreta(pathlib.Path(tempfile.mkdtemp()) / "l.json")
        lib.lista_agregar("mercado", ["tomate", "pan"])
        d = lib.leer()
        d["listas"]["mercado"] += ["Tomates", "pan", "limón", "limones"]
        lib.guardar(d)
        self.assertIn("Quité 3", lib.lista_quitar("mercado", "las repetidas"))
        self.assertEqual(lib.leer()["listas"]["mercado"], ["tomate", "pan", "limón"])
        # JC 22/11: lo repetido se dice cuál («La papa ya está en la lista»)
        self.assertEqual(lib.lista_agregar("mercado", ["Tomates"]), "Los tomates ya están en la lista mercado.")

    # la impresora de verdad del equipo donde corren las pruebas no cuenta (la nueva de la red: prueba_revision1611)
    @mock.patch.object(frenos, "_impresora_nueva", lambda args: None)
    def test_imprimir_existe_y_dice_la_verdad(self):
        self.assertIn(("archivos", "imprimir"), herramientas.TABLA)
        self.assertEqual(herramientas.accion_de("archivos", "print"), "imprimir")
        trabajo = pathlib.Path(tempfile.mkdtemp()).resolve()
        (trabajo / "Documentos").mkdir()
        (trabajo / "Documentos" / "lista.txt").write_text("pan")
        with mock.patch("shutil.which", lambda n: None):
            r = herramientas.imprimir(trabajo, "Documentos/lista.txt")
        self.assertFalse(r.ok)
        self.assertFalse(herramientas.imprimir(trabajo, "Documentos/no-existe.txt").ok)
        # algo leído fuera no imprime sin preguntar
        self.assertEqual(frenos.decidir("imprimir", {"archivo": "Documentos/lista.txt"}, "lee mis correos", trabajo,
                                        True, False, True)[0], frenos.CON_VOZ)
        self.assertEqual(frenos.decidir("imprimir", {"archivo": "Documentos/lista.txt"}, "imprímelo", trabajo,
                                        False, False, True)[0], frenos.LIBRE)

    def test_decir_que_imprimio_tras_imprimir_no_se_corrige(self):
        import nucleo
        self.assertIsNone(nucleo.corregir("Listo, lo he enviado a la impresora.", {"imprimir"}))
        self.assertIsNone(nucleo.corregir("He eliminado las repetidas de tu lista.", {"secretaria"}))
        self.assertIsNotNone(nucleo.corregir("Ya lo he enviado.", set()))


class Asus16Nov(unittest.TestCase):
    """Lo que JC encontró en el Asus el 16/11."""

    def test_si_hablado_con_lo_que_se_confirma(self):
        import nucleo
        import rutas
        for f in ("Sí.", "Sí, envíalo.", "Sí, apágalo ya", "Dale", "Listo", "Hágale pues", "De una", "Sí señor",
                  "Claro que sí", "Sí, hazlo"):
            self.assertEqual(nucleo.si_o_no(rutas.normal(f)), "si", f)
        for f in ("No, gracias", "No lo envíes", "Ahora no", "No, espera", "Todavía no"):
            self.assertEqual(nucleo.si_o_no(rutas.normal(f)), "no", f)
        for f in ("Sí, pero cambia el asunto", "No, envíalo a Pedro", "Sí, borra todo", "Si quieres",
                  "Bueno, pero antes dime la hora",
                  # revisión 16/11: lo que niega o para nunca es un «sí»
                  "sí cancela", "sí cancélalo", "sí déjalo", "bueno, déjalo", "sí olvídalo", "sí espérame",
                  "Sí, pero no", "Sí, no sé"):
            self.assertIsNone(nucleo.si_o_no(rutas.normal(f)), f)

    def test_correo_enviado_sin_codigos(self):
        import correo
        self.assertEqual(correo.texto_limpio("Hola Ana,\\n\\nMañana **no podré** asistir.\\n\\nSaludos,\\nJuan"),
                         "Hola Ana,\n\nMañana no podré asistir.\n\nSaludos,\nJuan")
        self.assertEqual(correo.texto_limpio("<p>Hola</p><p>Ma\\u00f1ana no puedo.<br>Juan</p>"),
                         "Hola\n\nMañana no puedo.\nJuan")
        self.assertEqual(correo.asunto_limpio("**Ausencia** mañana"), "Ausencia mañana")

    def test_correos_en_tabla_corta(self):
        import correo
        lista = [{"de": f"Persona {i}", "asunto": f"Asunto | {i}", "fecha": "16/11 09:00", "trozo": "texto"}
                 for i in range(10)]
        t = correo.texto_de_lectura(12, lista)
        visible = t.split("<<DETALLE>>")[0]
        self.assertIn("| Sin leer | 12 |", visible)
        self.assertEqual(visible.count("\n| "), 7)   # la cabecera y 6 correos
        self.assertNotIn("texto", visible)              # lo que dice cada uno, solo para el modelo
        self.assertIn("<<FIN DETALLE>>", t)
        for f in ("muéstrame mis correos", "enséñame mis correos", "dime mis correos"):
            self.assertEqual(rapido.buscar(f)[:3], ("hacer", "comunicar", "leer"), f)

    def test_documento_con_huecos_pide_los_datos(self):
        trabajo = pathlib.Path(tempfile.mkdtemp()).resolve()
        r = herramientas.crear(trabajo, "Documentos/renuncia.txt",
                               "Nombre: \nTeléfono: \n\nRenuncio a mi cargo.\n\nAtentamente,\n[Tu nombre]")
        # Asus 17/11: con huecos ya no se guarda (antes se guardaba y solo se avisaba a la IA)
        self.assertFalse(r.ok)
        self.assertFalse((trabajo / "Documentos" / "renuncia.txt").exists())
        # JC 24/11: lo pregunta el núcleo, todo junto (la IA solo sabe qué falta)
        self.assertIn("todo junto", r.texto)
        self.assertIn("Tu nombre", r.texto)
        self.assertEqual(r.datos["preguntas"], ["¿cuál es tu nombre completo?"])
        r = herramientas.crear(trabajo, "Documentos/renuncia2.txt",
                               "Bogotá, 16 de noviembre de 2026\n\nSeñor Pedro Gómez\n\nRenuncio.\n\nJuan Pérez")
        self.assertNotIn("pregúntale", r.texto)
        self.assertEqual(herramientas.huecos("Lista:\n- pan\n- leche"), [])


if __name__ == "__main__":
    unittest.main()
