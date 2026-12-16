# SPDX-License-Identifier: GPL-3.0-or-later
"""La actualización de Markai OS 1 (sistema/actualizacion): lleva y pone también lo de fuera de v3 (la IA local,
equipo.py, el brazo, la unidad de la IA, las carpetas en español) y, si algo falla, vuelve todo lo de antes.
Revisión 17/11.   python3 -m unittest v3/sistema/prueba_actualizacion.py"""
import base64
import io
import pathlib
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PLANTILLA = RAIZ / "sistema" / "actualizacion" / "plantilla.sh"
HACER = RAIZ / "sistema" / "actualizacion" / "hacer-actualizacion.sh"


def funcion(nombre):
    m = re.search(rf"^{nombre}\(\) \{{\n.*?^\}}\n", PLANTILLA.read_text(), re.S | re.M)
    assert m, f"falta {nombre} en plantilla.sh"
    return m.group(0)


def rutas_sistema():
    return re.search(r'^RUTAS_SISTEMA="([^"]+)"', PLANTILLA.read_text(), re.M).group(1)


class VolverConLoDelSistema(unittest.TestCase):
    def preparar(self, copia_sistema_buena=True):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-act2-"))
        self.addCleanup(shutil.rmtree, d, True)
        raiz = d / "raiz"
        v3 = raiz / "usr/lib/markai/v3"
        (v3 / "nucleo").mkdir(parents=True)
        (v3 / "nucleo" / "nuevo.py").write_text("nuevo")
        brazo = raiz / "usr/lib/markai-v3/brazo"
        brazo.mkdir(parents=True)
        (brazo / "reglas.py").write_text("nueva")
        (brazo / "solo_nuevo.py").write_text("x")
        (raiz / "usr/lib/markai/ia").write_text("ia nueva")
        (raiz / "usr/lib/markai/equipo.py").write_text("equipo nuevo")
        (raiz / "etc/systemd/system").mkdir(parents=True)
        (raiz / "etc/systemd/system/markai-ia.service").write_text("unidad nueva")
        # revisión 24/11: lo que trajo la actualización dentro de v3 y fuera (unidades nuevas, apuntadas)
        (v3 / "sistema").mkdir()
        (v3 / "sistema/copias").write_text("nuevo")
        (v3 / "sistema/saludo").write_text("saludo nuevo")
        (v3 / "dock/qml").mkdir(parents=True)
        (v3 / "dock/qml/Vidrio.qml").write_text("nuevo")
        (v3 / "dock/qml/Dock.qml").write_text("dock nuevo")
        usuario = raiz / "usr/lib/systemd/user"
        usuario.mkdir(parents=True)
        for u in ("markai-foco.service", "markai-copias.path", "markai-nucleo.service"):
            (usuario / u).write_text("nueva")
        (raiz / "etc/otra").write_text("no es de la lista")
        nuevas = d / "nuevas"
        nuevas.write_text("usr/lib/systemd/user/markai-foco.service\nusr/lib/systemd/user/markai-copias.path\n"
                          "etc/otra\n../../fuera\n")
        # las copias de antes
        fuente = d / "fuente"
        (fuente / "v3/nucleo").mkdir(parents=True)
        (fuente / "v3/nucleo/viejo.py").write_text("viejo")
        (fuente / "v3/sistema").mkdir()
        (fuente / "v3/sistema/saludo").write_text("saludo viejo")
        (fuente / "v3/dock/qml").mkdir(parents=True)
        (fuente / "v3/dock/qml/Dock.qml").write_text("dock viejo")
        copia = d / "copia.tar.gz"
        with tarfile.open(copia, "w:gz") as tar:
            tar.add(fuente / "v3", arcname="v3")
        copia_sis = d / "sistema.tar.gz"
        if copia_sistema_buena:
            s = d / "sis"
            (s / "usr/lib/markai-v3/brazo").mkdir(parents=True)
            (s / "usr/lib/markai").mkdir(parents=True)
            (s / "usr/lib/markai-v3/brazo/reglas.py").write_text("vieja")
            (s / "usr/lib/markai/ia").write_text("ia vieja")
            (s / "usr/lib/markai/equipo.py").write_text("equipo viejo")
            with tarfile.open(copia_sis, "w:gz") as tar:   # la unidad no estaba: no se toca
                for p in ("usr/lib/markai/ia", "usr/lib/markai/equipo.py", "usr/lib/markai-v3/brazo"):
                    tar.add(s / p, arcname=p)
        else:
            copia_sis.write_bytes(b"roto")
        guion = (f'set -euo pipefail\nV3={v3}\nCOPIA={copia}\nCOPIA_SISTEMA={copia_sis}\nRAIZ={raiz}\n'
                 f'NUEVAS_SISTEMA={nuevas}\n'
                 f'RUTAS_SISTEMA="{rutas_sistema()}"\n{funcion("volver_a_la_copia")}volver_a_la_copia\n')
        return raiz, v3, subprocess.run(["bash", "-c", guion], capture_output=True, text=True)

    def test_vuelve_todo_lo_de_antes(self):
        raiz, v3, r = self.preparar()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual((v3 / "nucleo/viejo.py").read_text(), "viejo")
        self.assertFalse((v3 / "nucleo/nuevo.py").exists())
        self.assertEqual((raiz / "usr/lib/markai/ia").read_text(), "ia vieja")
        self.assertEqual((raiz / "usr/lib/markai/equipo.py").read_text(), "equipo viejo")
        self.assertEqual(sorted(p.name for p in (raiz / "usr/lib/markai-v3/brazo").iterdir()), ["reglas.py"],
                         "el brazo vuelve entero, sin lo nuevo")
        self.assertEqual((raiz / "usr/lib/markai-v3/brazo/reglas.py").read_text(), "vieja")
        self.assertEqual((raiz / "etc/systemd/system/markai-ia.service").read_text(), "unidad nueva",
                         "lo que no estaba en la copia no se toca")
        self.assertEqual(sorted(p.name for p in (raiz / "usr/lib/markai").iterdir()), ["equipo.py", "ia", "v3"],
                         "no quedan restos")

    def test_deshacer_no_mezcla(self):
        """Revisión 24/11: el árbol v3 vuelve a ser el de la copia (sin lo que trajo la actualización) y se quitan las
        unidades que ella puso; solo las de RUTAS_SISTEMA apuntadas como nuevas."""
        raiz, v3, r = self.preparar()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(sorted(str(p.relative_to(v3)) for p in v3.rglob("*") if p.is_file()),
                         ["dock/qml/Dock.qml", "nucleo/viejo.py", "sistema/saludo"])
        self.assertEqual((v3 / "sistema/saludo").read_text(), "saludo viejo")
        self.assertEqual((v3 / "dock/qml/Dock.qml").read_text(), "dock viejo")
        usuario = raiz / "usr/lib/systemd/user"
        self.assertEqual(sorted(p.name for p in usuario.iterdir()), ["markai-nucleo.service"],
                         "fuera las unidades nuevas; la que ya estaba se queda")
        self.assertEqual((raiz / "etc/otra").read_text(), "no es de la lista", "nada fuera de RUTAS_SISTEMA")

    def test_copia_del_sistema_rota_no_toca_nada(self):
        raiz, v3, r = self.preparar(copia_sistema_buena=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((v3 / "nucleo/nuevo.py").read_text(), "nuevo")
        self.assertEqual((v3 / "sistema/copias").read_text(), "nuevo")
        self.assertEqual((raiz / "usr/lib/markai/ia").read_text(), "ia nueva")
        self.assertTrue((raiz / "usr/lib/systemd/user/markai-foco.service").exists())

    def test_las_nuevas_se_apuntan_antes_de_tocar_nada(self):
        texto = PLANTILLA.read_text()
        apunta = texto.index('if [[ ! -e /$p ]]; then echo "$p"; fi; done > "$NUEVAS_SISTEMA"')
        self.assertLess(apunta, texto.index("if ! poner_lo_nuevo"))
        self.assertGreater(apunta, texto.index("if [[ ! -f $COPIA_SISTEMA ]]; then"), "solo la primera vez")
        rutas = rutas_sistema().split()
        for p in ("usr/lib/systemd/user/markai-copias.path", "usr/lib/systemd/user/markai-copias.service",
                  "usr/lib/systemd/user/markai-copias.timer", "usr/lib/systemd/user/markai-foco.service",
                  "usr/lib/systemd/user/markai-actualizaciones.service", "usr/share/applications/markai-papelera.desktop"):
            self.assertIn(p, rutas)
        deshacer = texto.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0]
        self.assertLess(deshacer.index("systemctl --global disable $NUEVAS_UNIDADES"), deshacer.index("volver_a_la_copia"),
                        "se desactivan mientras sus unidades aún están")
        self.assertIn("rm -f /home/*/.cache/plasma_theme_markai*", deshacer, "la caché del tema, también al volver")

    def test_la_voz_solo_si_ya_esta(self):
        poner = funcion("poner_lo_nuevo")
        self.assertIn('if [[ -f $V3/voz/voz.py ]]; then\n    install -m 644 "$C"/voz/*.py "$V3/voz/" || return 1', poner)
        self.assertNotIn("markai-voz.service", poner)
        self.assertNotIn("liboido", poner)
        self.assertIn('"$V3/voz"', funcion("comprobar_lo_nuevo"))


class LoQuePone(unittest.TestCase):
    def test_pone_cada_pieza_en_su_sitio(self):
        poner = funcion("poner_lo_nuevo")
        for destino in ('"$C/lib/equipo.py" /usr/lib/markai/equipo.py', 'install -m 755 "$C/lib/ia" /usr/lib/markai/ia',
                        '"$C"/brazo/{fichas,reglas,verbos,sistema,canal,formas_root,fuentes_oficiales}.py /usr/lib/markai-v3/brazo/',
                        'install -m 755 "$C/brazo/servicio.py" /usr/lib/markai-v3/brazo/servicio.py',
                        '"$C/unidades/markai-ia.service" /etc/systemd/system/markai-ia.service'):
            self.assertIn(destino, poner)
        for linea in poner.strip().splitlines()[1:-1]:
            if linea.strip().startswith("install"):
                self.assertIn("|| return 1", linea, "cada paso, todo o nada")

    def test_comprueba_y_vuelve_todo(self):
        texto = PLANTILLA.read_text()
        comprobar = funcion("comprobar_lo_nuevo")
        for cosa in ("/usr/lib/markai/equipo.py", "/usr/lib/markai-v3/brazo", "py_compile", "/usr/lib/markai/ia hilos"):
            self.assertIn(cosa, comprobar)
        self.assertRegex(texto, r"if ! poner_lo_nuevo \|\| ! comprobar_lo_nuevo; then\n  volver_a_la_copia")
        for p in ("usr/lib/markai/ia", "usr/lib/markai/equipo.py", "usr/lib/markai-v3/brazo",
                  "etc/systemd/system/markai-ia.service"):
            self.assertIn(p, rutas_sistema().split())
        self.assertIn('tar -czf "$COPIA_SISTEMA.parcial" -C / -T', texto)
        self.assertIn("systemctl daemon-reload", texto.split("comprobar_lo_nuevo; then", 1)[1].split("\nfi\n", 1)[0])
        self.assertIn("systemctl daemon-reload", texto.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0])
        self.assertIn('carpetas-es.sh" "${IDIOMA:-es_CO.UTF-8}"', texto)
        self.assertRegex(texto.split("exit 0\n__CARGA__")[0].rstrip().splitlines()[-2], r"Reinicia")

    def test_no_toca_la_ia_que_eligio_la_persona(self):
        """Amigo de JC 30/11: tras la 2911 volvió a la IA básica. La actualización (ni al poner ni al --deshacer) no
        toca las IA bajadas (/usr/share/markai/ia) ni ia.conf (ELEGIDA=, la que bajó con su «sí»): la elige
        «ia elegir» al arrancar, y la que lleva la actualización es la de v3/sistema/ia, la que respeta la elegida."""
        texto = PLANTILLA.read_text()
        for p in rutas_sistema().split():
            self.assertFalse(p.startswith(("usr/share/markai", "etc/markai", "var/lib/markai")), p)
        self.assertNotIn("usr/share/markai/ia", texto)
        self.assertNotRegex(texto, r"(?<![\w/])/?etc/markai/ia\.conf|ia\.conf")
        self.assertIn('cp "$T/v3/sistema/ia" "$T/agente/equipo.py" "$C/lib/"', HACER.read_text())
        ia = (RAIZ / "v3" / "sistema" / "ia").read_text()
        self.assertIn("apuntar_elegida(archivo)", ia)
        self.assertIn('leer_conf().get("ELEGIDA"', ia)

    def test_revision_2211_bajas(self):
        """Revisión 22/11: B1 (el núcleo de cada sesión vuelve a arrancar con su unidad nueva, si no lo lanzó él),
        B3 (con markai-actualizar, se enseña a usarlo) y B4 (--deshacer quita el aviso semanal; la firma se queda)."""
        texto = PLANTILLA.read_text()
        despues = texto.split("if ! poner_lo_nuevo", 1)[1]
        self.assertIn('systemctl --user -M "$u@" daemon-reload', despues)
        self.assertIn('systemctl --user -M "$u@" try-restart markai-nucleo.service', despues)
        self.assertIn("grep -q 'markai-nucleo\\.service' /proc/self/cgroup", despues, "nunca se corta a sí misma")
        self.assertLess(despues.index("systemctl daemon-reload"), despues.index("try-restart markai-nucleo"))
        self.assertIn("Reinicia", texto.split("exit 0\n__CARGA__")[0].rstrip().splitlines()[-2])
        self.assertNotIn("sudo bash $ARCHIVO", texto)
        self.assertIn('ORDEN="sudo markai-actualizar"', texto)
        self.assertIn("$ORDEN $ARCHIVO", texto.split("[[ $EUID == 0 ]]", 1)[1].split("\n", 1)[0])
        deshacer = texto.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("systemctl --global disable $NUEVAS_UNIDADES", deshacer)
        self.assertIn("markai-actualizaciones.timer", re.search(r'NUEVAS_UNIDADES="([^"]+)"', deshacer)[1].split())
        for queda in ("$FIRMA_PUBLICA", "/usr/sbin/markai-actualizar", "52markai-mozilla", "20auto-upgrades"):
            self.assertNotIn(f"rm -f {queda}", deshacer, "lo de seguridad se queda")
        r = subprocess.run(["bash", "-n", str(PLANTILLA)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_entrada_con_contrasena(self):
        """JC 19/11: el Asus instalado entraba sin pedir la contraseña; la actualización lo arregla."""
        texto = PLANTILLA.read_text()
        self.assertIn('bash "$C/entrada-con-clave.sh"', texto)
        self.assertNotIn("entrada-con-clave", texto.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0],
                         "deshacer no vuelve a entrar sin contraseña")
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-entrada-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "etc/sddm.conf.d").mkdir(parents=True)
        (d / "etc/sddm.conf").write_text("[Autologin]\nUser=lucia\nSession=plasma\n\n[General]\nNumlock=on\n")
        (d / "etc/sddm.conf.d/kde_settings.conf").write_text("[Theme]\nCurrent=markai\n\n[ Autologin ]\n"
                                                              "Relogin=false\nuser = lucia\n")
        (d / "etc/sddm.conf.d/markai.conf").write_text("[Theme]\nCurrent=markai\n")
        r = subprocess.run(["bash", str(RAIZ / "sistema/entrada-con-clave.sh"), str(d)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((d / "etc/sddm.conf").read_text(), "[Autologin]\nSession=plasma\n\n[General]\nNumlock=on\n")
        self.assertEqual((d / "etc/sddm.conf.d/kde_settings.conf").read_text(),
                         "[Theme]\nCurrent=markai\n\n[ Autologin ]\n")
        self.assertEqual((d / "etc/sddm.conf.d/markai.conf").read_text(), "[Theme]\nCurrent=markai\n")
        self.assertIn("2 archivo", r.stdout)

    def test_sesion_vacia(self):
        """JC 20/11: al reiniciar volvían a abrirse 3-4 ventanas de Descargas ya cerradas. Plasma empieza limpio."""
        texto = PLANTILLA.read_text()
        self.assertIn('bash "$C/sesion-vacia.sh"', texto)
        deshacer = texto.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("sesion-antes-", deshacer, "deshacer devuelve la sesión como estaba")
        self.assertLess(texto.index("sesion-antes-$VERSION"), texto.index('bash "$C/sesion-vacia.sh"'),
                        "la copia se guarda antes de cambiar nada")
        self.assertIn("sesion-vacia.sh", (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text())
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-sesion-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "home/lucia/.config").mkdir(parents=True)
        (d / "home/ana/.config").mkdir(parents=True)
        (d / "home/pedro").mkdir(parents=True)
        (d / "home/lucia/.config/ksmserverrc").write_text(
            "[General]\nloginMode=restorePreviousLogout\nexcludeApps=\n\n[Session: saved at previous logout]\ncount=3\n")
        (d / "home/ana/.config/ksmserverrc").write_text("[Session: saved at previous logout]\ncount=1\n")
        r = subprocess.run(["bash", str(RAIZ / "sistema/sesion-vacia.sh"), str(d)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("3 archivo", r.stdout)
        self.assertEqual((d / "home/lucia/.config/ksmserverrc").read_text(),
                         "[General]\nloginMode=emptySession\nexcludeApps=\n\n[Session: saved at previous logout]\n"
                         "count=3\n")
        self.assertEqual((d / "home/ana/.config/ksmserverrc").read_text(),
                         "[Session: saved at previous logout]\ncount=1\n\n[General]\nloginMode=emptySession\n")
        self.assertRegex((d / "etc/xdg/ksmserverrc").read_text(), r"\[General\]\nloginMode=emptySession\n$")
        self.assertFalse((d / "home/pedro/.config").exists(), "no se crea nada en casas ajenas")
        r = subprocess.run(["bash", str(RAIZ / "sistema/sesion-vacia.sh"), str(d)], capture_output=True, text=True)
        self.assertIn("0 archivo", r.stdout, "dos veces no cambia nada")

    def test_sesion_vacia_no_sigue_enlaces(self):
        """Revisión 20/11: root miraba «no es un enlace» y luego escribía; cambiarlo por un enlace entre medias le hacía
        escribir donde apuntara. Se abre sin seguir enlaces y por el mismo descriptor (aquí: el cambio ya hecho)."""
        texto = (RAIZ / "sistema/sesion-vacia.sh").read_text()
        funciones = texto[texto.index("AWK_SESION='"):texto.index("\ncambiados=0")]
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-sesion-enlace-"))
        self.addCleanup(shutil.rmtree, d, True)
        fuera = d / "etc-shadow"
        fuera.write_text("root:secreto\n")
        (d / "home/lucia/.config").mkdir(parents=True)
        (d / "home/lucia/.config/ksmserverrc").symlink_to(fuera)        # el archivo cambiado por un enlace
        (d / "otra").mkdir()
        (d / "otra/ksmserverrc").write_text("[General]\nloginMode=restorePreviousLogout\n")
        (d / "home/ana").mkdir(parents=True)
        (d / "home/ana/.config").symlink_to(d / "otra")                  # o la carpeta .config entera
        (d / "home/pedro/.config").mkdir(parents=True)
        (d / "home/pedro/.config/ksmserverrc").write_text("[General]\nloginMode=restorePreviousLogout\n")
        for casa, cambia in (("lucia", False), ("ana", False), ("pedro", True)):
            r = subprocess.run(["bash", "-c", funciones + '\nponer_suyo "$1"', "_", str(d / "home" / casa)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0 if cambia else 1, (casa, r.stderr))
        self.assertEqual(fuera.read_text(), "root:secreto\n")
        self.assertEqual((d / "otra/ksmserverrc").read_text(), "[General]\nloginMode=restorePreviousLogout\n")
        self.assertEqual((d / "home/pedro/.config/ksmserverrc").read_text(), "[General]\nloginMode=emptySession\n")
        self.assertIn('poner_suyo "${f%/.config/ksmserverrc}"', texto, "las casas, siempre por poner_suyo")

    def test_las_carpetas_no_renombran_casas(self):
        texto = (RAIZ / "sistema" / "carpetas-es.sh").read_text()
        self.assertNotIn("/home", texto)


class SinInternet(unittest.TestCase):
    """Revisión 19/11: sin red la actualización se paraba en «apt-get update» aunque todo estuviera ya puesto."""
    def correr(self, estados, apt_ok, paquetes="hplip sane kdeconnect syncthing"):
        """estados: {paquete: «ii»/«rc»/…} (el que no está, dpkg-query falla)."""
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-act4-"))
        self.addCleanup(shutil.rmtree, d, True)
        tabla = "".join(f"{p}) printf '%s' '{e} ';;\n" for p, e in estados.items())
        (d / "dpkg-query").write_text(f"#!/bin/bash\ncase \"${{@: -1}}\" in\n{tabla}*) exit 1;;\nesac\n")
        (d / "apt-get").write_text(f"#!/bin/bash\necho \"$*\" >> {d}/apt.log\nexit {0 if apt_ok else 100}\n")
        for f in ("dpkg-query", "apt-get"):
            (d / f).chmod(0o755)
        texto = PLANTILLA.read_text()
        lineas = "".join(re.search(rf"^{v}=.*\n", texto, re.M).group(0) for v in ("OPCIONALES", "NECESARIOS",
                                                                                   "FALTAN_OPCIONALES"))
        guion = (f"set -euo pipefail\ndice() {{ printf '\\n» %s\\n' \"$*\"; }}\nPAQUETES=\"{paquetes}\"\n{lineas}"
                 f'{funcion("faltan_de")}{funcion("poner_los_paquetes")}poner_los_paquetes\necho "FALTAN=$FALTAN_OPCIONALES"\n')
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True,
                           env={"PATH": f"{d}:/usr/bin:/bin"})
        log = (d / "apt.log").read_text() if (d / "apt.log").exists() else ""
        return r, log

    def test_todo_puesto_no_descarga(self):
        r, log = self.correr({"hplip": "ii", "sane": "ii", "kdeconnect": "ii", "syncthing": "ii"}, apt_ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(log, "", "sin red y con todo puesto, apt no se toca")
        self.assertIn("ya estaban puestos", r.stdout)

    def test_falta_uno_y_sin_red_para_claro(self):
        for estados in ({"hplip": "ii", "sane": "rc"}, {"hplip": "ii"}):
            with self.subTest(estados=estados):
                r, log = self.correr({**estados, "kdeconnect": "ii", "syncthing": "ii"}, apt_ok=False)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("update", log)
                self.assertIn("¿Hay internet?", r.stdout)
                # revisión 26/11: nombra lo que falta, no «impresoras, LibreOffice…»
                self.assertIn("(sane)", r.stdout)
                self.assertNotIn("LibreOffice", r.stdout)
                self.assertNotIn("impresoras", r.stdout)

    def test_falta_uno_con_red_lo_pone(self):
        r, log = self.correr({"hplip": "ii", "sane": "un", "kdeconnect": "ii", "syncthing": "ii"}, apt_ok=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("install sane", log)

    def test_sin_internet_lo_del_celular_y_mis_equipos_es_opcional(self):
        # revisión 26/11: por USB y sin internet se caía entera si faltaban syncthing o kdeconnect
        r, log = self.correr({"hplip": "ii", "sane": "ii", "kdeconnect": "ii"}, apt_ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Mis equipos se activará cuando haya internet", r.stdout)
        self.assertIn("FALTAN=syncthing", r.stdout)
        self.assertNotIn("LibreOffice", r.stdout)
        r, log = self.correr({"hplip": "ii", "sane": "ii"}, apt_ok=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("install kdeconnect syncthing", log)
        self.assertIn("FALTAN=\n", r.stdout)

    def test_el_resumen_nombra_mis_equipos_y_deshacer_lo_para(self):
        texto = PLANTILLA.read_text()
        self.assertIn("Nuevo: Mis equipos (Syncthing)", texto)
        self.assertIn("markai-equipos.service", re.search(r'^UNIDADES_DE_SESION="([^"]+)"', texto, re.M).group(1))

    def test_se_usa_antes_de_tocar_nada(self):
        texto = PLANTILLA.read_text()
        self.assertLess(texto.index("poner_los_paquetes || exit 1"), texto.index('install -d -m 700 /var/backups/markai'))


VERIFICADOR = RAIZ / "sistema" / "actualizacion" / "markai-actualizar"
CAMINO = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"   # el openssl de Homebrew antes que LibreSSL


def openssl_ed25519():
    """¿Hay un openssl que firme con Ed25519? (el de Homebrew en el Mac; el de Ubuntu)"""
    if not shutil.which("openssl", path=CAMINO):
        return False
    d = tempfile.mkdtemp()
    try:
        return subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", f"{d}/k"],
                              capture_output=True, env={"PATH": CAMINO}).returncode == 0
    finally:
        shutil.rmtree(d, True)


def llaves_de_prueba(d):
    """Un par de llaves de usar y tirar (nunca la de verdad, que solo está en el Mac donde se fabrica)."""
    d.mkdir(parents=True, exist_ok=True)
    privada, publica = d / "prueba.key", d / "prueba.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(privada)], check=True,
                   capture_output=True, env={"PATH": CAMINO})
    subprocess.run(["openssl", "pkey", "-in", str(privada), "-pubout", "-out", str(publica)], check=True,
                   capture_output=True, env={"PATH": CAMINO})
    return privada, publica


def elf(maquina=0x3E):
    """La cabecera de un ELF de 64 bits little endian para esa máquina (x86-64: 0x3E; ARM64: 0xB7)."""
    return b"\x7fELF\x02\x01\x01" + bytes(11) + maquina.to_bytes(2, "little") + bytes(44)


def cabeza_git():
    return subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


def binarios_de_prueba(d, commit=None, cara=None, dock=None, sumas=None):
    """Una carpeta como binarios-x86 (cara, dock y FUENTE.txt), con programas de mentira: solo la cabecera ELF."""
    import hashlib
    b = pathlib.Path(d) / "binarios-x86"
    b.mkdir(parents=True, exist_ok=True)
    (b / "cara").write_bytes(cara if cara is not None else elf() + b"cara")
    (b / "dock").write_bytes(dock if dock is not None else elf() + b"dock")
    if sumas is None:
        sumas = {n: hashlib.sha256((b / n).read_bytes()).hexdigest() for n in ("cara", "dock")}
    (b / "FUENTE.txt").write_text(f"commit {commit or cabeza_git()}\n{sumas['cara']}  markai-cara\n"
                                  f"{sumas['dock']}  markai-dock\n")
    return b


class Firma(unittest.TestCase):
    """Auditoría 22/11 (hallazgo 6): la actualización va firmada (Ed25519) y el sistema solo acepta las firmadas."""

    def test_la_comprobacion_es_la_misma_en_los_dos_sitios(self):
        for nombre in ("comprobar_firma", "firma_de_markai"):   # firma_de_markai: la principal o la de reserva (26/11)
            def de(texto):
                return re.search(rf"^{nombre}\(\) \{{\n.*?^\}}\n", texto, re.S | re.M).group(0)
            self.assertEqual(de(PLANTILLA.read_text()), de(VERIFICADOR.read_text()), nombre)

    def test_la_llave_publica_va_en_el_repositorio_y_la_privada_no(self):
        publica = (RAIZ / "sistema/actualizacion/firma-actualizaciones.pem").read_text()
        self.assertTrue(publica.startswith("-----BEGIN PUBLIC KEY-----"))
        for f in (RAIZ / "sistema").rglob("*"):
            if f.is_file() and f.suffix in ("", ".pem", ".key", ".sh") and f.stat().st_size < 200_000:
                self.assertNotIn("PRIVATE KEY-----", f.read_text(errors="replace"), f"llave privada en {f}")
        self.assertIn(".markai-firma/actualizaciones.key", HACER.read_text(), "fuera del repositorio")

    def test_la_plantilla_comprueba_antes_de_tocar_nada(self):
        texto = PLANTILLA.read_text()
        firma = texto.index('firma_de_markai "$0" "$FIRMA_PUBLICA" "$FIRMA_RESERVA"')
        self.assertLess(firma, texto.index("--deshacer ]]; then"), "también antes de deshacer")
        self.assertLess(firma, texto.index("base64 -d | tar -xz"))
        self.assertIn("confianza en el primer uso", texto, "la primera vez (el Asus) se dice claro")
        self.assertIn('install -D -m 644 "$c/firma/actualizaciones.pem" "$FIRMA_PUBLICA"', funcion("poner_las_llaves"))
        self.assertIn('install -D -m 644 "$c/firma/reserva.pem" "$FIRMA_RESERVA"', funcion("poner_las_llaves"))
        self.assertIn('\nponer_las_llaves "$C"\n', texto)
        self.assertIn('install -m 755 "$C/firma/markai-actualizar" /usr/sbin/markai-actualizar', texto)
        self.assertIn("más viejo que la actualización que ya tienes", texto, "no se vuelve a una vieja firmada")
        self.assertIn("grep -v '^#FIRMA '", texto, "la firma no se mezcla con la carga")

    @unittest.skipUnless(openssl_ed25519(), "hace falta openssl con Ed25519")
    def test_firmada_pasa_y_cambiada_no(self):
        import hashlib
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-firma-"))
        self.addCleanup(shutil.rmtree, d, True)
        privada, publica = llaves_de_prueba(d)
        archivo = d / "act.sh"
        archivo.write_text("#!/bin/bash\necho hola\nexit 0\n__CARGA__\nQUJD\n")
        mensaje = d / "m"
        mensaje.write_text(f"markai-actualizacion\nfecha=123\nsha256={hashlib.sha256(archivo.read_bytes()).hexdigest()}\n")
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(privada), "-rawin", "-in", str(mensaje),
                        "-out", str(d / "f")], check=True, capture_output=True, env={"PATH": CAMINO})
        with archivo.open("a") as f:
            f.write(f"#FIRMA fecha=123 sig={base64.b64encode((d / 'f').read_bytes()).decode()}\n")

        def mirar(llave=publica):
            return subprocess.run(["bash", str(VERIFICADOR), "--comprobar", str(archivo)], capture_output=True,
                                  env={"PATH": CAMINO, "MARKAI_FIRMA_PUBLICA": str(llave)}).returncode
        self.assertEqual(mirar(), 0)
        bueno = archivo.read_text()
        for nombre, malo in (("un cambio en la cabecera", bueno.replace("echo hola", "echo malo")),
                             ("un cambio en la carga", bueno.replace("QUJD", "QUJE")),
                             ("la fecha también va firmada", bueno.replace("fecha=123", "fecha=999")),
                             ("sin firma", bueno.rsplit("#FIRMA", 1)[0])):
            archivo.write_text(malo)
            self.assertNotEqual(mirar(), 0, nombre)
        archivo.write_text(bueno)
        _, otra = llaves_de_prueba(d / "otra")
        self.assertNotEqual(mirar(otra), 0, "con otra llave")


@unittest.skipUnless(shutil.which("sha256sum") and shutil.which("git") and openssl_ed25519(),
                     "hace falta sha256sum, git y openssl con Ed25519")
class ElArchivoLleva(unittest.TestCase):
    def test_lleva_lo_de_fuera_de_v3(self):
        import os
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-act3-"))
        self.addCleanup(shutil.rmtree, d, True)
        privada, publica = llaves_de_prueba(d)
        entorno = {**os.environ, "PATH": CAMINO, "MARKAI_FIRMA_LLAVE": str(privada),
                   "MARKAI_FIRMA_PUBLICA": str(publica), "MARKAI_BINARIOS_X86": str(binarios_de_prueba(d))}
        r = subprocess.run(["bash", str(HACER), "prueba", str(d / "act.sh")], capture_output=True, text=True,
                           env=entorno)
        self.assertEqual(r.returncode, 0, r.stderr)
        texto = (d / "act.sh").read_text()
        self.assertRegex(texto.splitlines()[-1], r"^#FIRMA fecha=\d+ sig=[A-Za-z0-9+/=]+$")
        texto = texto.rsplit("#FIRMA ", 1)[0]
        cabeza, carga = texto.split("\n__CARGA__\n", 1)
        paquetes = re.search(r'^PAQUETES="([^"]+)"', cabeza, re.M).group(1).split()
        # revisión 29/11: la lista entera de la ISO (no un trozo), sin el instalador ni la sesión en vivo
        for p in ("kde-plasma-desktop", "hplip", "unattended-upgrades", "xdg-user-dirs", "python3-onnxruntime", "curl",
                  "python3-pip", "pipx", "software-properties-common", "flatpak", "konsole"):
            self.assertIn(p, paquetes)
        self.assertEqual([p for p in paquetes if p.startswith(("calamares", "live-"))], [])
        self.assertEqual(len(paquetes), len(set(paquetes)))
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(carga)), mode="r:gz") as tar:
            nombres = set(tar.getnames())
        for f in ("carga/lib/ia", "carga/lib/equipo.py", "carga/brazo/reglas.py", "carga/brazo/servicio.py",
                  "carga/unidades/markai-ia.service", "carga/carpetas-es.sh", "carga/nucleo/equipo.py",
                  "carga/entrada-con-clave.sh", "carga/sesion-vacia.sh",
                  # JC 19/11: quitar fondos sin internet y «Seguir en el panel» (la barra lee sus QML al arrancar)
                  "carga/modelos/u2netp.onnx", "carga/modelos/LICENCIA-u2netp.txt", "carga/cara/Cara.qml",
                  "carga/nucleo/fondo.py", "carga/nucleo/imagenes.py", "carga/nucleo/ventanas.py",
                  "carga/dock/Dock.qml", "carga/dock/markai-papelera.desktop",
                  # JC 20/11: las más usadas en el inicio y el protector de pantalla (QML + núcleo; nada compilado)
                  "carga/cara/Inicio.qml", "carga/cara/Reposo.qml", "carga/cara/ReposoCapa.qml",
                  "carga/cara/ProtectorEsfera.qml", "carga/cara/MarkaiEsfera.qml", "carga/nucleo/apps_uso.py",
                  "carga/nucleo/reposo.py", "carga/sistema/oido",
                  # JC 22/11: los protectores de diseño (QML, el shader de Onde y sus vídeos H.264 e imágenes)
                  "carga/cara/ProtectorOnde.qml", "carga/cara/ProtectorCorona.qml", "carga/cara/ProtectorRisonanza.qml",
                  "carga/cara/BucleVideo.qml", "carga/cara/BucleReproductor.qml",
                  *(f"carga/cara/protectores/{n}" for n in (
                      "onde-768.mp4", "onde.jpg", "corona-768.mp4", "corona-1080.mp4", "corona.jpg",
                      "risonanza-768.mp4", "risonanza-1080.mp4", "risonanza.jpg")),
                  # auditoría 22/11
                  "carga/apt/52markai-mozilla", "carga/firma/actualizaciones.pem", "carga/firma/markai-actualizar",
                  "carga/brazo/markai-brazo.service", "carga/usuario/markai-nucleo.service",
                  "carga/usuario/markai-llavero.service", "carga/usuario/markai-actualizaciones.service",
                  "carga/usuario/markai-actualizaciones.timer", "carga/sistema/actualizaciones",
                  # JC 22/11: los formatos siguen al idioma; el tamaño de todo (núcleo + QML del panel y el dock)
                  "carga/formatos-del-idioma.sh", "carga/nucleo/tamano.py", "carga/cara/Panel.qml",
                  "carga/cara/Agente.qml", "carga/cara/Tarjeta.qml",
                  # JC 23/11: la esfera del inicio de Plasma aterriza en la del dock
                  "carga/inicio/Splash.qml",
                  # JC 24/11: un solo vidrio: el de la barra también en el dock y en la barra de arriba (tema de Plasma)
                  "carga/cara/Vidrio.qml", "carga/dock/Vidrio.qml", "carga/dock/MarkaiEsfera.qml",
                  # lupa 30/11: los colores de Markai en claro y en oscuro (Tema.qml), en la barra y en el dock
                  "carga/cara/Tema.qml", "carga/dock/Tema.qml", "carga/cara/onde.frag.qsb", "carga/tema/markai/plasmarc",
                  "carga/tema/markai/metadata.json", "carga/tema/markai/colors",
                  "carga/tema/markai/translucent/widgets/panel-background.svg",
                  "carga/tema/markai/solid/widgets/panel-background.svg",
                  "carga/tema/markai/widgets/panel-background.svg", "carga/tema/markai/widgets/tasks.svg",
                  # JC 24/11: copias de seguridad, el celular y la foto del sistema (y el aviso suave de la copia)
                  "carga/nucleo/copias.py", "carga/nucleo/celular.py", "carga/nucleo/fotos_sistema.py",
                  "carga/sistema/copias", "carga/usuario/markai-copias.service", "carga/usuario/markai-copias.timer",
                  "carga/usuario/markai-copias.path", "carga/brazo/sistema.py",
                  # revisión 24/11: el clic fuera con la barra de antes y la voz (solo sus programas y textos)
                  "carga/sistema/foco", "carga/usuario/markai-foco.service", "carga/voz/voz.py",
                  "carga/voz/palabra-markai-fonemas.txt",
                  # 25/11: el dictado sin internet (el programa, su puerta, su bajada y las licencias; el modelo no)
                  "carga/sistema/dictado_local.py", "carga/usuario/markai-dictado-local.socket",
                  "carga/usuario/markai-dictado-local.service", "carga/unidades/markai-dictado-bajar.service",
                  "carga/unidades/markai-dictado-bajar.timer", "carga/modelos/LICENCIA-canary.txt",
                  "carga/modelos/LICENCIA-sherpa-onnx.txt",
                  # JC 25/11: el ecosistema (los botones de Markai en el celular, mis equipos con Syncthing)
                  "carga/sistema/celular-boton", "carga/usuario/markai-equipos.service", "carga/nucleo/equipos.py",
                  "carga/nucleo/qr.py",
                  # JC 26/11: la bienvenida y la guía (su módulo, lo que la abre, su lanzador y su icono)
                  "carga/nucleo/bienvenida.py", "carga/sistema/guia", "carga/sistema/markai-guia.desktop",
                  # JC 02/12: «Protector de pantalla» en Preferencias
                  "carga/sistema/protector", "carga/sistema/markai-protector.desktop", "carga/cara/ProtectoresAjustes.qml",
                  "carga/sistema/markai-guia.svg", "carga/sistema/markai-fondo.desktop", "carga/cara/Bienvenida.qml", "carga/cara/BienvenidaCapa.qml",
                  # JC 27/11: la papelera del dock con el estilo de los demás
                  "carga/sistema/markai-papelera.svg", "carga/sistema/markai-papelera-llena.svg",
                  # revisión 29/11: la acción de polkit de la terminal, el dictado con -s -E, los lanzadores, la
                  # terminal solo del administrador y los programas compilados de la barra y del dock
                  "carga/brazo/org.markai.brazo.policy", "carga/usuario/markai-dictado.service",
                  "carga/sistema/markai-cara.desktop", "carga/sistema/markai-agente.desktop",
                  "carga/terminal-solo-admin.sh", "carga/bin/markai-cara", "carga/bin/markai-dock"):
            self.assertIn(f, nombres)
        self.assertEqual([n for n in nombres if n.endswith((".onnx", ".so", ".bz2"))], ["carga/modelos/u2netp.onnx"],
                         "Canary y sherpa-onnx no van en el archivo: los baja el equipo")
        voz = sorted(n for n in nombres if n.startswith("carga/voz/"))
        self.assertTrue(all(n.endswith((".py", ".txt")) for n in voz), voz)
        self.assertFalse([n for n in voz if "/prueba_" in n or "/medir" in n], "sin pruebas ni medidas")
        # el dock sin Vidrio.qml no carga: va con él; el tema, solo donde ya está, y «deshacer» lo devuelve
        plantilla = PLANTILLA.read_text()
        self.assertIn('install -m 644 "$C/dock/Vidrio.qml" "$V3/dock/qml/" || return 1', funcion("poner_lo_nuevo"))
        self.assertIn('install -m 644 "$C/dock/Tema.qml" "$V3/dock/qml/" || return 1', funcion("poner_lo_nuevo"))
        self.assertIn('cp -r "$C/tema/markai/." /usr/share/plasma/desktoptheme/markai/ || return 1', funcion("poner_lo_nuevo"))
        self.assertIn("usr/share/plasma/desktoptheme/markai", rutas_sistema().split())
        self.assertIn("rm -f /home/*/.cache/plasma_theme_markai*", plantilla)
        # los protectores van sueltos junto a Cara.qml (Protector<Nombre>.qml): el comodín *.qml los lleva todos
        self.assertIn('cp "$T"/v3/cara/qml/*.qml "$T"/v3/cara/qml/*.js "$C/cara/"', HACER.read_text())
        self.assertIn('install -m 644 "$C"/cara/*.qml "$V3/cara/qml/"', PLANTILLA.read_text())
        self.assertIn('install -m 644 "$C"/cara/protectores/* "$V3/cara/qml/protectores/"', PLANTILLA.read_text())
        # los vídeos de los protectores necesitan QtMultimedia en QML (JC 22/11): va en la lista y en la actualización
        self.assertIn(" qml6-module-qtmultimedia ", cabeza)
        # JC 24/11: rsync (la copia de seguridad) y kdeconnect (el celular) van en la lista y en la actualización
        self.assertIn(" rsync kdeconnect ", cabeza)
        self.assertIn(" kdeconnect syncthing ", cabeza, "JC 25/11: la actualización instala Syncthing con apt")
        sin = subprocess.run(["bash", str(HACER), "prueba", str(d / "sin.sh")], capture_output=True, text=True,
                             env={**entorno, "MARKAI_FIRMA_LLAVE": str(d / "no-existe")})
        self.assertNotEqual(sin.returncode, 0, "sin la llave privada no sale ninguna actualización")
        self.assertFalse((d / "sin.sh").exists())


class LoNuevoDeLaAuditoria(unittest.TestCase):
    """Auditoría 22/11: cada arreglo llega también a los equipos ya instalados (por la actualización) y a la ISO."""

    def test_la_actualizacion_pone_cada_arreglo(self):
        texto = PLANTILLA.read_text()
        for cosa in ('/etc/apt/apt.conf.d/52markai-mozilla', 'markai-brazo.service" /usr/lib/systemd/system/markai-brazo',
                     '"$C"/usuario/markai-* /usr/lib/systemd/user/',
                     'systemctl --global enable markai-actualizaciones.timer',
                     'groupadd --system markai-llave-ia', '/usr/lib/markai/ia llave',
                     '{saludo,llavero,oido,resumen,alarma,actualizaciones,copias,novedades,rutina}'):
            self.assertIn(cosa, texto)
        for p in ("usr/lib/systemd/system/markai-brazo.service", "usr/lib/systemd/user/markai-nucleo.service",
                  "usr/lib/systemd/user/markai-llavero.service"):
            self.assertIn(p, rutas_sistema().split(), "deshacer las devuelve como estaban")
        self.assertLess(texto.index("groupadd --system markai-llave-ia"), texto.index('"$C/unidades/markai-ia.service"'),
                        "el grupo existe antes de poner la unidad que lo usa")

    def test_la_iso_lleva_cada_arreglo(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        self.assertIn("52markai-mozilla", iso)
        for cosa in ("groupadd --system markai-llave-ia", "firma-actualizaciones.pem", "firma-reserva.pem",
                     "/usr/share/markai/firma/reserva.pem", "/usr/sbin/markai-actualizar",
                     "markai-actualizaciones.timer", "alarma,actualizaciones,", "dictado,actualizaciones,"):
            self.assertIn(cosa, montar)
        self.assertIn('"markai-llave-ia"', (RAIZ / "sistema/debian/marca-sistema.sh").read_text())
        apt = (RAIZ / "sistema/ubuntu/52markai-mozilla").read_text()
        self.assertIn("Unattended-Upgrade::Origins-Pattern", apt)
        self.assertIn('"site=packages.mozilla.org,a=mozilla";', apt)

    def test_iso_de_prueba_no_se_publica_por_error(self):
        """Una ISO con PRUEBA (SSH de pruebas, sudo sin contraseña) podía salir con el nombre de la buena. Ahora el
        nombre lo grita y la comprobación final borra la que no lo lleve."""
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn("MARCA_PRUEBA=PRUEBA-NO-PUBLICAR", iso)
        self.assertIn("config/includes.chroot/etc/markai/$MARCA_PRUEBA", iso)
        guardia = iso[iso.index('if [[ -e "$C/etc/sudoers.d/prueba"'):]
        self.assertIn('rm -f "$SALIDA"', guardia.split("\nfi\n", 1)[0])
        self.assertLess(iso.index('if [[ -e "$C/etc/sudoers.d/prueba"'), iso.index('echo "Comprobado: Markai OS'))
        bloque = iso[iso.index("MARCA_PRUEBA=PRUEBA-NO-PUBLICAR"):iso.index("TRABAJO=/srv/markai-iso-ubuntu")]
        for prueba, nombre, sale, codigo in (("llave.pub", "/x/markai-os-1-amd64.iso",
                                              "/x/markai-os-1-amd64-PRUEBA-NO-PUBLICAR.iso", 0),
                                             ("", "/x/markai-os-1-amd64.iso", "/x/markai-os-1-amd64.iso", 0),
                                             ("", "/x/markai-os-1-PRUEBA-NO-PUBLICAR.iso", None, 1)):
            r = subprocess.run(["bash", "-c", f'set -e\nSALIDA={nombre}\n{bloque}\necho "$SALIDA"'],
                               capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "PRUEBA": prueba})
            self.assertEqual(r.returncode, codigo, r.stderr)
            if sale:
                self.assertEqual(r.stdout.strip().splitlines()[-1], sale)


# ───────────────────────── la llave de reserva (JC 26/11) ─────────────────────────
RESERVA_REPO = RAIZ / "sistema" / "actualizacion" / "firma-reserva.pem"


def firmar_archivo(archivo, privada, fecha=123):
    """Firma `archivo` como hacer-actualizacion.sh (última línea «#FIRMA fecha=… sig=…»)."""
    import hashlib
    mensaje = archivo.with_suffix(".mensaje")
    mensaje.write_text(f"markai-actualizacion\nfecha={fecha}\nsha256={hashlib.sha256(archivo.read_bytes()).hexdigest()}\n")
    firma = archivo.with_suffix(".firma")
    subprocess.run(["bash", str(RAIZ / "sistema/actualizacion/firmar.sh"), str(mensaje), str(firma)], check=True,
                   capture_output=True, env={"PATH": CAMINO, "MARKAI_FIRMA_LLAVE": str(privada)})
    with archivo.open("a") as f:
        f.write(f"#FIRMA fecha={fecha} sig={base64.b64encode(firma.read_bytes()).decode()}\n")
    mensaje.unlink()
    firma.unlink()


@unittest.skipUnless(shutil.which("sha256sum", path=CAMINO) and openssl_ed25519(), "hace falta sha256sum y openssl con Ed25519")
class LlaveDeReserva(unittest.TestCase):
    """JC 26/11: dos llaves públicas en el sistema (la principal y la de reserva); vale la firma de cualquiera. Si se
    pierde la principal, una actualización firmada con la de reserva trae la principal nueva. Todo con llaves de usar y
    tirar en una carpeta temporal (nunca la de verdad)."""

    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-reserva-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.principal = llaves_de_prueba(self.d / "principal")
        self.reserva = llaves_de_prueba(self.d / "reserva")
        self.otra = llaves_de_prueba(self.d / "otra")
        self.nueva = llaves_de_prueba(self.d / "nueva")          # la principal nueva tras perder la vieja
        self.nueva_reserva = llaves_de_prueba(self.d / "nueva-reserva")
        self.sistema = self.d / "equipo"                         # hace de /usr/share/markai/firma
        self.sistema.mkdir()

    # ---------- markai-actualizar --comprobar ----------
    def comprobar(self, archivo, reserva):
        return subprocess.run(["bash", str(VERIFICADOR), "--comprobar", str(archivo)], capture_output=True,
                              env={"PATH": CAMINO, "MARKAI_FIRMA_PUBLICA": str(self.principal[1]),
                                   "MARKAI_FIRMA_RESERVA": str(reserva)}).returncode

    def test_vale_la_principal_o_la_de_reserva_y_otra_no(self):
        for nombre, privada, con_reserva, ausente in (
                ("firma con la principal", self.principal[0], 0, 0),
                ("firma con la de reserva", self.reserva[0], 0, 1),
                ("firma con otra", self.otra[0], 1, 1)):
            with self.subTest(nombre):
                archivo = self.d / "act.sh"
                archivo.write_text("#!/bin/bash\necho hola\nexit 0\n__CARGA__\nQUJD\n")
                firmar_archivo(archivo, privada)
                self.assertEqual(self.comprobar(archivo, self.reserva[1]) == 0, con_reserva == 0, "con las dos")
                self.assertEqual(self.comprobar(archivo, self.d / "no-existe.pem") == 0, ausente == 0,
                                 "sin reserva.pem: solo la principal, como antes")
                archivo.write_text(archivo.read_text().replace("echo hola", "echo malo"))
                self.assertNotEqual(self.comprobar(archivo, self.reserva[1]), 0, "cambiado, con ninguna")

    # ---------- la rotación, con el trozo de verdad de plantilla.sh ----------
    def actualizacion(self, privada, principal_nueva, reserva_nueva=None, fecha=123):
        """Un .sh como los de hacer-actualizacion.sh, con la comprobación de la firma y poner_las_llaves de
        plantilla.sh tal cual (solo cambia dónde están las llaves del equipo) y una carga con las llaves nuevas."""
        texto = PLANTILLA.read_text()
        bloque = texto[texto.index("FECHA_FIRMA=$(tail -n 1"):]
        bloque = bloque[:bloque.index("\nfi\n") + 4]
        self.assertIn('firma_de_markai "$0" "$FIRMA_PUBLICA" "$FIRMA_RESERVA"', bloque)
        carga = io.BytesIO()
        with tarfile.open(fileobj=carga, mode="w:gz") as tar:
            tar.add(principal_nueva, "carga/firma/actualizaciones.pem")
            if reserva_nueva:
                tar.add(reserva_nueva, "carga/firma/reserva.pem")
        archivo = self.d / "act.sh"
        archivo.write_text(
            "#!/bin/bash\nset -euo pipefail\n"
            f"FIRMA_PUBLICA='{self.sistema}/actualizaciones.pem'\nFIRMA_RESERVA='{self.sistema}/reserva.pem'\n"
            + funcion("comprobar_firma") + funcion("firma_de_markai") + funcion("poner_las_llaves") + bloque
            + "T=$(mktemp -d); trap 'rm -rf \"$T\"' EXIT\n"
            + "sed -n '/^__CARGA__$/,$p' \"$0\" | tail -n +2 | grep -v '^#FIRMA ' | base64 -d | tar -xz -C \"$T\"\n"
            + 'poner_las_llaves "$T/carga"\necho LLAVES-PUESTAS\nexit 0\n__CARGA__\n'
            + base64.b64encode(carga.getvalue()).decode() + "\n")
        firmar_archivo(archivo, privada, fecha)
        return archivo

    def poner(self, archivo):
        camino = CAMINO
        if subprocess.run(["install", "--version"], capture_output=True, env={"PATH": CAMINO}).returncode != 0:
            # el install del Mac (BSD) no tiene -D: lo justo del de GNU, como en Ubuntu
            (self.d / "bin").mkdir(exist_ok=True)
            shim = self.d / "bin" / "install"
            shim.write_text('#!/bin/bash\n[[ $# == 5 && $1 == -D && $2 == -m ]] || exit 2\n'
                            'mkdir -p "$(dirname "$5")" && cp "$4" "$5" && chmod "$3" "$5"\n')
            shim.chmod(0o755)
            camino = f"{self.d / 'bin'}:{CAMINO}"
        return subprocess.run(["bash", str(archivo)], capture_output=True, text=True, env={"PATH": camino})

    def equipo(self, principal, reserva=None):
        shutil.copy(principal, self.sistema / "actualizaciones.pem")
        if reserva:
            shutil.copy(reserva, self.sistema / "reserva.pem")

    def llaves_del_equipo(self):
        return tuple((self.sistema / n).read_text() if (self.sistema / n).exists() else None
                     for n in ("actualizaciones.pem", "reserva.pem"))

    def test_rotacion_con_la_de_reserva(self):
        """Se pierde la principal: una firmada con la de reserva trae la principal nueva (y una reserva nueva)."""
        self.equipo(self.principal[1], self.reserva[1])
        r = self.poner(self.actualizacion(self.reserva[0], self.nueva[1], self.nueva_reserva[1]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LLAVES-PUESTAS", r.stdout)
        self.assertEqual(self.llaves_del_equipo(), (self.nueva[1].read_text(), self.nueva_reserva[1].read_text()))
        # desde ahí: vale la nueva; la principal perdida y la reserva vieja ya no
        for privada, vale in ((self.nueva[0], True), (self.nueva_reserva[0], True), (self.principal[0], False),
                              (self.reserva[0], False)):
            with self.subTest(privada=privada.parent.name):
                r = self.poner(self.actualizacion(privada, self.otra[1], fecha=124))
                self.assertEqual(r.returncode == 0, vale, r.stdout + r.stderr)
                if vale:   # vuelve a dejar las de la rotación para el siguiente caso
                    self.equipo(self.nueva[1], self.nueva_reserva[1])
        self.assertEqual(self.llaves_del_equipo(), (self.nueva[1].read_text(), self.nueva_reserva[1].read_text()))

    def test_una_llave_desconocida_no_pone_llaves(self):
        """La rotación no abre agujeros: firmada por otra llave, no pasa de la comprobación y no toca ninguna."""
        self.equipo(self.principal[1], self.reserva[1])
        antes = self.llaves_del_equipo()
        r = self.poner(self.actualizacion(self.otra[0], self.otra[1], self.otra[1]))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no viene firmado por Markai Studio", r.stdout)
        self.assertNotIn("LLAVES-PUESTAS", r.stdout)
        self.assertEqual(self.llaves_del_equipo(), antes)
        # ni siquiera con un equipo que solo tiene la reserva (o solo la principal)
        for solo in ("actualizaciones.pem", "reserva.pem"):
            with self.subTest(solo_tiene=solo):
                self.equipo(self.principal[1], self.reserva[1])
                (self.sistema / ("reserva.pem" if solo == "actualizaciones.pem" else "actualizaciones.pem")).unlink()
                antes = self.llaves_del_equipo()
                self.assertNotEqual(self.poner(self.actualizacion(self.otra[0], self.otra[1], self.otra[1])).returncode, 0)
                self.assertEqual(self.llaves_del_equipo(), antes)

    def test_sin_reserva_solo_la_principal(self):
        self.equipo(self.principal[1])
        r = self.poner(self.actualizacion(self.reserva[0], self.otra[1]))
        self.assertNotEqual(r.returncode, 0, "sin reserva.pem en el equipo, la de reserva no vale")
        self.assertEqual(self.llaves_del_equipo(), (self.principal[1].read_text(), None))
        # la principal sí, y la carga sin reserva.pem no pone ninguna
        r = self.poner(self.actualizacion(self.principal[0], self.principal[1]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.llaves_del_equipo(), (self.principal[1].read_text(), None))
        # la primera que la trae, la pone
        r = self.poner(self.actualizacion(self.principal[0], self.principal[1], self.reserva[1]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.llaves_del_equipo(), (self.principal[1].read_text(), self.reserva[1].read_text()))

    def test_carga_sin_reserva_no_quita_la_que_hay(self):
        self.equipo(self.principal[1], self.reserva[1])
        r = self.poner(self.actualizacion(self.principal[0], self.principal[1]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.llaves_del_equipo(), (self.principal[1].read_text(), self.reserva[1].read_text()))

    def test_deshacer_no_toca_las_llaves(self):
        """Una rotación no se deshace: las llaves no están en lo que --deshacer devuelve ni quita."""
        texto = PLANTILLA.read_text()
        deshacer = texto[texto.index("if [[ ${1:-} == --deshacer ]]; then"):]
        deshacer = deshacer[:deshacer.index("\n  exit 0\nfi\n")]
        for cosa in ("FIRMA_PUBLICA", "FIRMA_RESERVA", "reserva.pem", "actualizaciones.pem", "poner_las_llaves"):
            self.assertNotIn(cosa, deshacer)
        self.assertFalse([p for p in rutas_sistema().split() if "markai/firma" in p])
        self.assertIn("una rotación no se deshace", deshacer)

    # ---------- en el Mac: firmar con la de reserva ----------
    @unittest.skipUnless(shutil.which("git"), "hace falta git")
    def test_hacer_actualizacion_con_la_de_reserva(self):
        """MARKAI_FIRMA_LLAVE=/Volumes/markai-reserva/reserva.key: la firma con la de reserva se comprueba con las dos."""
        import os
        entorno = {**os.environ, "PATH": CAMINO, "MARKAI_FIRMA_LLAVE": str(self.reserva[0]),
                   "MARKAI_FIRMA_PUBLICA": str(self.principal[1]), "MARKAI_FIRMA_RESERVA": str(self.reserva[1]),
                   "MARKAI_BINARIOS_X86": str(binarios_de_prueba(self.d))}
        r = subprocess.run(["bash", str(HACER), "prueba", str(self.d / "act.sh")], capture_output=True, text=True,
                           env=entorno)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.comprobar(self.d / "act.sh", self.reserva[1]), 0)
        self.assertNotEqual(self.comprobar(self.d / "act.sh", self.d / "no-existe.pem"), 0, "la principal sola, no")
        texto = (self.d / "act.sh").read_text().rsplit("#FIRMA ", 1)[0]
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(texto.split("\n__CARGA__\n", 1)[1])), mode="r:gz") as tar:
            nombres = set(tar.getnames())
        self.assertIn("carga/firma/actualizaciones.pem", nombres)
        self.assertEqual("carga/firma/reserva.pem" in nombres, RESERVA_REPO.exists(),
                         "la carga lleva la de reserva si está en el repositorio")
        # con otra llave, no sale
        r = subprocess.run(["bash", str(HACER), "prueba", str(self.d / "otra.sh")], capture_output=True, text=True,
                           env={**entorno, "MARKAI_FIRMA_LLAVE": str(self.otra[0])})
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.d / "otra.sh").exists())

    def test_firmar_acepta_la_ruta_de_la_memoria(self):
        texto = (RAIZ / "sistema/actualizacion/firmar.sh").read_text()
        self.assertIn("LLAVE_FIRMA=${MARKAI_FIRMA_LLAVE:-", texto)
        self.assertIn("/Volumes/markai-reserva/reserva.key", texto)


class LaIsoYLaReserva(unittest.TestCase):
    """hacer-iso-ubuntu.sh no deja salir la ISO de la beta sin la llave de reserva (salvo en modo PRUEBA)."""

    def correr(self, origen, prueba=""):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        bloque = iso[iso.index('RESERVA_PEM="$ORIGEN'):iso.index("# (hasta aquí, la llave de reserva)")]
        return subprocess.run(["bash", "-c", f"set -euo pipefail\nORIGEN='{origen}'\n{bloque}\necho SIGUE"],
                              capture_output=True, text=True, env={"PATH": CAMINO, "PRUEBA": prueba})

    @unittest.skipUnless(openssl_ed25519(), "hace falta openssl con Ed25519")
    def test_la_pide_salvo_en_prueba(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-iso-reserva-"))
        self.addCleanup(shutil.rmtree, d, True)
        a = d / "sistema/actualizacion"
        a.mkdir(parents=True)
        privada, publica = llaves_de_prueba(d / "llaves")
        _, otra = llaves_de_prueba(d / "otras")
        shutil.copy(publica, a / "firma-actualizaciones.pem")
        r = self.correr(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("falta la llave de reserva de las actualizaciones", r.stderr)
        self.assertIn("La ISO de la beta no sale sin ella", r.stderr)
        r = self.correr(d, prueba="llave.pub")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("solo vale para probar", r.stderr)
        for nombre, fuente, vale in (("la buena", otra, True), ("la misma que la principal", publica, False),
                                     ("la privada", privada, False)):
            with self.subTest(nombre):
                shutil.copy(fuente, a / "firma-reserva.pem")
                r = self.correr(d)
                self.assertEqual(r.returncode == 0, vale, r.stderr)

    def test_la_comprobacion_final_la_mira(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn('cmp -s "$C/usr/share/markai/firma/reserva.pem" "$RESERVA_PEM"', iso)
        self.assertIn("TODO (JC): falta sistema/actualizacion/firma-reserva.pem", iso)

    def test_la_beta_lleva_la_llave_de_reserva(self):
        """La ISO de la beta no se fabrica sin firma-reserva.pem. Mientras JC la genera, esto se salta CON AVISO."""
        if not RESERVA_REPO.exists():
            self.skipTest("TODO (JC): falta sistema/actualizacion/firma-reserva.pem (la pública de la llave de "
                          "reserva). Sin ella, hacer-iso-ubuntu.sh no fabrica la ISO de la beta")
        texto = RESERVA_REPO.read_text()
        self.assertTrue(texto.startswith("-----BEGIN PUBLIC KEY-----"))
        self.assertNotIn("PRIVATE KEY", texto)
        self.assertNotEqual(texto, (RAIZ / "sistema/actualizacion/firma-actualizaciones.pem").read_text(),
                            "la de reserva es otra llave")


class FormatosDelIdioma(unittest.TestCase):
    """JC 22/11 (Asus con teclado italiano): la fecha del bloqueo en italiano con el sistema en español."""
    GUION = RAIZ / "sistema/formatos-del-idioma.sh"

    def correr(self, texto, conf=None):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-loc-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "etc/default").mkdir(parents=True)
        (d / "etc/default/locale").write_text(texto)
        if conf is not None:
            (d / "etc/locale.conf").write_text(conf)
        r = subprocess.run(["bash", str(self.GUION), str(d)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return d

    def test_espanol_con_formatos_italianos(self):
        d = self.correr('LANG=es_CO.UTF-8\nLC_NUMERIC=it_IT.UTF-8\nLC_TIME="it_IT.UTF-8"\nLC_MONETARY=es_CO.UTF-8\n'
                        'LC_PAPER=C.UTF-8\nLC_NAME=en_US.UTF-8\n', conf="LANG=es_CO.UTF-8\nLC_TIME=it_IT.UTF-8\n")
        self.assertEqual((d / "etc/default/locale").read_text(),
                         "LANG=es_CO.UTF-8\nLC_NUMERIC=es_CO.UTF-8\nLC_TIME=es_CO.UTF-8\nLC_MONETARY=es_CO.UTF-8\n"
                         "LC_PAPER=C.UTF-8\nLC_NAME=es_CO.UTF-8\n")
        self.assertEqual((d / "etc/locale.conf").read_text(), "LANG=es_CO.UTF-8\nLC_TIME=es_CO.UTF-8\n")

    def test_solo_ese_caso(self):
        for texto in ("LANG=it_IT.UTF-8\nLC_TIME=it_IT.UTF-8\n",          # el sistema en italiano: es suyo
                      "LANG=en_US.UTF-8\nLC_TIME=es_CO.UTF-8\n",
                      "LANG=es_ES.UTF-8\nLC_TIME=es_CO.UTF-8\n",          # formatos de otro español: se respetan
                      "LANG=es_CO.UTF-8\n"):
            d = self.correr(texto)
            self.assertEqual((d / "etc/default/locale").read_text(), texto)

    def test_la_actualizacion_lo_pone(self):
        texto = PLANTILLA.read_text()
        self.assertIn('bash "$C/formatos-del-idioma.sh"', texto)
        self.assertLess(texto.index("locale-antes-$VERSION"), texto.index('bash "$C/formatos-del-idioma.sh"'),
                        "se guarda cómo estaba antes de tocarlo")
        self.assertIn("sistema/formatos-del-idioma.sh", HACER.read_text())

    def test_la_hora_sin_segundos(self):
        js = (RAIZ / "sistema/debian/tema/lnf/org.markai.os/contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
        self.assertIn('reloj.writeConfig("showSeconds", "0");', js)
        self.assertNotIn('"Never"', js)


class FotoAntesDeActualizar(unittest.TestCase):
    """JC 24/11: antes de poner los paquetes, la foto del sistema (para «vuelve como estaba antes de la actualización»),
    con el brazo nuevo de la carga; si no sale, se avisa y se sigue (la actualización ya guarda su copia)."""

    def test_la_foto_va_antes_de_tocar_nada(self):
        texto = PLANTILLA.read_text()
        foto = texto.index('python3 -I "$T/carga/brazo/sistema.py" foto markai')
        self.assertLess(texto.index("sha256sum --quiet --strict -c ../MANIFIESTO"), foto, "con la carga ya comprobada")
        self.assertLess(foto, texto.index("poner_los_paquetes || exit 1"))
        self.assertIn("|| echo \"Aviso: no pude guardar la foto del sistema", texto[foto:foto + 300])

    def test_el_aviso_de_la_copia_se_activa_y_se_quita(self):
        texto = PLANTILLA.read_text()
        self.assertIn("systemctl --global enable markai-copias.timer markai-copias.path", texto)
        nuevas = re.search(r'NUEVAS_UNIDADES="([^"]+)"', texto)[1].split()
        self.assertIn("markai-copias.timer", nuevas)
        self.assertIn("markai-copias.path", nuevas)
        self.assertIn('"$C"/sistema/{saludo,llavero,oido,resumen,alarma,actualizaciones,copias,novedades,rutina}', texto)
        montar = (RAIZ / "sistema" / "montar-sistema.sh").read_text()
        self.assertIn("markai-copias.timer markai-copias.path", montar)
        self.assertRegex(montar, r"v3/sistema/\{[a-z,]*copias[a-z,]*\}")

    def test_kdeconnect_no_arranca_solo(self):
        """Revisión 24/11: KDE Connect anunciaba el equipo y escuchaba en 1714-1764 en cualquier red al entrar. Su
        arranque automático y su activación por D-Bus quedan apartados con dpkg-divert (sobrevive a las actualizaciones
        del paquete: probado en la VM con un paquete que cambia el archivo) en la ISO y en la actualización; --deshacer
        lo devuelve solo si lo puso ella. Lo arranca celular.arrancar() cuando la persona lo pide."""
        plantilla = PLANTILLA.read_text()
        montar = (RAIZ / "sistema" / "montar-sistema.sh").read_text()
        rutas = ("/etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop",
                 "/usr/share/dbus-1/services/org.kde.kdeconnect.service")
        for texto in (plantilla, montar):
            self.assertIn(f"for f in {' '.join(rutas)}; do", texto)
            self.assertIn('apartar "$f" markai-apagado', texto)
            self.assertNotIn('--divert "$f.markai-', texto, "Asus 26/11: nunca al lado del original")
            self.assertIn("Hidden=true", texto)
        sobre = lambda t: t[t.index("<<'KDEC'"):t.index("\nKDEC\n")]   # noqa: E731
        self.assertEqual(sobre(plantilla), sobre(montar), "el mismo aviso en los dos sitios")
        # JC 30/11: clic derecho en una imagen -> «Poner como fondo de escritorio»
        fondo = (RAIZ / "v3" / "sistema" / "markai-fondo.desktop").read_text()
        for clave in ("Type=Service", "MimeType=image/jpeg;image/png;image/webp;image/avif;image/jxl;image/svg+xml;image/bmp;",
                      "Name=Set as desktop background", "Name[es]=Poner como fondo de escritorio", "Icon=preferences-desktop-wallpaper",
                      "Exec=plasma-apply-wallpaperimage %f"):
            self.assertIn(clave, fondo)
        self.assertIn('install -D -m 755 "$C/sistema/markai-fondo.desktop" /usr/share/kio/servicemenus/markai-fondo.desktop || return 1',
                      funcion("poner_lo_nuevo"))
        self.assertIn("usr/share/kio/servicemenus/markai-fondo.desktop", rutas_sistema().split())
        self.assertIn('install -D -m 755 "$ORIGEN/v3/sistema/markai-fondo.desktop" /usr/share/kio/servicemenus/markai-fondo.desktop', montar)
        deshacer = plantilla[plantilla.index("if [[ ${1:-} == --deshacer ]]"):plantilla.index("\nfi\n\ndice")]
        self.assertIn("kdeconnect-apagado-$VERSION.nueva", deshacer)
        self.assertIn('dpkg-divert --local --rename --remove "$f"', deshacer)
        poner = plantilla.index("apagar_kdeconnect ||")
        self.assertLess(plantilla.index('touch "/var/backups/markai/kdeconnect-apagado-$VERSION.nueva"'), poner)
        celular = (RAIZ / "v3" / "nucleo" / "celular.py").read_text()
        self.assertIn('DAEMON = "/usr/bin/kdeconnectd"', celular)

    def test_los_paquetes_en_la_lista_de_la_iso(self):
        iso = (RAIZ / "sistema" / "ubuntu" / "hacer-iso-ubuntu.sh").read_text()
        lista = iso[iso.index("\nhplip\n"):iso.index("\nunattended-upgrades\n")].split()
        self.assertIn("rsync", lista)
        self.assertIn("kdeconnect", lista)
        self.assertIn("syncthing", lista)   # JC 25/11: mis equipos

    def test_mis_equipos_y_los_botones_del_celular(self):
        """JC 25/11: Syncthing de cada persona sin activar (lo arranca el núcleo), sus lanzadores escondidos con
        dpkg-divert en la ISO y en la actualización (y --deshacer los devuelve si los escondió ella), y el script de
        los botones del celular en su sitio."""
        plantilla = PLANTILLA.read_text()
        montar = (RAIZ / "sistema" / "montar-sistema.sh").read_text()
        for texto in (plantilla, montar):
            self.assertIn("for f in /usr/share/applications/syncthing-start.desktop "
                          "/usr/share/applications/syncthing-ui.desktop; do", texto)
            self.assertIn('apartar "$f" markai-escondido', texto)
        self.assertNotIn("markai-equipos", re.search(r'UNIDADES="([^"]+)"', montar)[1], "no se activa")
        self.assertIn('install -m 644 "$ORIGEN/v3/sistema/markai-equipos.service" "$U/"', montar)
        self.assertIn('install -m 755 "$ORIGEN/v3/sistema/celular-boton" "$V3/sistema/"', montar)
        self.assertIn('install -m 755 "$C/sistema/celular-boton" "$V3/sistema/" || return 1', funcion("poner_lo_nuevo"))
        self.assertIn("usr/lib/systemd/user/markai-equipos.service", rutas_sistema().split())
        # JC 26/11: la guía de Markai también en los equipos ya instalados (y «deshacer» quita su lanzador e icono)
        self.assertIn('install -m 755 "$C/sistema/guia" "$V3/sistema/" || return 1', funcion("poner_lo_nuevo"))
        self.assertIn("/usr/share/applications/markai-guia.desktop || return 1", funcion("poner_lo_nuevo"))
        # JC 02/12: «Protector de pantalla» en Preferencias (install -D: uutils no crea la carpeta sin él)
        self.assertIn('install -m 755 "$C/sistema/protector" "$V3/sistema/" || return 1', funcion("poner_lo_nuevo"))
        self.assertIn('install -D -m 644 "$C/sistema/markai-protector.desktop" '
                      '/usr/share/plasma/systemsettings/externalmodules/markai-protector.desktop || return 1',
                      funcion("poner_lo_nuevo"))
        self.assertIn("usr/share/plasma/systemsettings/externalmodules/markai-protector.desktop", rutas_sistema().split())
        for ruta in ("usr/share/applications/markai-guia.desktop", "usr/share/icons/markai/apps/markai-guia.svg",
                     "usr/share/icons/markai/apps/markai-papelera.svg", "usr/share/icons/markai/apps/markai-papelera-llena.svg"):
            self.assertIn(ruta, rutas_sistema().split())
        deshacer = plantilla[plantilla.index("if [[ ${1:-} == --deshacer ]]"):plantilla.index("\nfi\n\ndice")]
        self.assertIn("syncthing-escondido-$VERSION.nueva", deshacer)
        self.assertLess(plantilla.index('touch "/var/backups/markai/syncthing-escondido-$VERSION.nueva"'),
                        plantilla.index("esconder_syncthing ||"))
        iso = (RAIZ / "sistema" / "ubuntu" / "hacer-iso-ubuntu.sh").read_text()
        self.assertIn("kdeconnect-cli syncthing; do", iso)
        self.assertIn('[ ! -e "$C/usr/share/applications/syncthing-ui.desktop" ]', iso)
        self.assertIn("Syncthing", (RAIZ / "CREDITOS.md").read_text())


DPKG_DIVERT_FALSO = r'''#!/usr/bin/env python3
"""dpkg-divert de mentira (lo que usa apartar()): la base de desvíos en $DESVIOS, una línea «original|apartado»."""
import os, shutil, sys
db = os.environ["DESVIOS"]
d = dict(l.rstrip("\n").split("|") for l in open(db)) if os.path.exists(db) else {}
a = sys.argv[1:]
def guardar():
    open(db, "w").write("".join(f"{k}|{v}\n" for k, v in d.items()))
if a[0] == "--truename":
    print(d.get(a[1], a[1])); sys.exit(0)
f = a[-1]
if "--add" in a:
    nuevo = a[a.index("--divert") + 1]
    if f in d:
        sys.exit(0 if d[f] == nuevo else 2)
    if "--rename" in a and os.path.exists(f):
        if os.path.exists(nuevo): sys.exit(2)
        shutil.move(f, nuevo)
    d[f] = nuevo; guardar(); sys.exit(0)
if "--remove" in a:
    if f not in d: sys.exit(0)
    if "--rename" in a and os.path.exists(d[f]):
        if os.path.exists(f): sys.exit(2)   # como dpkg: no pisa otro archivo
        shutil.move(d[f], f)
    del d[f]; guardar(); sys.exit(0)
sys.exit(3)
'''


class DesviosFueraDeLoQueSeLee(unittest.TestCase):
    """Asus 26/11: systemd lanzó «app-org.kde.kdeconnect.daemon.desktop.markai-apagado@autostart.service»: el
    generador de autostart también lee «*.desktop.markai-apagado». apartar() lleva lo apartado a
    /usr/share/markai/desviados, y mueve ahí lo que las versiones de antes dejaron al lado del original."""

    def apartar(self):
        texto = PLANTILLA.read_text()
        m = re.search(r"^DESVIADOS=/usr/share/markai/desviados\napartar\(\) \{.*?^\}\n", texto, re.S | re.M)
        self.assertIsNotNone(m)
        montar = (RAIZ / "sistema" / "montar-sistema.sh").read_text()
        self.assertIn(m.group(0), montar, "la misma función en la ISO y en la actualización")
        return m.group(0)

    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-desv-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        (self.d / "bin").mkdir()
        falso = self.d / "bin" / "dpkg-divert"
        falso.write_text(DPKG_DIVERT_FALSO)
        falso.chmod(0o755)
        (self.d / "autostart").mkdir()
        self.f = self.d / "autostart" / "org.kde.kdeconnect.daemon.desktop"
        self.desv = self.d / "desviados"
        self.apartado = self.desv / "org.kde.kdeconnect.daemon.desktop.markai-apagado"

    def correr(self, *ordenes):
        import os
        guion = "set -euo pipefail\n" + self.apartar() + f"DESVIADOS={self.desv}\n" + "\n".join(ordenes)
        entorno = {**os.environ, "PATH": f"{self.d / 'bin'}:{os.environ['PATH']}", "DESVIOS": str(self.d / "db")}
        r = subprocess.run(["bash", "-c", guion], env=entorno, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def db(self):
        return (self.d / "db").read_text()

    def test_nuevo_va_fuera_de_autostart(self):
        self.f.write_text("[Desktop Entry]\nExec=/usr/bin/kdeconnectd\n")
        self.correr(f'apartar "{self.f}" markai-apagado')
        self.assertEqual([p.name for p in (self.d / "autostart").iterdir()], [])
        self.assertIn("kdeconnectd", self.apartado.read_text())
        self.assertEqual(self.db(), f"{self.f}|{self.apartado}\n")
        self.correr(f'apartar "{self.f}" markai-apagado')   # otra vez: nada cambia
        self.assertEqual(self.db(), f"{self.f}|{self.apartado}\n")

    def test_el_desvio_de_antes_se_mueve_sin_que_vuelva_el_original(self):
        # como lo dejó la 2511: el original al lado (lo leía systemd) y el aviso Hidden=true en su sitio
        viejo = self.f.with_name(self.f.name + ".markai-apagado")
        viejo.write_text("[Desktop Entry]\nExec=/usr/bin/kdeconnectd\n")
        self.f.write_text("# Markai OS: KDE Connect solo arranca cuando la persona lo pide a Markai\nHidden=true\n")
        (self.d / "db").write_text(f"{self.f}|{viejo}\n")
        self.correr(f'apartar "{self.f}" markai-apagado')
        self.assertEqual([p.name for p in (self.d / "autostart").iterdir()], [self.f.name], "solo el aviso")
        self.assertIn("Hidden=true", self.f.read_text())
        self.assertIn("kdeconnectd", self.apartado.read_text())
        self.assertEqual(self.db(), f"{self.f}|{self.apartado}\n")
        # --deshacer (si lo puso esta actualización): quita el aviso y lo devuelve desde DESVIADOS
        self.correr(f'rm -f "{self.f}"', f'dpkg-divert --local --rename --remove "{self.f}"')
        self.assertIn("kdeconnectd", self.f.read_text())
        self.assertEqual(self.db(), "")

    def test_la_iso_lo_comprueba(self):
        iso = (RAIZ / "sistema" / "ubuntu" / "hacer-iso-ubuntu.sh").read_text()
        self.assertIn("-name '*.markai-*'", iso)
        self.assertIn('"$C/usr/share/markai/desviados/org.kde.kdeconnect.daemon.desktop.markai-apagado"', iso)


class DeshacerDeVerdad(unittest.TestCase):
    """Revisión 25/11: --deshacer para lo nuevo también en las sesiones abiertas y quita actualizaciones.conf si la puso
    esta actualización y nadie la cambió."""

    def correr(self, guion, d, camino=None):
        cabeza = (f'set -euo pipefail\nCONF_CANAL={d}/etc/actualizaciones.conf\nCONF_APUNTE={d}/apunte\n'
                  + re.search(r'^UNIDADES_DE_SESION="[^"]+"\n', PLANTILLA.read_text(), re.M).group(0)
                  + funcion("poner_conf_canal") + funcion("quitar_conf_canal") + funcion("parar_en_las_sesiones"))
        entorno = None
        if camino:
            import os
            entorno = dict(os.environ, PATH=f"{camino}:{os.environ['PATH']}")
        return subprocess.run(["bash", "-c", cabeza + guion], capture_output=True, text=True, env=entorno)

    def carpeta(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-conf-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "nueva.conf").write_text("URL_BASE=https://markai.ejemplo/act\n")
        return d

    def test_la_que_puso_se_quita(self):
        d = self.carpeta()
        r = self.correr(f'poner_conf_canal {d}/nueva.conf; [[ -f $CONF_CANAL ]]; quitar_conf_canal', d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((d / "etc/actualizaciones.conf").exists(), "no estaba: fuera")
        self.assertFalse(list(d.glob("apunte*")))

    def test_vuelve_la_de_fabrica(self):
        d = self.carpeta()
        (d / "etc").mkdir()
        (d / "etc/actualizaciones.conf").write_text("# de fábrica\nURL_BASE=[por decidir]\n")
        r = self.correr(f'poner_conf_canal {d}/nueva.conf; poner_conf_canal {d}/nueva.conf; quitar_conf_canal', d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((d / "etc/actualizaciones.conf").read_text(), "# de fábrica\nURL_BASE=[por decidir]\n",
                         "también si la actualización se puso dos veces")

    def test_la_cambiada_por_alguien_se_queda(self):
        d = self.carpeta()
        r = self.correr(f'poner_conf_canal {d}/nueva.conf; echo "URL_BASE=https://empresa/act" > $CONF_CANAL; '
                        'quitar_conf_canal', d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((d / "etc/actualizaciones.conf").read_text(), "URL_BASE=https://empresa/act\n")

    def test_la_de_una_empresa_ni_se_toca(self):
        d = self.carpeta()
        (d / "etc").mkdir()
        (d / "etc/actualizaciones.conf").write_text("URL_BASE=https://empresa/act\n")
        r = self.correr(f'poner_conf_canal {d}/nueva.conf; quitar_conf_canal', d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((d / "etc/actualizaciones.conf").read_text(), "URL_BASE=https://empresa/act\n")
        self.assertFalse(list(d.glob("apunte*")))

    def test_para_en_cada_sesion(self):
        d = self.carpeta()
        b = d / "bin"
        b.mkdir()
        (b / "loginctl").write_text("#!/bin/bash\nprintf '1000 ana\\n1001 luis\\n'\n")
        (b / "timeout").write_text('#!/bin/bash\nshift; "$@"\n')
        (b / "systemctl").write_text(f'#!/bin/bash\necho "$*" >> {d}/llamadas\n')
        for f in b.iterdir():
            f.chmod(0o755)
        r = self.correr("parar_en_las_sesiones", d, camino=b)
        self.assertEqual(r.returncode, 0, r.stderr)
        llamadas = (d / "llamadas").read_text().splitlines()
        for u in ("ana", "luis"):
            parar = next(x for x in llamadas if x.startswith(f"--user -M {u}@ stop "))
            for unidad in ("markai-novedades.timer", "markai-novedades.path", "markai-dictado-local.socket",
                           "markai-dictado-local.service"):
                self.assertIn(unidad, parar.split())
            self.assertIn(f"--user -M {u}@ daemon-reload", llamadas)

    def test_reabre_la_puerta_sin_archivo(self):
        """Asus 30/11: la puerta de la voz «activa» sin su archivo: con su servicio parado, se abre otra vez. Si el
        archivo está, no se toca nada (ni se corta lo que está diciendo)."""
        import socket
        d = self.carpeta()
        b = d / "bin"
        b.mkdir()
        (b / "id").write_text("#!/bin/bash\necho 1000\n")
        (b / "timeout").write_text('#!/bin/bash\nshift; "$@"\n')
        (b / "systemctl").write_text(f'#!/bin/bash\necho "$*" >> {d}/llamadas\n')
        for f in b.iterdir():
            f.chmod(0o755)
        guion = f"set -euo pipefail\n{funcion('reabrir_puerta')}reabrir_puerta ana voz-local\n"
        entorno = {"PATH": f"{b}:/usr/bin:/bin", "MARKAI_RUN_USER": str(d / "run")}
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True, env=entorno)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((d / "llamadas").read_text().splitlines(),
                         ["--user -M ana@ stop markai-voz-local.service", "--user -M ana@ restart markai-voz-local.socket"])
        (d / "llamadas").unlink()
        carpeta = pathlib.Path(tempfile.mkdtemp(prefix="mr-", dir="/tmp"))   # rutas de socket cortas
        self.addCleanup(shutil.rmtree, carpeta, True)
        (carpeta / "1000/markai").mkdir(parents=True)
        s = socket.socket(socket.AF_UNIX)
        s.bind(str(carpeta / "1000/markai/voz-local.sock"))
        self.addCleanup(s.close)
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True,
                           env={**entorno, "MARKAI_RUN_USER": str(carpeta)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((d / "llamadas").exists(), "con su archivo, nada")
        texto = PLANTILLA.read_text()
        for n in ("voz-local", "dictado-local"):
            self.assertIn(f'reabrir_puerta "$u" {n}', texto)

    def test_deshacer_las_usa(self):
        texto = PLANTILLA.read_text()
        deshacer = texto[texto.index("if [[ ${1:-} == --deshacer ]]"):texto.index("\nfi\n\ndice")]
        copia = deshacer.index("if ! volver_a_la_copia")
        self.assertLess(copia, deshacer.index("parar_en_las_sesiones"))
        self.assertLess(copia, deshacer.index("quitar_conf_canal"))
        self.assertIn('poner_conf_canal "$C/firma/actualizaciones.conf"', texto)
        # lo que se arranca en las sesiones al poner, se para al deshacer
        arranca = set(re.findall(r'systemctl --user -M "\$u@" start ([^2]+?) 2>', texto))
        unidades = re.search(r'^UNIDADES_DE_SESION="([^"]+)"', texto, re.M).group(1).split()
        for grupo in arranca:
            for u in grupo.split():
                self.assertIn(u, unidades)


class DeshacerCadaPersona(unittest.TestCase):
    """Revisión 26/11: el --deshacer recorre cada persona de verdad (getent passwd, uid ≥ 1000 con su casa; no solo
    /home/*), devuelve su vidrio sin la marca de «no quiere vidrio» y desactiva sus rutinas programadas."""

    def bucle(self):
        texto = PLANTILLA.read_text()
        a = texto.index("  while IFS=: read -r u _ uid _ _ h _; do")
        b = texto.index("  done < <(getent passwd)\n", a) + len("  done < <(getent passwd)\n")
        return texto[a:b]

    def test_personas_vidrio_y_rutinas(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-act-personas-"))
        self.addCleanup(shutil.rmtree, d, True)
        b = d / "bin"
        b.mkdir()
        ana, srv, sin_casa = d / "casas/ana", d / "srv/luis", d / "no-esta"
        for h in (ana, srv):
            (h / ".config/markai-vidrio-antes").mkdir(parents=True)
            u = h / ".config/systemd/user"
            (u / "timers.target.wants").mkdir(parents=True)
            (u / "markai-rutina-0123456789.timer").write_text("[Timer]\n")
            (u / "timers.target.wants/markai-rutina-0123456789.timer").symlink_to(u / "markai-rutina-0123456789.timer")
        sistema = d / "var/sistema"
        (sistema / ".config/markai-vidrio-antes").mkdir(parents=True)
        (b / "getent").write_text(f"#!/bin/bash\ncat <<'X'\nroot:x:0:0:root:/root:/bin/bash\n"
                                  f"syslog:x:104:110::{sistema}:/usr/sbin/nologin\nana:x:1000:1000:Ana:{ana}:/bin/bash\n"
                                  f"luis:x:1001:1001:Luis:{srv}:/bin/bash\nfantasma:x:1002:1002::{sin_casa}:/bin/bash\n"
                                  f"nobody:x:65534:65534::{sistema}:/usr/sbin/nologin\nX\n")
        for orden in ("runuser", "systemctl"):
            (b / orden).write_text(f'#!/bin/bash\necho "{orden} $*" >> {d}/llamadas\n')
        (b / "timeout").write_text('#!/bin/bash\nshift\nexec "$@"\n')
        efectos = d / "efectos"
        efectos.write_text("#!/bin/bash\n")
        for f in [*b.iterdir(), efectos]:
            f.chmod(0o755)
        guion = self.bucle().replace("/usr/lib/markai/efectos", str(efectos))
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True,
                           env={"PATH": f"{b}:/usr/bin:/bin"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        llamadas = (d / "llamadas").read_text().splitlines()
        vidrio = [x for x in llamadas if x.startswith("runuser")]
        self.assertEqual(len(vidrio), 2, llamadas)
        self.assertIn(f"runuser -u luis -- env HOME={srv}", "\n".join(vidrio), "también fuera de /home")
        self.assertTrue(all("--deshacer-vidrio --sin-marca" in x for x in vidrio))
        self.assertFalse([x for x in llamadas if "syslog" in x or "nobody" in x or "fantasma" in x])
        for u, h in (("ana", ana), ("luis", srv)):
            self.assertIn(f"systemctl --user -M {u}@ disable --now markai-rutina-0123456789.timer", llamadas)
            self.assertFalse((h / ".config/systemd/user/timers.target.wants/markai-rutina-0123456789.timer").is_symlink(),
                             "sin sesión abierta, desactivada igual")
            self.assertTrue((h / ".config/systemd/user/markai-rutina-0123456789.timer").exists(), "la rutina se queda")

    def test_va_antes_de_volver_a_la_copia_y_el_aviso_final(self):
        texto = PLANTILLA.read_text()
        deshacer = texto[texto.index("if [[ ${1:-} == --deshacer ]]"):texto.index("\nfi\n\ndice")]
        self.assertLess(deshacer.index("done < <(getent passwd)"), deshacer.index("if ! volver_a_la_copia"))
        self.assertNotIn("/home/*/.config/markai-vidrio-antes", texto)
        final = texto[texto.index("Nuevo: Mis equipos"):]
        self.assertIn("La bienvenida, el vidrio de las ventanas y el nuevo arranque del celular se ven al volver a "
                      "entrar o al reiniciar", final)



# ───────────────────────── revisión 29/11: la actualización deja la beta como una instalación nueva ─────────────────────────
class LaBetaComoNueva(unittest.TestCase):
    """La actualización va sobre la beta «2611b» (afdc93e) y la deja como una instalación nueva de HEAD (salvo el
    instalador y el arranque): la acción de polkit de la terminal, el dictado con -s -E, los paquetes de la ISO, las
    plantillas de python-apt, los lanzadores e iconos y los programas compilados de la barra y del dock."""

    def setUp(self):
        self.plantilla = PLANTILLA.read_text()
        self.hacer = HACER.read_text()
        self.poner = funcion("poner_lo_nuevo")
        self.rutas = rutas_sistema().split()

    def test_la_accion_de_polkit_de_la_terminal(self):
        politica = (RAIZ / "v3/brazo/instalar/org.markai.brazo.policy").read_text()
        self.assertIn('<action id="org.markai.brazo.terminal">', politica)
        self.assertNotIn("APAGADO", politica, "el comentario dice cómo está de verdad")
        self.assertIn("TERMINAL_ROOT_CON_CONTRASENA = True", (RAIZ / "v3/brazo/verbos.py").read_text())
        self.assertIn('cp "$T/v3/brazo/instalar/org.markai.brazo.policy" "$C/brazo/"', self.hacer)
        self.assertIn('install -D -m 644 "$C/brazo/org.markai.brazo.policy" '
                      '/usr/share/polkit-1/actions/org.markai.brazo.policy || return 1', self.poner)
        self.assertIn("usr/share/polkit-1/actions/org.markai.brazo.policy", self.rutas)

    def test_el_dictado_con_s_e(self):
        unidad = (RAIZ / "v3/sistema/markai-dictado.service").read_text()
        self.assertIn("ExecStart=/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/oido", unidad)
        self.assertIn("Restart=always", unidad)
        self.assertIn('cp "$T/v3/sistema/markai-dictado.service" "$C/usuario/"', self.hacer)
        self.assertIn('install -m 644 "$C"/usuario/markai-* /usr/lib/systemd/user/', self.poner)
        self.assertIn("usr/lib/systemd/user/markai-dictado.service", self.rutas)
        self.assertIn('try-restart markai-dictado.service', self.plantilla)

    def test_los_paquetes_salen_de_toda_la_lista_de_la_iso(self):
        self.assertNotIn("/^hplip$/,/^unattended-upgrades$/", self.hacer, "nada de un trozo de la lista")
        self.assertIn("grep -Ev '^(calamares.*|live-.*)$'", self.hacer)
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        lista = iso.split("<<'PAQ'\n", 1)[1].split("\nPAQ\n", 1)[0].split()
        for p in ("curl", "python3-pip", "pipx", "software-properties-common"):
            self.assertIn(p, lista)
            self.assertIn(f" {p} ", self.hacer.split("for p in kde-plasma-desktop", 1)[1].split("; do", 1)[0] + " ")

    def test_las_plantillas_de_python_apt(self):
        for enlace in ("/usr/share/python-apt/templates/markai.info", "/usr/share/python-apt/templates/markai.mirrors",
                       "/usr/share/distro-info/markai.csv"):
            self.assertIn(enlace, self.poner)
            self.assertIn(enlace.lstrip("/"), self.rutas)
            self.assertIn(enlace, (RAIZ / "sistema/debian/marca-sistema.sh").read_text(), "igual que la ISO")
        bloque = self.poner.split("BASE_ID=", 1)[1].split("\n  fi\n", 1)[0]
        self.assertIn("if [[ -n $BASE_ID && -e /usr/share/python-apt/templates/$BASE_ID.info ]]; then", bloque)
        self.assertIn("Aviso: no pude poner la plantilla", bloque)
        self.assertNotIn("return 1", bloque, "si falla, se avisa y se sigue")
        # el BASE_ID sale igual que en la ISO
        os_release = 'ID=markai\nID_LIKE="ubuntu debian"\n'
        sed = re.search(r"BASE_ID=\$\(sed -n '([^']+)'", self.poner).group(1)
        r = subprocess.run(["sed", "-n", sed], input=os_release, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "ubuntu")

    def test_los_lanzadores_y_los_iconos(self):
        for f in ("markai-cara.desktop", "markai-agente.desktop"):
            self.assertIn("StartupNotify=false", (RAIZ / "v3/sistema" / f).read_text())
        self.assertIn('cp "$T/v3/sistema/markai-cara.desktop" "$T/v3/sistema/markai-agente.desktop" "$C/sistema/"',
                      self.hacer)
        self.assertIn('install -m 644 "$C/sistema/markai-cara.desktop" /usr/share/applications/markai.desktop',
                      self.poner)
        self.assertIn('install -m 644 "$C/sistema/markai-agente.desktop" '
                      '/usr/share/applications/markai-agente.desktop', self.poner)
        for r in ("usr/share/applications/markai.desktop", "usr/share/applications/markai-agente.desktop"):
            self.assertIn(r, self.rutas)
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        self.assertIn('markai-cara.desktop" /usr/share/applications/markai.desktop', montar, "el mismo sitio que la ISO")
        self.assertIn("gtk-update-icon-cache -q /usr/share/icons/markai", self.poner)

    def test_los_programas_compilados(self):
        for cual in ("cara", "dock"):
            self.assertIn(f'cp "$(binario {cual})" "$C/bin/markai-{cual}"', self.hacer)
            self.assertIn(f'install -m 755 "$C/bin/markai-{cual}" "$V3/{cual}/markai-{cual}" || return 1', self.poner)
            self.assertIn(f"usr/lib/markai/v3/{cual}/markai-{cual}", self.rutas)
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        self.assertIn('install -m 755 "$ORIGEN/v3/cara/markai-cara" "$V3/cara/"', montar, "donde los pone la ISO")
        self.assertIn('"$V3/dock/markai-dock"', montar)
        self.assertNotIn("el programa compilado no cambia", self.plantilla)
        self.assertIn("try-restart markai-cara.service markai-dock.service", self.plantilla)
        self.assertIn("binarios-x86", self.hacer)
        self.assertIn("MARKAI_BINARIOS_X86", self.hacer)
        self.assertIn("sistema/actualizacion/binarios-x86/", (RAIZ / ".gitignore").read_text().split())
        self.assertIn("git -C \"$R\" diff --quiet \"$ORIGEN_BIN\" HEAD -- v3/cara/main.cpp v3/dock/main.cpp",
                      self.hacer)

    def test_la_terminal_solo_del_administrador(self):
        guion = (RAIZ / "sistema/terminal-solo-admin.sh").read_text()
        for cosa in ("dpkg-statoverride", "GRUPO=sudo", "/usr/bin/konsole", "konsolepart.so", "krunner_shell.so",
                     "apuntar \"$f\" 0750", "apuntar \"$f\" 0640"):
            self.assertIn(cosa, guion)
        self.assertIn("sistema/terminal-solo-admin.sh", self.hacer)
        self.assertIn('cp "$T/sistema/terminal-solo-admin.sh" "$C/"', self.hacer)
        self.assertIn('bash "$C/terminal-solo-admin.sh"', self.plantilla)
        deshacer = self.plantilla.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0]
        self.assertNotIn("statoverride", deshacer, "es de seguridad: --deshacer no lo quita")
        self.assertIn('bash "$ORIGEN/sistema/terminal-solo-admin.sh"', (RAIZ / "sistema/montar-sistema.sh").read_text())
        self.assertIn("root sudo 0*750 /usr/bin/konsole", (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text())
        r = subprocess.run(["bash", "-n", str(RAIZ / "sistema/terminal-solo-admin.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


@unittest.skipUnless(shutil.which("git") and shutil.which("sha256sum", path=CAMINO) and openssl_ed25519(),
                     "hace falta git, sha256sum y openssl con Ed25519")
class ReproductorPortapapelesFondoYReloj(unittest.TestCase):
    """JC 30/11: Haruna en la ISO y en la actualización (opcional si no hay internet) como reproductor por defecto, Klipper
    sin historial en el disco, el reloj de la entrada en 12 horas y el fondo que cambia solo con el aspecto."""

    def setUp(self):
        self.plantilla = PLANTILLA.read_text()
        self.hacer = HACER.read_text()
        self.rutas = rutas_sistema().split()
        self.poner = funcion("poner_lo_nuevo")
        self.iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()

    def test_haruna_en_la_iso_y_en_la_actualizacion_como_opcional(self):
        lista = self.iso.split("<<'PAQ'\n", 1)[1].split("\nPAQ\n", 1)[0].split()
        self.assertIn("haruna", lista)
        self.assertRegex(self.plantilla, r'(?m)^OPCIONALES="[^"]*\bharuna\b[^"]*"')
        main = (RAIZ / "sistema/debian/calamares/modulos/markai/main.py").read_text()
        self.assertNotIn('"vlc"', main, "un solo reproductor: el del sistema")

    def test_los_tipos_de_audio_y_video_van_a_haruna(self):
        mime = (RAIZ / "sistema/xdg/mimeapps.list").read_text()
        self.assertIn("[Default Applications]", mime)
        for tipo in ("audio/mpeg", "audio/ogg", "audio/opus", "audio/x-opus+ogg", "video/mp4", "video/x-matroska", "video/webm"):
            self.assertIn(f"{tipo}=org.kde.haruna.desktop", mime)
        for linea in mime.splitlines():
            if "=" in linea and not linea.startswith("#"):
                self.assertTrue(linea.split("/", 1)[0] in ("audio", "video", "application", "image"), linea)
                self.assertTrue(linea.endswith(("=org.kde.haruna.desktop", "=libreoffice-impress.desktop", "=org.kde.gwenview.desktop")), linea)
        # las fotos con el visor: «Poner como fondo» (markai-fondo.desktop) nunca abre una foto con doble clic
        self.assertIn("image/jpeg=org.kde.gwenview.desktop", mime)
        self.assertNotIn("markai-fondo", mime)

    def test_klipper_no_guarda_el_historial(self):
        klipper = (RAIZ / "sistema/xdg/klipperrc").read_text()
        self.assertIn("[General]", klipper)
        self.assertIn("KeepClipboardContents=false", klipper)

    def test_se_monta_en_la_iso_y_va_en_la_actualizacion_con_deshacer(self):
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        for f in ("klipperrc", "mimeapps.list"):
            self.assertIn(f'install -D -m 644 "$ORIGEN/sistema/xdg/{f}" /etc/xdg/{f}', montar)
            self.assertIn(f'install -D -m 644 "$C/xdg/{f}" /etc/xdg/{f} || return 1', self.poner)
            self.assertIn(f"etc/xdg/{f}", self.rutas, "RUTAS_SISTEMA: --deshacer lo quita o lo devuelve")
        self.assertIn("sistema/xdg", self.hacer)
        self.assertIn("cp \"$T\"/sistema/xdg/{klipperrc,mimeapps.list,", self.hacer)

    def test_el_reloj_de_la_entrada_en_12_horas(self):
        qml = (RAIZ / "sistema/debian/tema/sddm/markai/Main.qml").read_text()
        self.assertIn('"h:mm ap"', qml)
        self.assertNotIn('"HH:mm"', qml)
        barra = (RAIZ / "sistema/debian/tema/lnf/org.markai.os/contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
        self.assertIn('use24hFormat", "0"', barra, "la barra también va en 12 horas")
        self.assertIn('usr/share/sddm/themes/markai/Main.qml', self.rutas)
        self.assertIn('"$C/tema/sddm-Main.qml" /usr/share/sddm/themes/markai/Main.qml', self.poner)
        self.assertIn('cp "$T/sistema/debian/tema/sddm/markai/Main.qml" "$C/tema/sddm-Main.qml"', self.hacer)

    def test_el_fondo_claro_y_el_oscuro_en_el_paquete(self):
        tema = (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text()
        claro = re.search(r"(?m)^FONDO_CLARO=([a-z]+)$", tema).group(1)
        self.assertEqual(claro, "dunafria", "JC 30/11 eligió «Duna fría»")
        self.assertIn('fondo Markai "Markai" contraluz "$FONDO_CLARO"', tema)
        self.assertIn('"KPackageStructure": "Wallpaper/Images"', tema, "sin esto Plasma 6 no lista el fondo")
        self.assertIn('"KPackageStructure": "Wallpaper/Images"', self.poner)
        self.assertIn("usr/share/wallpapers/Markai-Pulso", self.rutas)
        self.assertIn('oscuro="images_dark"', tema)
        kit = RAIZ / "sistema/debian/tema/kit/fondos"
        for tam in ("1920x1080", "1920x1200", "2560x1600", "3840x2160"):
            self.assertTrue((kit / f"markai-os_contraluz_{tam}.jpg").is_file())
            self.assertTrue((kit / f"markai-os_{claro}_{tam}.jpg").is_file(), f"falta el fondo claro «{claro}»")
        self.assertIn("usr/share/wallpapers/Markai", self.rutas)
        self.assertIn("images_dark", self.poner)
        self.assertIn('cp -r "$C/fondo/images" "$C/fondo/images_dark" /usr/share/wallpapers/Markai/contents/', self.poner)
        self.assertIn("fondo/images,fondo/images_dark", self.hacer)

    def test_el_fondo_oscuro_es_oscuro_y_el_claro_claro_si_hay_pillow(self):
        try:
            from PIL import Image, ImageStat
        except ImportError:
            self.skipTest("sin Pillow")
        tema = (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text()
        claro = re.search(r"(?m)^FONDO_CLARO=([a-z]+)$", tema).group(1)
        kit = RAIZ / "sistema/debian/tema/kit/fondos"
        brillo = lambda n: ImageStat.Stat(Image.open(kit / f"markai-os_{n}_1920x1080.jpg").convert("L")).mean[0]
        self.assertLess(brillo("contraluz"), 80)
        self.assertGreater(brillo(claro), 150, "la imagen de images/ tiene que ser clara")

    def test_la_orden_de_montar_el_fondo_de_verdad(self):
        """Corre la función fondo() de crear-tema.sh con un kit falso y mira qué queda en el paquete."""
        tema = (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text()
        m = re.search(r"^fondo\(\) \{.*?^\}\n", tema, re.S | re.M)
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-fondo-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "fondos").mkdir()
        for n in ("contraluz", "duna"):
            for tam in ("1920x1080", "1920x1200", "2560x1600", "3840x2160"):
                (d / "fondos" / f"markai-os_{n}_{tam}.jpg").write_text(n)
        funcion_fondo = m.group(0).replace("/usr/share/wallpapers", str(d / "wp"))
        r = subprocess.run(["bash", "-c", f'set -e\nK={d}\n{funcion_fondo}fondo Markai Contraluz contraluz duna\n'
                            f'fondo Otro Otro duna\n'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((d / "wp/Markai/contents/images/1920x1080.jpg").read_text(), "duna")
        self.assertEqual((d / "wp/Markai/contents/images_dark/1920x1080.jpg").read_text(), "contraluz")
        self.assertEqual((d / "wp/Otro/contents/images/3840x2160.jpg").read_text(), "duna")
        self.assertFalse((d / "wp/Otro/contents/images_dark").exists(), "los demás fondos no cambian")


class BinariosComprobados(unittest.TestCase):
    """hacer-actualizacion.sh solo mete programas compilados que son ELF x86-64, con su sha256 y del mismo main.cpp que
    el commit que se empaqueta; si no, para con un mensaje claro y no sale ningún archivo. Con programas de mentira (solo
    la cabecera) y llaves de usar y tirar."""

    def setUp(self):
        import os
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-bin-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        privada, publica = llaves_de_prueba(self.d / "llaves")
        self.entorno = {**os.environ, "PATH": CAMINO, "MARKAI_FIRMA_LLAVE": str(privada),
                        "MARKAI_FIRMA_PUBLICA": str(publica)}

    def hacer(self, binarios, nombre="act.sh"):
        r = subprocess.run(["bash", str(HACER), "prueba", str(self.d / nombre)], capture_output=True, text=True,
                           env={**self.entorno, "MARKAI_BINARIOS_X86": str(binarios)})
        return r

    def test_lo_que_no_vale(self):
        viejo = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "afdc93e"], capture_output=True, text=True)
        casos = [("sin carpeta", self.d / "no-existe", "falta el programa compilado"),
                 ("no es ELF", binarios_de_prueba(self.d / "a", cara=b"#!/bin/sh\necho hola\n" + bytes(40)),
                  "no es un programa ELF para x86-64"),
                 ("ELF de ARM", binarios_de_prueba(self.d / "b", dock=elf(0xB7) + b"dock"),
                  "no es un programa ELF para x86-64"),
                 ("sha256 que no cuadra", binarios_de_prueba(self.d / "c", sumas={"cara": "0" * 64, "dock": "1" * 64}),
                  "no tiene el sha256"),
                 ("commit que no existe", binarios_de_prueba(self.d / "d", commit="deadbeefdeadbeef"),
                  "no está en este repositorio")]
        if viejo.returncode == 0:   # la beta: su main.cpp no es el de ahora
            casos.append(("main.cpp de otro commit", binarios_de_prueba(self.d / "e", commit=viejo.stdout.strip()),
                          "vuelve a compilarlos"))
        sin_fuente = binarios_de_prueba(self.d / "f")
        (sin_fuente / "FUENTE.txt").unlink()
        casos.append(("sin FUENTE.txt", sin_fuente, "falta FUENTE.txt"))
        for i, (que, carpeta, mensaje) in enumerate(casos):
            r = self.hacer(carpeta, f"malo{i}.sh")
            self.assertNotEqual(r.returncode, 0, que)
            self.assertIn(mensaje, r.stderr, que)
            self.assertFalse((self.d / f"malo{i}.sh").exists(), que)

    def test_lo_que_vale_va_en_la_carga(self):
        b = binarios_de_prueba(self.d)
        r = self.hacer(b)
        self.assertEqual(r.returncode, 0, r.stderr)
        texto = (self.d / "act.sh").read_text().rsplit("#FIRMA ", 1)[0]
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(texto.split("\n__CARGA__\n", 1)[1])), mode="r:gz") as tar:
            for cual in ("cara", "dock"):
                self.assertEqual(tar.extractfile(f"carga/bin/markai-{cual}").read(), (b / cual).read_bytes())

    def test_los_de_verdad(self):
        """Los que compiló el Mac para la beta (sistema/actualizacion/binarios-x86, fuera de git), si ya están."""
        b = RAIZ / "sistema/actualizacion/binarios-x86"
        if not b.is_dir():
            self.skipTest(f"aún no hay programas compilados en {b} (otro paso los compila para x86-64)")
        r = self.hacer(b, "de-verdad.sh")
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
