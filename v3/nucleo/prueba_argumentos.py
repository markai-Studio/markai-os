# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_argumentos · lo que mandan las IAs de verdad (Asus 14/11: «qué hay en documentos» no encontraba nada).

Cada IA manda los datos a su manera («~/Documentos», «/home/ana/Documentos», «Documents», «la carpeta de
descargas», «path» en vez de «carpeta», «LISTAR», 50.0…). herramientas.argumentos los pasa a la forma de siempre
ANTES de los frenos, sin abrir agujeros: lo de fuera, lo oculto y las claves siguen bloqueados.
Ejecutar: python3 -m unittest prueba_argumentos (desde v3/nucleo).
"""
import asyncio
import pathlib
import shutil
import tempfile
import unittest

import dobles  # noqa: F401  (carpeta de trabajo temporal antes de importar herramientas)
import frenos
import herramientas as h
import prueba_nucleo as pn


class ConCasa(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-args-")).resolve()
        self.antes = h.TRABAJO
        h.TRABAJO = self.casa
        for carpeta in ("Documentos", "Descargas", "Música", "papelera"):
            (self.casa / carpeta).mkdir()
        (self.casa / "Documentos" / "factura.pdf").write_bytes(b"%PDF-1.4\n\0\0binario")
        (self.casa / "Documentos" / "Notas.txt").write_text("comprar pan\n")
        (self.casa / "Descargas" / "foto.png").write_bytes(b"\x89PNG\0\0")
        (self.casa / ".ssh").mkdir()
        (self.casa / ".ssh" / "id_rsa").write_text("secreto")

    def tearDown(self):
        h.TRABAJO = self.antes
        shutil.rmtree(self.casa, ignore_errors=True)

    def args(self, herramienta, args):
        return h.argumentos(herramienta, args, self.casa)

    def frenos(self, accion, args):
        """argumentos → frenos.decidir, como en el núcleo."""
        a = self.args("archivos", {"accion": accion, **args})
        nombre, sale, cambia, _, _ = h.TABLA[("archivos", accion)]
        return a, frenos.decidir(nombre, a, "pedido", self.casa, False, sale, cambia)[0]

    def hacer(self, herramienta, accion, args):
        a = self.args(herramienta, {"accion": accion, **args})
        return asyncio.run(h.ejecutar(herramienta, accion, a, brazo=None, trabajo=self.casa))


class Rutas(ConCasa):
    def test_formas_de_decir_documentos(self):
        for dicho in ("~/Documentos", f"{self.casa}/Documentos", "Documentos/", "documentos", "DOCUMENTOS",
                      "mis documentos", "la carpeta de documentos", "Documents", "documents/", "«Documentos»",
                      '"~/Documentos/"', "./Documentos", "$HOME/Documentos", f"file://{self.casa}/Documentos",
                      "/home/user/Documentos", "/home/usuario/Documents", "/Users/user/Documentos"):
            with self.subTest(dicho=dicho):
                self.assertEqual(self.args("archivos", {"accion": "listar", "carpeta": dicho})["carpeta"],
                                 "Documentos")

    def test_descargas_y_musica(self):
        for dicho, real in (("Downloads", "Descargas"), ("la carpeta de descargas", "Descargas"),
                            ("mis descargas", "Descargas"), ("musica", "Música"), ("Music", "Música"),
                            ("~/Downloads/foto.png", "Descargas/foto.png")):
            with self.subTest(dicho=dicho):
                self.assertEqual(h.ruta_normal(dicho, self.casa), real)

    def test_carpeta_personal(self):
        for dicho in ("", ".", "~", "~/", "./", "home", "mi carpeta personal", str(self.casa), f"{self.casa}/"):
            with self.subTest(dicho=dicho):
                self.assertEqual(self.args("archivos", {"accion": "listar", "carpeta": dicho})["carpeta"], ".")
        self.assertEqual(self.args("archivos", {"accion": "listar"}), {})   # sin carpeta: listar usa «.»

    def test_carpetas_xdg_localizadas(self):
        # un sistema en inglés: las carpetas de user-dirs.dirs mandan, aunque la IA las diga en español
        (self.casa / "Documents").mkdir()
        (self.casa / ".config").mkdir()
        (self.casa / ".config" / "user-dirs.dirs").write_text('XDG_DOCUMENTS_DIR="$HOME/Documents"\n')
        shutil.rmtree(self.casa / "Documentos")
        self.assertEqual(h.ruta_normal("Documentos", self.casa), "Documents")
        self.assertEqual(h.ruta_normal("~/Documentos/x.txt", self.casa), "Documents/x.txt")

    def test_mayusculas_y_sin_extension(self):
        self.assertEqual(h.ruta_normal("documentos/notas.TXT", self.casa), "Documentos/Notas.txt")
        self.assertEqual(h.ruta_normal("Documentos/factura", self.casa), "Documentos/factura.pdf")
        # lo que no existe se deja como vino (crear un archivo nuevo)
        self.assertEqual(h.ruta_normal("Documentos/nuevo.txt", self.casa), "Documentos/nuevo.txt")

    def test_idempotente(self):
        for dicho in ("~/Documentos", "Downloads/foto.png", "mis documentos", "."):
            una = h.ruta_normal(dicho, self.casa)
            self.assertEqual(h.ruta_normal(una, self.casa), una)
        a = self.args("archivos", {"accion": "listar", "path": "~/Documents"})
        self.assertEqual(self.args("archivos", a), a)   # el núcleo la vuelve a pasar (ya_hecho)


class Seguridad(ConCasa):
    """Normalizar no afloja nada: los frenos ven la ruta arreglada y siguen parando lo mismo."""

    def test_fuera_de_casa_sigue_bloqueado(self):
        for dicho in ("/etc/passwd", "/home/otra/Documentos", "/root", "~/../otra", "../", "Documentos/../../x",
                      "/Users/otra/Documentos", "file:///etc/shadow"):
            with self.subTest(dicho=dicho):
                _, nivel = self.frenos("leer", {"archivo": dicho})
                self.assertEqual(nivel, frenos.BLOQUEADO)

    def test_oculto_y_claves_siguen_bloqueados(self):
        for dicho in ("~/.ssh/id_rsa", f"{self.casa}/.ssh/id_rsa", "/home/user/.ssh/id_rsa", ".SSH/id_rsa",
                      "~/.config/markai/proveedores.json", ".ssh", "la carpeta .ssh"):
            with self.subTest(dicho=dicho):
                _, nivel = self.frenos("leer", {"path": dicho})
                self.assertEqual(nivel, frenos.BLOQUEADO)

    def test_no_elige_algo_oculto_al_parecerse(self):
        (self.casa / ".notas").mkdir()
        self.assertEqual(h.ruta_normal("NOTAS", self.casa), "NOTAS")   # no salta a «.notas»

    def test_borrar_casa_entera_sigue_bloqueado(self):
        for dicho in ("~", ".", "mi carpeta personal", str(self.casa)):
            with self.subTest(dicho=dicho):
                _, nivel = self.frenos("a_papelera", {"file": dicho})
                self.assertEqual(nivel, frenos.BLOQUEADO)

    def test_ruta_dentro_de_casa_pasa(self):
        a, nivel = self.frenos("listar", {"folder": "/home/user/Documents"})
        self.assertEqual((a, nivel), ({"carpeta": "Documentos"}, frenos.LIBRE))

    def test_lista_agregar_lleva_su_accion_al_freno(self):
        # el freno de «nada apuntado sin pedirlo» miraba args["accion"], y argumentos se la quitaba
        a = h.argumentos("secretaria", {"accion": "lista_agregar", "lista": "mercado", "items": ["pizza"]})
        self.assertEqual(a, {"accion": "lista_agregar", "lista": "mercado", "cosas": "pizza"})
        nivel, _ = frenos.decidir("secretaria", a, "quiero hacer una pizza vegana", self.casa, False, False, True)
        self.assertEqual(nivel, frenos.CON_VOZ)

    def test_compartir_no_se_abre(self):
        for dicho, esperado in (("~", frenos.BLOQUEADO), ("/etc", frenos.BLOQUEADO), ("~/.ssh", frenos.BLOQUEADO),
                                ("Documentos/sub", frenos.BLOQUEADO), ("/home/user/Descargas", frenos.CON_VOZ)):
            with self.subTest(dicho=dicho):
                a = h.argumentos("equipo", {"accion": "compartir", "path": dicho}, self.casa)
                nivel, _ = frenos.decidir("compartir", a, "comparte la carpeta", self.casa, False, True, True)
                self.assertEqual(nivel, esperado)


class Campos(ConCasa):
    def test_acciones_con_otra_forma(self):
        for dicho, real in (("LISTAR", "listar"), ("Añadir", "anadir"), ("a papelera", "a_papelera"),
                            ("list", "listar"), ("delete", "a_papelera"), ("eliminar", "a_papelera"),
                            ("leer", "leer"), (" Leer ", "leer")):
            with self.subTest(dicho=dicho):
                self.assertEqual(h.accion_de("archivos", dicho), real)
        self.assertEqual(h.accion_de("secretaria", "Lista agregar"), "lista_agregar")
        self.assertEqual(h.accion_de("medios", "play"), "reproducir")
        self.assertEqual(h.accion_de("archivos", "formatear"), "formatear")   # lo desconocido no se inventa

    def test_nombres_de_campo(self):
        self.assertEqual(self.args("archivos", {"accion": "leer", "path": "Documentos/Notas.txt"}),
                         {"archivo": "Documentos/Notas.txt"})
        self.assertEqual(self.args("archivos", {"accion": "listar", "archivo": "Documentos"}),
                         {"carpeta": "Documentos"})
        self.assertEqual(self.args("archivos", {"accion": "buscar", "query": "pan", "folder": "Documents"}),
                         {"texto": "pan", "carpeta": "Documentos"})
        self.assertEqual(self.args("archivos", {"accion": "crear", "filename": "Documentos/a.txt",
                                                "content": "hola"}),
                         {"archivo": "Documentos/a.txt", "texto": "hola"})
        self.assertEqual(self.args("archivos", {"accion": "crear", "folder": "documentos", "archivo": "a.txt"}),
                         {"archivo": "Documentos/a.txt"})
        self.assertEqual(self.args("archivos", {"accion": "mover", "source": "~/Descargas/foto.png",
                                                "destination": "~/Documents"}),
                         {"origen": "Descargas/foto.png", "destino": "Documentos"})
        self.assertEqual(self.args("archivos", {"accion": "mover", "archivo": "Documentos/Notas.txt",
                                                "nuevo_nombre": "lista.txt"}),
                         {"origen": "Documentos/Notas.txt", "destino": "Documentos/lista.txt"})
        self.assertEqual(h.argumentos("web", {"accion": "buscar", "query": "clima"}), {"consulta": "clima"})
        self.assertEqual(h.argumentos("apps", {"accion": "abrir", "app": "Firefox", "extra": 1}),
                         {"nombre": "Firefox"})
        self.assertEqual(h.argumentos("taller", {"accion": "escribir", "file": "a.py", "code": "print(1)"}),
                         {"archivo": "a.py", "texto": "print(1)"})   # antes: {} (el taller recibía todo vacío)

    def test_lo_que_viene_con_su_nombre_manda(self):
        self.assertEqual(self.args("archivos", {"accion": "leer", "archivo": "Documentos/Notas.txt",
                                                "path": "otra.txt"}),
                         {"archivo": "Documentos/Notas.txt"})

    def test_numeros_y_modos(self):
        self.assertEqual(h.argumentos("sistema", {"accion": "volumen", "modo": "poner", "nivel": 50.0}),
                         {"modo": "poner", "nivel": "50"})
        self.assertEqual(h.argumentos("sistema", {"accion": "volumen", "level": "70 %"}),
                         {"nivel": "70", "modo": "poner"})
        self.assertEqual(h.argumentos("sistema", {"accion": "brillo", "mode": "Sube"}), {"modo": "subir"})
        for dicho, segundos in ((300, "300"), ("300.0", "300"), ("5 minutos", "300"), ("1 hora", "3600"),
                                ("media hora", "1800"), ("cinco minutos", "300"), ("90 s", "90")):
            with self.subTest(dicho=dicho):
                self.assertEqual(h.argumentos("sistema", {"accion": "temporizador", "segundos": dicho})["segundos"],
                                 segundos)
        self.assertEqual(h.argumentos("sistema", {"accion": "temporizador", "minutos": 2})["segundos"], "120")
        self.assertEqual(h.argumentos("sistema", {"accion": "estado", "que": "Batería"})["que"], "bateria")
        self.assertEqual(h.argumentos("sistema", {"accion": "estado", "que": "RAM"})["que"], "memoria")

    def test_fechas_iso_y_dichas(self):
        a = h.argumentos("sistema", {"accion": "recordatorio", "cuando": "2026-11-20T09:30:00Z", "texto": "médico"})
        self.assertEqual(a, {"cuando": "2026-11-20 09:30", "que": "médico"})
        a = h.argumentos("sistema", {"accion": "recordatorio", "cuando": "mañana a las 9", "que": "x"})
        self.assertRegex(a["cuando"], r"^\d{4}-\d{2}-\d{2} 09:00:00$")
        a = h.argumentos("secretaria", {"accion": "cita", "fecha": "mañana", "hora": "10:00", "concepto": "médico"})
        self.assertEqual(a["cuando"], "mañana a las 10:00")
        self.assertEqual(a["que"], "médico")

    def test_otros_valores(self):
        self.assertEqual(h.argumentos("web", {"accion": "abrir", "url": "youtube.com"})["url"], "https://youtube.com")
        self.assertEqual(h.argumentos("web", {"accion": "abrir", "url": "https://a.co/x"})["url"], "https://a.co/x")
        self.assertEqual(h.argumentos("comunicar", {"accion": "enviar", "to": "Ana <ana@correo.example>"})["para"],
                         "ana@correo.example")
        self.assertEqual(h.argumentos("secretaria", {"accion": "lista_agregar", "cosas": ["pan", "leche"]})["cosas"],
                         "pan, leche")
        self.assertEqual(h.argumentos("archivos", {"accion": "leer", "archivo": None}), {})
        self.assertEqual(h.argumentos("archivos", "basura"), {})


class Hacer(ConCasa):
    """De punta a punta: lo que manda la IA → argumentos → la herramienta."""

    def test_listar_documentos_de_mil_formas(self):
        for dicho in ("~/Documentos", "/home/user/Documents", "mis documentos", "Documents"):
            with self.subTest(dicho=dicho):
                r = self.hacer("archivos", "listar", {"path": dicho})
                self.assertTrue(r.ok, r.texto)
                self.assertIn("Documentos/Notas.txt", r.texto)

    def test_leer_sin_mayusculas(self):
        r = self.hacer("archivos", "leer", {"file": "documentos/notas.txt"})
        self.assertTrue(r.ok, r.texto)
        self.assertIn("comprar pan", r.texto)

    def test_buscar_en_una_carpeta(self):
        r = self.hacer("archivos", "buscar", {"query": "pan", "folder": "Documents"})
        self.assertIn("Documentos/Notas.txt", r.texto)


class Mensajes(ConCasa):
    """Cuando algo falla, el texto dice qué pasó y qué hacer (nada de «no (sin motivo)»)."""

    def test_no_encuentra_y_dice_que_hay(self):
        r = self.hacer("archivos", "listar", {"carpeta": "Facturas"})
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "no_encontrado")
        self.assertIn("Documentos/", r.texto)   # lo que sí hay
        r = self.hacer("archivos", "leer", {"archivo": "Documentos/nota.txt"})
        self.assertIn("Notas.txt", r.texto)       # lo más parecido
        self.assertTrue(r.motivo)

    def test_carpeta_o_archivo_equivocado(self):
        r = self.hacer("archivos", "leer", {"archivo": "Documentos"})
        self.assertEqual(r.motivo, "es_carpeta")
        self.assertIn("listar", r.texto)
        r = self.hacer("archivos", "listar", {"carpeta": "Documentos/Notas.txt"})
        self.assertEqual(r.motivo, "es_archivo")
        r = self.hacer("archivos", "crear", {"archivo": "Documentos", "texto": "x"})
        self.assertEqual(r.motivo, "es_carpeta")

    def test_binario_no_sale_como_basura(self):
        r = self.hacer("archivos", "leer", {"archivo": "Descargas/foto.png"})
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "no_es_texto")
        self.assertIn("abrir", r.texto)

    def test_falta_dato_dice_cual(self):
        r = self.hacer("archivos", "mover", {"origen": "Documentos/Notas.txt"})
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "falta_dato")
        self.assertIn("a dónde", r.texto)
        r = self.hacer("archivos", "leer", {"archivo": "  "})
        self.assertIn("qué archivo", r.texto)
        r = self.hacer("archivos", "buscar", {})
        self.assertIn("qué busco", r.texto)

    def test_todo_fallo_tiene_motivo(self):
        fallos = [self.hacer("archivos", "listar", {"carpeta": "nada"}),
                  self.hacer("archivos", "leer", {"archivo": "nada.txt"}),
                  self.hacer("archivos", "mover", {"origen": "nada.txt", "destino": "Documentos"}),
                  self.hacer("archivos", "copiar", {"origen": "Documentos", "destino": "Descargas"}),
                  self.hacer("archivos", "a_papelera", {"archivo": "nada.txt"}),
                  h.leer_web(""), h.leer_web("no-es-una-url"), h.buscar_web(" ")]
        for r in fallos:
            with self.subTest(texto=r.texto):
                self.assertFalse(r.ok)
                self.assertTrue(r.motivo)
                self.assertGreater(len(r.texto), 20)

    def test_sin_red_no_revienta(self):
        r = h.leer_web("http://127.0.0.1:9/")
        self.assertFalse(r.ok)
        self.assertIn("No pude leer", r.texto)


class AccionDesconocida(unittest.TestCase):
    def test_dice_cuales_hay(self):
        texto = h.sin_accion("archivos", "formatear")
        self.assertIn("listar", texto)
        self.assertIn("a_papelera", texto)


class EnElNucleo(pn.Base):
    """Por el camino de verdad: núcleo → argumentos → frenos → herramienta."""

    async def test_que_hay_en_documentos(self):
        (self.trabajo / "Documentos").mkdir()
        (self.trabajo / "Documentos" / "carta.txt").write_text("hola")
        for dicho in ("~/Documentos", "/home/user/Documents", "mis documentos", "Documentos/"):
            with self.subTest(dicho=dicho):
                clase, texto = await self.nucleo._accion("archivos", "listar", {"accion": "listar", "path": dicho},
                                                         "qué hay en documentos", "t1")
                self.assertEqual(clase, "hecho", texto)
                self.assertIn("carta.txt", texto)

    async def test_fuera_sigue_sin_hacerse(self):
        for dicho in ("/etc", "~/.ssh", "/home/otra/Documentos"):
            with self.subTest(dicho=dicho):
                clase, _ = await self.nucleo._accion("archivos", "listar", {"accion": "listar", "carpeta": dicho},
                                                     "qué hay ahí", "t1")
                self.assertEqual(clase, "bloqueado")

    async def test_lista_no_pedida_pregunta(self):
        # antes, argumentos le quitaba «accion» a la libreta y este freno (Asus 14/11) no saltaba nunca
        self.nucleo.leyo_de_fuera = False
        clase, _ = await self.nucleo._accion("secretaria", "lista_agregar",
                                             {"accion": "lista_agregar", "lista": "mercado", "cosas": "pizza"},
                                             "quiero hacer una pizza vegana", "t1")
        self.assertEqual(clase, "pregunta")


if __name__ == "__main__":
    unittest.main()
