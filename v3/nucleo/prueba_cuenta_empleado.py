# SPDX-License-Identifier: GPL-3.0-or-later
"""Las cuentas estándar (JC 29/11): quien instala el equipo es administrador; las demás cuentas, de fábrica, «solo
trabajo» (sin terminal, sin instalar ni quitar nada, sin repositorios); el administrador puede subir una a «programas
verificados» (Flathub verificado, solo para ella, flatpak --user). El nivel sale de los grupos del sistema y de un
archivo de root; nunca de nada de la persona.

Uso: python3 -m unittest prueba_cuenta_empleado   (desde v3/nucleo)
"""
import asyncio
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ClientePrueba, ServidorIA
import catalogo
import cuenta
import frases
import herramientas
import rapido
from prueba_nucleo import Base, herramienta, nube

YO = os.getuid()


def _login():
    import pwd
    return pwd.getpwuid(YO).pw_name


class _Nivel:
    """Pone el nivel de esta cuenta para la prueba (en la vida real sale de los grupos y del archivo de root)."""

    def poner(self, n):
        p = mock.patch.object(cuenta, "nivel", return_value=n)
        p.start()
        self.addCleanup(p.stop)


# ───────────────────────── de dónde sale el nivel ─────────────────────────
class DeDondeSale(unittest.TestCase):
    def setUp(self):
        cuenta.limpiar()
        self.addCleanup(cuenta.limpiar)
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="markai-cuentas-"))
        self.dir.chmod(0o755)
        self.archivo = self.dir / "niveles.json"
        for nombre, valor in (("ARCHIVO", self.archivo), ("DUENOS", frozenset({YO}))):
            p = mock.patch.object(cuenta, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def grupos(self, grupos):
        p = mock.patch.object(cuenta, "grupos_de", return_value=grupos)
        p.start()
        self.addCleanup(p.stop)

    def escribir(self, datos, modo=0o644):
        self.archivo.write_text(datos if isinstance(datos, str) else json.dumps(datos))
        self.archivo.chmod(modo)

    def test_por_los_grupos_del_sistema(self):
        for grupos, esperado in (({"ana"}, cuenta.TRABAJO), ({"ana", "sudo"}, cuenta.ADMIN),
                                 ({"markai-brazo"}, cuenta.ADMIN), ({"admin"}, cuenta.ADMIN),
                                 ({"wheel"}, cuenta.ADMIN), (set(), cuenta.TRABAJO), (None, cuenta.TRABAJO)):
            with mock.patch.object(cuenta, "grupos_de", return_value=grupos):
                cuenta.limpiar()
                self.assertEqual(cuenta.nivel(), esperado, grupos)
        cuenta.limpiar()
        self.assertEqual(cuenta.nivel(0), cuenta.ADMIN, "root es administrador")

    def test_sudo_sin_markai_brazo_es_administrador(self):
        self.grupos({"sudo", "lpadmin"})
        self.escribir({_login(): "trabajo"})
        self.assertEqual(cuenta.nivel(), cuenta.ADMIN, "el archivo nunca baja a un administrador")

    def test_verificados_del_archivo_de_root(self):
        self.grupos({"ana"})
        self.escribir({_login(): "verificados"})
        self.assertEqual(cuenta.nivel(), cuenta.VERIFICADOS)

    def test_lo_que_no_esta_es_solo_trabajo(self):
        self.grupos({"ana"})
        self.escribir({"otra": "verificados"})
        self.assertEqual(cuenta.nivel(), cuenta.TRABAJO)

    def test_no_se_salta_con_un_archivo_de_la_persona(self):
        self.grupos({"ana"})
        # 1) el archivo de niveles, pero suyo (no de root): no vale
        with mock.patch.object(cuenta, "DUENOS", frozenset({0})):
            self.escribir({_login(): "verificados"})
            cuenta.limpiar()
            self.assertEqual(cuenta.nivel(), cuenta.TRABAJO)
        # 2) que otros puedan escribirlo (o su carpeta): no vale
        for modo_a, modo_c in ((0o666, 0o755), (0o664, 0o755), (0o644, 0o777)):
            self.escribir({_login(): "verificados"}, modo_a)
            self.dir.chmod(modo_c)
            cuenta.limpiar()
            self.assertEqual(cuenta.nivel(), cuenta.TRABAJO, (oct(modo_a), oct(modo_c)))
        self.dir.chmod(0o755)
        # 3) un enlace a otro archivo: no vale
        otro = self.dir / "otro.json"
        otro.write_text(json.dumps({_login(): "verificados"}))
        self.archivo.unlink()
        self.archivo.symlink_to(otro)
        cuenta.limpiar()
        self.assertEqual(cuenta.nivel(), cuenta.TRABAJO)
        # 4) su ~/.config/markai y su entorno no cuentan para nada
        casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-casa-"))
        (casa / ".config" / "markai").mkdir(parents=True)
        for nombre in ("cuentas.json", "niveles.json", "config.json"):
            (casa / ".config" / "markai" / nombre).write_text(json.dumps({_login(): "admin", "nivel": "admin"}))
        with mock.patch.dict(os.environ, {"HOME": str(casa), "XDG_CONFIG_HOME": str(casa / ".config"),
                                          "MARKAI_NIVEL": "admin", "MARKAI_ADMIN": "1"}):
            cuenta.limpiar()
            self.assertEqual(cuenta.nivel(), cuenta.TRABAJO)

    def test_json_raro_o_niveles_que_no_existen(self):
        self.grupos({"ana"})
        for malo in ("{no es json", "[1, 2]", json.dumps({_login(): "admin"}), json.dumps({_login(): 1}),
                     json.dumps({"../x": "verificados"})):
            self.escribir(malo)
            cuenta.limpiar()
            self.assertEqual(cuenta.nivel(), cuenta.TRABAJO, malo)

    def test_que_puede_cada_nivel(self):
        with mock.patch.object(cuenta, "nivel", return_value=cuenta.TRABAJO):
            for par in cuenta.SOLO_ADMIN:
                self.assertEqual(cuenta.puede(*par), cuenta.MENSAJE, par)
            for par in (("archivos", "abrir"), ("apps", "abrir"), ("comunicar", "leer"), ("archivos", "crear"),
                        ("paquetes", "buscar"), ("web", "bajar")):
                self.assertIsNone(cuenta.puede(*par), par)
            self.assertFalse(cuenta.mio("paquetes", "instalar"))
        with mock.patch.object(cuenta, "nivel", return_value=cuenta.VERIFICADOS):
            self.assertIsNone(cuenta.puede("paquetes", "instalar"))
            self.assertIsNone(cuenta.puede("paquetes", "quitar"))
            self.assertTrue(cuenta.mio("paquetes", "instalar"))
            for par in cuenta.SOLO_ADMIN - cuenta.VERIFICADOS_PUEDE:
                self.assertEqual(cuenta.puede(*par), cuenta.MENSAJE, par)
        with mock.patch.object(cuenta, "nivel", return_value=cuenta.ADMIN):
            for par in cuenta.SOLO_ADMIN:
                self.assertIsNone(cuenta.puede(*par), par)
            self.assertFalse(cuenta.mio("paquetes", "instalar"), "el administrador instala en el sistema, como hoy")

    def test_la_ia_de_una_cuenta_estandar_no_ve_la_terminal(self):
        nombres = lambda defs: {d["function"]["name"] for d in defs}   # noqa: E731
        for n in (cuenta.TRABAJO, cuenta.VERIFICADOS):
            with mock.patch.object(cuenta, "nivel", return_value=n):
                self.assertNotIn("terminal", nombres(herramientas.para("nube")))
                self.assertNotIn("terminal", nombres(herramientas.para("propia", ["terminal", "archivos"])))
                self.assertNotIn("terminal", nombres(herramientas.para_equipo(["archivos"], con_terminal=True)))
        with mock.patch.object(cuenta, "nivel", return_value=cuenta.ADMIN):
            self.assertIn("terminal", nombres(herramientas.para("nube", ["terminal", "archivos"])))

    def test_buscar_cuentas_por_su_nombre(self):
        lista = [{"login": "jose", "nombre": "José Pérez", "uid": 1001, "admin": False, "nivel": "trabajo"},
                 {"login": "ana", "nombre": "Ana Ruiz", "uid": 1000, "admin": True, "nivel": "admin"},
                 {"login": "joseluis", "nombre": "José Luis", "uid": 1002, "admin": False, "nivel": "trabajo"}]
        # revisión 29/11: «José» encaja con jose (nombre de usuario) y con «José Luis» (primera palabra): se pregunta
        self.assertEqual(cuenta.buscar("jose", lista), "varias")
        self.assertEqual([c["login"] for c in cuenta.candidatas("jose", lista)], ["jose", "joseluis"])
        self.assertEqual(cuenta.buscar("usuario jose", lista)["login"], "jose", "por su nombre de usuario, tal cual")
        self.assertEqual(cuenta.buscar("el usuario joseluis", lista)["login"], "joseluis")
        self.assertEqual(cuenta.buscar("José Pérez", lista)["login"], "jose")
        self.assertEqual(cuenta.buscar("ana", lista)["login"], "ana")
        self.assertIsNone(cuenta.buscar("pedro", lista))
        self.assertIsNone(cuenta.buscar("usuario jos", lista))
        self.assertEqual(cuenta.buscar("josé luis", lista)["login"], "joseluis")

    def test_jc3011_la_cuenta_creada_en_preferencias(self):
        """JC 30/11: «¿qué permisos tiene José Pérez?» → «no encuentro». La cuenta la creó Preferencias del sistema
        (nombre completo «José Pérez»; el nombre de usuario puede llevar tildes o puntos). Solo cuentas de persona."""
        import pwd
        P = lambda n, uid, gecos, shell="/bin/bash": pwd.struct_passwd((n, "x", uid, uid, gecos, f"/home/{n}", shell))
        todas = [P("juan", 1000, "Juan,,,"), P("josé.pérez", 1001, "José Pérez,,,"), P("nadie", 65534, "nobody"),
                 P("servicio", 1002, "José Pérez", "/usr/sbin/nologin"), P("daemon", 1, "José Pérez")]
        with mock.patch.object(pwd, "getpwall", return_value=todas), \
                mock.patch.object(cuenta, "es_admin_uid", side_effect=lambda uid: uid == 1000), \
                mock.patch.object(cuenta, "niveles", return_value={}):
            lista = cuenta.cuentas()
            self.assertEqual([c["login"] for c in lista], ["juan", "josé.pérez"], "solo personas, con login de verdad")
            jose = lista[1]
            self.assertFalse(jose["cambiable"])
            for dicho in ("¿qué permisos tiene José Pérez?", "¿Qué permisos tiene el usuario José Pérez?",
                          "Usuario José Pérez.", "que permisos tiene jose perez", "permisos de José Pérez"):
                r = cuenta.entender(rapido.rutas.normal(dicho), dicho)
                self.assertEqual(r[:2], ("cuentas", "ver"), dicho)
                self.assertEqual(cuenta.buscar(r[2])["login"], "josé.pérez", dicho)
            self.assertIsNone(cuenta.entender("usuario pedro"), "sin cuenta así, no es de cuentas")

    def test_suplantar_por_el_nombre_visible_no_vale(self):
        """Revisión 29/11: el nombre visible lo pone cada uno; «pedro» se llama «José Pérez» en la suya."""
        lista = [{"login": "jose", "nombre": "José Pérez", "uid": 1001, "admin": False, "nivel": "trabajo"},
                 {"login": "pedro", "nombre": "José Pérez", "uid": 1003, "admin": False, "nivel": "trabajo"}]
        for dicho in ("José", "José Pérez", "jose"):
            self.assertEqual(cuenta.buscar(dicho, lista), "varias", dicho)
        self.assertEqual(cuenta.buscar("usuario pedro", lista)["login"], "pedro")
        texto = cuenta.texto_nivel(lista[1])
        self.assertTrue(texto.startswith("pedro "), "siempre con el nombre de usuario")
        self.assertNotIn("José", texto)


# ───────────────────────── programas solo para ella (verificados) ─────────────────────────
class ProgramasVerificados(unittest.TestCase):
    def test_flathub_dice_si_esta_verificado(self):
        catalogo._VERIFICADOS.clear()

        class R:
            def __init__(self, datos):
                self.datos = datos

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return json.dumps(self.datos).encode()
        urls = []

        def abrir(pedido, timeout):
            urls.append(pedido.full_url)
            return R({"verified": pedido.full_url.endswith("org.videolan.VLC/status")})
        self.assertTrue(catalogo.verificado_flathub("org.videolan.VLC", abrir=abrir))
        self.assertFalse(catalogo.verificado_flathub("com.raro.App", abrir=abrir))
        self.assertIn("https://flathub.org/api/v2/verification/org.videolan.VLC/status", urls)
        self.assertFalse(catalogo.verificado_flathub("vlc; rm -rf /"), "solo ids de Flathub")
        self.assertIsNone(catalogo.verificado_flathub("org.sin.Red", abrir=lambda *a, **k: (_ for _ in ()).throw(OSError())))

    def test_de_un_nombre_a_su_id_de_flathub(self):
        hits = [{"app_id": "org.gimp.GIMP", "name": "GIMP", "verificado": True, "instalaciones": 9}]
        self.assertEqual(catalogo.flathub_de("GIMP", flathub=lambda t: hits), "org.gimp.GIMP",
                         "los de la lista que son de apt se buscan en Flathub")
        self.assertEqual(catalogo.flathub_de("org.videolan.VLC", flathub=lambda t: []), "org.videolan.VLC")
        self.assertIsNone(catalogo.flathub_de("algo que no hay", flathub=lambda t: []))

    def test_solo_flatpak_de_la_persona(self):
        ordenes = []

        class Hecho:
            def __init__(self, rc=0, out=""):
                self.returncode, self.stdout, self.stderr = rc, out, ""

        def correr(argv, **k):
            ordenes.append(argv)
            if argv[1] == "list":
                return Hecho(0, "org.videolan.VLC\n")
            return Hecho()
        self.assertTrue(cuenta.instalar_mio("org.videolan.VLC", correr))
        self.assertIn(["flatpak", "install", "--user", "--noninteractive", "-y", "flathub", "org.videolan.VLC"], ordenes)
        for o in ordenes:
            self.assertEqual(o[0], "flatpak")
            self.assertIn("--user", o)
            self.assertNotIn("--system", o)
        ordenes.clear()
        self.assertFalse(cuenta.instalar_mio("vlc", correr), "un paquete de apt, nunca")
        self.assertFalse(cuenta.instalar_mio("--system", correr))
        self.assertEqual(ordenes, [])
        self.assertEqual(cuenta.quitar_mio("org.otro.App", correr), "no_mio", "solo lo que puso ella")


# ───────────────────────── «¿cómo creo una cuenta para un empleado?» ─────────────────────────
class ComoCrearCuentas(unittest.TestCase):
    def test_los_pasos_de_preferencias_del_sistema(self):
        for f in ("¿Cómo creo una cuenta para un empleado?", "cómo agrego un usuario para mi hija",
                  "como hago una cuenta para una trabajadora", "¿cómo creo un usuario nuevo?",
                  "crea una cuenta para un empleado"):
            r = rapido.mirar(f)
            self.assertEqual(r[0], "decir", f)
            texto = r[1]
            for trozo in ("Preferencias del sistema", "Usuarios", "«Añadir nuevo…»", "«Estándar»", "«Crear»",
                          "solo trabajo", "programas verificados"):
                self.assertIn(trozo, texto, f)
        self.assertEqual(rapido.mirar("crea una cuenta en netflix")[1], frases.respuesta("nunca_cuentas"))
        self.assertNotEqual((rapido.mirar("hazme una cuenta de cobro para el empleado") or ("",))[0], "decir")

    def test_lo_que_dice_el_administrador(self):
        self.assertEqual(rapido.mirar("a José déjale instalar programas verificados"),
                         ("cuentas", "nivel", "jose", "verificados"))
        self.assertEqual(rapido.mirar("deja a José Pérez solo para trabajar"),
                         ("cuentas", "nivel", "jose perez", "trabajo"))
        self.assertEqual(rapido.mirar("¿qué permisos tiene José?"), ("cuentas", "ver", "jose"))

    def test_la_voz_corta_y_los_pasos_en_pantalla(self):
        r = rapido.mirar("¿Cómo creo una cuenta para un empleado?")
        self.assertEqual(r[3:], ("voz", frases.respuesta("cuenta_empleado_voz")))
        self.assertLess(len(r[4]), 120)
        self.assertIn("Te dejo los pasos en pantalla", r[4])
        self.assertTrue(r[1].endswith("dime «que José pueda instalar programas»."))
        self.assertNotIn("Flathub", r[1])

    def test_mas_formas_de_decirlo(self):
        """Revisión 29/11: frases que antes caían a la IA."""
        with mock.patch.object(cuenta, "cuentas", return_value=[JOSE, ANA]):
            for f in ("que José pueda instalar cosas", "que José pueda instalar programas",
                      "dale permiso a José para instalar", "déjale instalar programas a José",
                      "José puede instalar programas", "quiero que José pueda instalar aplicaciones"):
                self.assertEqual(rapido.mirar(f), ("cuentas", "nivel", "jose", "verificados"), f)
            for f in ("quítale los permisos a José", "quítale permisos a José", "que José no pueda instalar",
                      "José ya no puede instalar", "José solo trabajo", "que José ya no pueda instalar programas"):
                self.assertEqual(rapido.mirar(f), ("cuentas", "nivel", "jose", "trabajo"), f)
            for f in ("¿qué puede hacer José?", "¿José puede instalar programas?", "que puede hacer jose aqui"):
                self.assertEqual(rapido.mirar(f), ("cuentas", "ver", "jose"), f)
            for f in ("pon a José como administrador", "dale permisos de administrador a José",
                      "que José sea administrador", "hazlo a José administrador", "pon al usuario jose de administrador"):
                self.assertEqual(rapido.mirar(f), ("decir", frases.respuesta("cuenta_admin"), None), f)
            self.assertIn("Preferencias del sistema", frases.respuesta("cuenta_admin"))
            self.assertIn("Usuarios", frases.respuesta("cuenta_admin"))
            for f in ("crea una cuenta para mi esposa", "crea una cuenta para mi esposo", "crea una cuenta para mi mamá",
                      "crea una cuenta para mi papá", "crea un usuario para mi hermano",
                      "crea una cuenta para una persona", "¿cómo creo una cuenta de usuario para mi hija?"):
                r = rapido.mirar(f)
                self.assertEqual(r[:2], ("decir", frases.respuesta("cuenta_empleado")), f)

    def test_no_se_secuestran_frases_parecidas(self):
        with mock.patch.object(cuenta, "cuentas", return_value=[JOSE, ANA]):
            for f in ("¿qué puede hacer Markai?", "qué puede hacer la IA", "¿qué puede hacer esto?",
                      "hoy solo trabajo", "Pedro ya no puede instalar", "quién puede instalar programas",
                      "pon la contraseña de administrador", "dale permiso a la cámara para grabar",
                      "José puede venir mañana", "que José pueda instalar la impresora",
                      "crea una cuenta de Netflix para mi esposa", "crea una cuenta en el banco para mi mamá",
                      "abre una cuenta de ahorros para mi hijo", "yo solo trabajo", "nadie puede instalar programas",
                      "¿por qué no puedo instalar vlc?", "qué puede hacer el programa"):
                r = rapido.mirar(f)
                self.assertFalse(r and r[0] in ("cuentas", "decir") and (r[0] == "cuentas" or r[1] in (
                    frases.respuesta("cuenta_admin"), frases.respuesta("cuenta_empleado"))), (f, r))

    def test_por_que_no_puedo_desde_una_cuenta_estandar(self):
        for n, f, trozo in ((cuenta.TRABAJO, "¿por qué no puedo instalar VLC?", "solo trabajo"),
                            (cuenta.TRABAJO, "por qué no puedo usar la terminal", "consola de comandos"),
                            (cuenta.TRABAJO, "¿por qué no me dejas quitar el Spotify?", "solo trabajo"),
                            (cuenta.VERIFICADOS, "¿por qué no puedo instalar Steam?", "programas verificados"),
                            (cuenta.VERIFICADOS, "¿por qué no puedo abrir la consola?", "consola de comandos")):
            with mock.patch.object(cuenta, "nivel", return_value=n):
                r = rapido.mirar(f)
                self.assertEqual(r[0], "decir", f)
                self.assertIn(trozo, r[1], f)
                self.assertIn("administrador", r[1], f)
                self.assertNotIn("Flathub", r[1])
        with mock.patch.object(cuenta, "nivel", return_value=cuenta.TRABAJO):
            r = rapido.mirar("¿por qué no puedo abrir el correo?")
            self.assertFalse(r and r[0] == "decir" and "solo trabajo" in r[1], "eso no es del nivel")
        with mock.patch.object(cuenta, "nivel", return_value=cuenta.ADMIN):
            r = rapido.mirar("¿por qué no puedo instalar VLC?")
            self.assertFalse(r and r[0] == "decir" and "solo trabajo" in r[1], "al administrador lo piensa la IA")

    def test_textos_sin_tecnicismos(self):
        for texto in (cuenta.MENSAJE, cuenta.NO_VERIFICADO, cuenta.SIN_COMPROBAR, cuenta.NO_MIO,
                      *(cuenta.texto_nivel({**JOSE, "nivel": n, "admin": n == cuenta.ADMIN})
                        for n in (cuenta.TRABAJO, cuenta.VERIFICADOS, cuenta.ADMIN))):
            for palabra in ("Flathub", "terminal", "tocar el sistema", "a él"):
                self.assertNotIn(palabra, texto)
        self.assertEqual(cuenta.MENSAJE, "Eso lo hace el administrador del equipo. Pídeselo a quien lo administra.")
        nivel = cuenta.texto_nivel(JOSE)
        self.assertNotIn("no instala nada", nivel, "honesto: lo que se cierra es Markai y la consola, no todo")
        self.assertIn("Markai no le instala programas", nivel)


# ───────────────────────── en el núcleo, de punta a punta ─────────────────────────
JOSE = {"login": "jose", "nombre": "José Pérez", "uid": 1001, "admin": False, "nivel": "trabajo"}
ANA = {"login": "ana", "nombre": "Ana Ruiz", "uid": 1000, "admin": True, "nivel": "admin"}


class _Nucleo(_Nivel, Base):
    async def final(self, cliente=None, espera=5.0):
        return await super().final(cliente, espera)

    def instalaciones(self):
        return [l for l in self.brazo.llamadas if l[0] in ("paquetes.instalar", "paquetes.quitar",
                                                             "paquetes.actualizar", "equipo.controladores")
                or (l[0] == "RECHAZADO" and str(l[1]).startswith("paquetes"))]


class Empleado(_Nucleo):
    async def test_instalar_quitar_actualizar_no(self):
        self.poner(cuenta.TRABAJO)
        for f in ("instala vlc", "desinstala vlc", "instala los controladores"):
            await self.cara.pedir(f)
            m = await self.final()
            self.assertEqual(m["texto"], cuenta.MENSAJE, f)
            self.assertIsNone(self.nucleo.pendiente, f"ni se pregunta: {f}")
        self.assertEqual(self.instalaciones(), [])
        self.assertEqual(self.ia.pedidos, [], "ni pasa por la IA")

    async def test_ni_terminal_ni_instalar_por_ninguna_via(self):
        self.poner(cuenta.TRABAJO)
        for h, a, args in (("terminal", "ejecutar", {"orden": "flatpak install --user flathub org.x.Y"}),
                           ("terminal", "ejecutar", {"orden": "pip install --user x"}),
                           ("terminal", "ejecutar", {"orden": "add-apt-repository ppa:x/y", "como_root": True}),
                           ("paquetes", "instalar", {"nombre": "org.videolan.VLC"}),
                           ("paquetes", "quitar", {"nombre": "vlc"}), ("equipo", "complemento_hp", {}),
                           ("equipo", "mejorar_ia", {"nivel": "media"})):
            for sin_ia in (True, False):
                clase, texto = await self.nucleo._accion(h, a, args, "hazlo", "t1", sin_ia=sin_ia)
                self.assertEqual((clase, texto), ("bloqueado", cuenta.MENSAJE), (h, a, sin_ia))
        self.assertIsNone(self.nucleo.pendiente)
        self.assertEqual([l for l in self.brazo.llamadas if l[0] != "RECHAZADO"], [])

    async def test_lo_que_ofrece_el_codigo_tampoco(self):
        # una pregunta ya hecha (por ejemplo, de antes de cambiar de nivel o la que ofrece el código) no se hace
        from nucleo import Pendiente
        import frenos
        self.poner(cuenta.TRABAJO)
        p = Pendiente("t9", "paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "instala vlc")
        await self.nucleo._hacer_pendiente(p)
        p = Pendiente("t10", "equipo", "controladores", {"paquetes": ["nvidia-driver"]}, frenos.CON_VOZ, "x")
        await self.nucleo._hacer_pendiente(p)
        self.assertEqual(self.instalaciones(), [])
        self.assertEqual(await self.nucleo._hacer("paquetes", "instalar", {"nombre": "vlc"}),
                         ("bloqueado", cuenta.MENSAJE))
        self.assertIsNone(self.nucleo._ofrecer_markai("Hay una actualización.", "1.2.3"), "la pone el administrador")

    async def test_lo_demas_sigue_igual(self):
        self.poner(cuenta.TRABAJO)
        (self.trabajo / "Documentos").mkdir(exist_ok=True)
        (self.trabajo / "Documentos" / "notas.txt").write_text("hola")
        clase, _ = await self.nucleo._accion("archivos", "listar", {"carpeta": "Documentos"}, "qué hay en documentos",
                                             "t1", sin_ia=True)
        self.assertEqual(clase, "hecho")
        await self.cara.pedir("¿Qué hora es?")
        m = await self.final()
        self.assertTrue(m["texto"].startswith("Son las"))

    async def test_no_cambia_niveles_ni_el_suyo(self):
        self.poner(cuenta.TRABAJO)
        with mock.patch.object(cuenta, "cuentas", return_value=[JOSE, ANA]):
            for f in ("a José déjale instalar programas verificados", "deja a José solo para trabajar"):
                await self.cara.pedir(f)
                m = await self.final()
                self.assertEqual(m["texto"], cuenta.MENSAJE, f)
        self.assertEqual(self.brazo.llamadas, [])
        self.assertIsNone(self.nucleo.pendiente)


class EmpleadoConLaIA(_Nivel, Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Listo.").arrancar()
        return [nube("groq", self.ia)]

    async def test_la_ia_no_tiene_terminal_y_si_la_pide_no_vale(self):
        self.poner(cuenta.TRABAJO)
        self.ia.guion = [herramienta("terminal", {"accion": "ejecutar", "orden": "pipx install black",
                                                  "explicacion": "Instala black"}), "ok"]
        await self.cara.pedir("instálame black con pipx desde la terminal")
        await self.final(espera=10)
        enviadas = {t["function"]["name"] for p in self.ia.pedidos for t in (p["cuerpo"].get("tools") or [])}
        self.assertNotIn("terminal", enviadas)
        resultados = json.dumps([p["cuerpo"] for p in self.ia.pedidos], ensure_ascii=False)
        self.assertIn(cuenta.MENSAJE, resultados, "a la IA le llega el porqué")
        self.assertIsNone(self.nucleo.pendiente)
        self.assertEqual([l for l in self.brazo.llamadas if l[0].startswith("terminal")], [])


class Verificados(_Nucleo):
    def setUp(self):
        super().setUp()
        self.puestos = []
        for nombre, valor in (("flathub_de", lambda n, flathub=None: "org.videolan.VLC" if "vlc" in n.lower()
                               else "com.raro.App" if "raro" in n.lower() else None),
                              ("verificado_flathub", lambda a, abrir=None, ahora=None: a == "org.videolan.VLC")):
            p = mock.patch.object(catalogo, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(cuenta, "instalar_mio", lambda a, correr=None: self.puestos.append(a) or True)
        p.start()
        self.addCleanup(p.stop)

    async def test_instala_solo_para_ella_con_su_si(self):
        self.poner(cuenta.VERIFICADOS)
        await self.cara.pedir("instala vlc")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 5)
        self.assertEqual(self.nucleo.pendiente.args["nombre"], "org.videolan.VLC")
        self.assertEqual(self.puestos, [], "nada antes del «sí»")
        await self.cara.pedir("sí")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho", 5)
        self.assertIn("en tu cuenta", m["texto"])
        self.assertEqual(self.puestos, ["org.videolan.VLC"])
        self.assertEqual(self.instalaciones(), [], "nunca el brazo ni apt")

    async def test_sin_verificar_no(self):
        self.poner(cuenta.VERIFICADOS)
        clase, texto = await self.nucleo._accion("paquetes", "instalar", {"nombre": "raro"}, "instala raro", "t1",
                                                 sin_ia=True)
        self.assertEqual((clase, texto), ("bloqueado", cuenta.NO_VERIFICADO))
        clase, texto = await self.nucleo._accion("paquetes", "instalar", {"nombre": "algo de apt"}, "x", "t1",
                                                 sin_ia=True)
        self.assertEqual(clase, "bloqueado")
        self.assertIsNone(self.nucleo.pendiente)
        self.assertEqual(self.puestos, [])

    async def test_sigue_sin_terminal_ni_sistema(self):
        self.poner(cuenta.VERIFICADOS)
        for h, a, args in (("terminal", "ejecutar", {"orden": "pip install --user x"}),
                           ("paquetes", "actualizar", {}), ("equipo", "controladores", {})):
            self.assertEqual(await self.nucleo._accion(h, a, args, "x", "t1", sin_ia=True),
                             ("bloqueado", cuenta.MENSAJE), (h, a))


class Administrador(_Nucleo):
    async def test_instala_como_hoy(self):
        self.poner(cuenta.ADMIN)
        await self.cara.pedir("instala vlc")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 5)
        await self.cara.pedir("sí")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho", 5)
        self.assertEqual([l[0] for l in self.brazo.hechas("paquetes.instalar")], ["paquetes.instalar"])

    async def test_terminal_como_hoy(self):
        self.poner(cuenta.ADMIN)
        clase, _ = await self.nucleo._accion("terminal", "ejecutar", {"orden": "ls"}, "mira la carpeta", "t1")
        self.assertNotEqual(clase, "bloqueado")

    async def test_sube_a_jose_a_verificados_con_su_codigo(self):
        self.poner(cuenta.ADMIN)
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        self.addAsyncCleanup(voz.__aexit__)
        with mock.patch.object(cuenta, "cuentas", return_value=[JOSE, ANA]):
            await self.cara.pedir("a José Pérez déjale instalar programas verificados")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 5)
            codigo = self.nucleo.pendiente.reto.codigo
            self.assertIn(codigo, p["texto"])
            # revisión 29/11: el titular con el nombre de usuario y el código nunca en voz alta
            self.assertEqual(p["texto"], f"Esto cambia los permisos de jose. Para confirmar, di o escribe el código "
                                         f"{codigo}.")
            await asyncio.sleep(0.3)
            dichos = [m.get("texto", "") for m in voz.recibido if m["tipo"] == "decir"]
            self.assertTrue(any("permisos de jose" in d for d in dichos), dichos)
            self.assertFalse(any(codigo in d for d in dichos), "el código solo en la pantalla")
            self.assertEqual(self.brazo.hechas("cuentas.reto"),
                             [("cuentas.reto", {"cuenta": "jose", "nivel": "verificados"}, None)])
            await self.cara.pedir("sí")   # un «sí» no basta: toca su seguridad
            self.assertEqual(self.brazo.hechas("cuentas.nivel"), [])
            self.assertIsNotNone(self.nucleo.pendiente)
            await self.cara.pedir(codigo)
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho", 5)
        self.assertEqual(self.brazo.hechas("cuentas.nivel"),
                         [("cuentas.nivel", {"cuenta": "jose", "nivel": "verificados"}, None)])

    async def test_ni_administradores_ni_cuentas_que_no_existen(self):
        self.poner(cuenta.ADMIN)
        with mock.patch.object(cuenta, "cuentas", return_value=[JOSE, ANA]):
            await self.cara.pedir("deja a Ana solo para trabajar")
            m = await self.final()
            self.assertIn("administrador", m["texto"])
            await self.cara.pedir("a Pedro déjale instalar programas verificados")
            m = await self.final()
            self.assertIn("No encuentro", m["texto"])
            await self.cara.pedir("¿qué permisos tiene José?")
            m = await self.final()
            self.assertIn("solo trabajo", m["texto"])
        self.assertEqual(self.brazo.llamadas, [])

    async def test_jc3011_no_encuentro_dice_cuales_hay_y_sin_login_sencillo_no_cambia(self):
        self.poner(cuenta.ADMIN)
        rara = {"login": "josé.pérez", "nombre": "José Pérez", "uid": 1003, "admin": False, "nivel": "trabajo",
                "cambiable": False}
        with mock.patch.object(cuenta, "cuentas", return_value=[ANA, rara]):
            await self.cara.pedir("¿qué permisos tiene Pedro Gómez?")
            m = await self.final()
            self.assertIn("No encuentro", m["texto"])
            self.assertIn("josé.pérez", m["texto"], "dice las cuentas que hay")
            self.assertNotIn("(José Pérez)", m["texto"], "revisión 30/11: solo el nombre de usuario, no el visible")
            self.assertIs(self.nucleo.marcas[-1][0], True, "lo listado cuenta como leído de fuera")
            await self.cara.pedir("¿qué permisos tiene José Pérez?")
            m = await self.final()
            self.assertIn("solo trabajo", m["texto"])
            await self.cara.pedir("que José Pérez pueda instalar programas")
            m = await self.final()
            self.assertIn("Crea la cuenta con un nombre sencillo, sin tildes", m["texto"])
        self.assertEqual(self.brazo.llamadas, [], "el brazo no acepta ese nombre de usuario: ni se le pide")

    async def test_si_encajan_varias_pregunta_cual(self):
        """Revisión 29/11: «pedro» se puso «José Pérez» de nombre: se pregunta por el nombre de usuario."""
        self.poner(cuenta.ADMIN)
        pedro = {"login": "pedro", "nombre": "José Pérez", "uid": 1003, "admin": False, "nivel": "trabajo"}
        with mock.patch.object(cuenta, "cuentas", return_value=[JOSE, ANA, pedro]):
            await self.cara.pedir("a José déjale instalar programas verificados")
            m = await self.final()
            self.assertIn("jose o pedro", m["texto"])
            self.assertIsNone(self.nucleo.pendiente, "nada sin saber cuál")
            await self.cara.pedir("al usuario pedro déjale instalar programas verificados")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 5)
            self.assertEqual(self.nucleo.pendiente.args["cuenta"], "pedro")

    async def test_crear_cuenta_voz_corta(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        self.addAsyncCleanup(voz.__aexit__)
        await self.cara.pedir("¿Cómo creo una cuenta para un empleado?")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 5)
        self.assertIn("«Añadir nuevo…»", m["texto"])
        await asyncio.sleep(0.3)
        dichos = [m.get("texto", "") for m in voz.recibido if m["tipo"] == "decir"]
        self.assertEqual(dichos, [frases.respuesta("cuenta_empleado_voz")], "en voz, solo la frase corta")


if __name__ == "__main__":
    unittest.main()
