# SPDX-License-Identifier: GPL-3.0-or-later
"""comprobar-iso-limpia.sh · la comprobación antes de publicar la ISO (python3 v3/sistema/prueba_iso_limpia.py).

Con una «ISO» de juguete: una carpeta con su contenido, la misma con el sistema en un squashfs de verdad (hecho aquí
mismo, en Python, y con mksquashfs si lo hay) y, si hay con qué (hdiutil en el Mac, xorriso o genisoimage en Linux),
una ISO 9660 de verdad. Limpia pasa; con cada suciedad, falla y dice cuál.
"""
import hashlib
import importlib.util
import os
import pathlib
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ORIGEN = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ORIGEN / "sistema/ubuntu/comprobar-iso-limpia.sh"
_spec = importlib.util.spec_from_file_location("leer_iso", ORIGEN / "sistema/ubuntu/leer_iso.py")
leer_iso = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(leer_iso)

USUARIO = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
CORREO = subprocess.run(["git", "-C", str(ORIGEN), "config", "user.email"], capture_output=True, text=True).stdout.strip()


# ───────────────────────── un squashfs 4.0 mínimo (gzip, sin fragmentos) ─────────────────────────

class _Meta:
    """Tabla de metadatos: bloques de 8 KiB, comprimidos si así ocupan menos."""
    def __init__(self):
        self.hecho, self.actual = bytearray(), bytearray()

    def pos(self):
        return len(self.hecho), len(self.actual)

    def poner(self, datos):
        self.actual += datos
        while len(self.actual) >= 8192:
            self._cerrar(bytes(self.actual[:8192]))
            del self.actual[:8192]

    def _cerrar(self, bloque):
        c = zlib.compress(bloque)
        self.hecho += struct.pack("<H", len(c)) + c if len(c) < len(bloque) \
            else struct.pack("<H", len(bloque) | 0x8000) + bloque

    def fin(self):
        if self.actual:
            self._cerrar(bytes(self.actual))
            self.actual = bytearray()
        return bytes(self.hecho)


def hacer_squashfs(arbol, salida, bloque=131072):
    datos = bytearray(96)
    inodos, dirs = _Meta(), _Meta()
    numero = [0]

    def cabecera(tipo, modo):
        numero[0] += 1
        return struct.pack("<HHHHII", tipo, modo & 0o7777, 0, 0, 0, numero[0]), numero[0]

    def nodo(ruta):
        st = os.lstat(ruta)
        if stat.S_ISLNK(st.st_mode):
            destino = os.readlink(ruta).encode()
            cab, n = cabecera(3, st.st_mode)
            cuerpo, tipo = struct.pack("<II", 1, len(destino)) + destino, 3
        elif stat.S_ISREG(st.st_mode):
            contenido = pathlib.Path(ruta).read_bytes()
            inicio, tams = len(datos), []
            for i in range(0, len(contenido), bloque):
                trozo = contenido[i:i + bloque]
                c = zlib.compress(trozo)
                if len(c) < len(trozo):
                    datos.extend(c); tams.append(len(c))
                else:
                    datos.extend(trozo); tams.append(len(trozo) | 0x1000000)
            cab, n = cabecera(2, st.st_mode)
            cuerpo = struct.pack("<IIII", inicio, 0xFFFFFFFF, 0, len(contenido)) + struct.pack(f"<{len(tams)}I", *tams)
            tipo = 2
        else:
            hijos = [(h.encode(), nodo(os.path.join(ruta, h))) for h in sorted(os.listdir(ruta))]
            listado = bytearray()
            for nombre, (ref, tipo_h, n_h) in hijos:   # una cabecera por entrada: válido y sencillo
                listado += struct.pack("<III", 0, ref >> 16, n_h)
                listado += struct.pack("<HhHH", ref & 0xFFFF, 0, tipo_h, len(nombre) - 1) + nombre
            b, o = dirs.pos()
            dirs.poner(bytes(listado))
            cab, n = cabecera(1, st.st_mode)
            cuerpo, tipo = struct.pack("<IIHHI", b, 2 + len(hijos), len(listado) + 3, o, 0), 1
        b, o = inodos.pos()
        inodos.poner(cab + cuerpo)
        return (b << 16) | o, tipo, n

    raiz, _, _ = nodo(str(arbol))
    t_inodos = len(datos)
    datos += inodos.fin()
    t_dirs = len(datos)
    datos += dirs.fin()
    ids = len(datos)
    datos += struct.pack("<H", 4 | 0x8000) + struct.pack("<I", 0)
    t_ids = len(datos)
    datos += struct.pack("<Q", ids)
    nada = 0xFFFFFFFFFFFFFFFF
    datos[:96] = struct.pack("<IIIIIHHHHHHQQQQQQQQ", 0x73717368, numero[0], 0, bloque, 0, 1, bloque.bit_length() - 1,
                             0x10, 1, 4, 0, raiz, len(datos), t_ids, nada, t_inodos, t_dirs, nada, nada)
    pathlib.Path(salida).write_bytes(bytes(datos))


# ───────────────────────── la ISO de juguete ─────────────────────────

def poner(base, ruta, contenido, modo=0o644):
    p = pathlib.Path(base) / ruta.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(contenido if isinstance(contenido, bytes) else contenido.encode())
    p.chmod(modo)
    return p


def sistema_limpio(raiz):
    """Lo mínimo de un sistema Markai OS que pasa, con falsos positivos conocidos que NO deben saltar."""
    poner(raiz, "usr/lib/os-release", 'PRETTY_NAME="Markai OS 1"\nNAME="Markai OS"\nID=markai\nID_LIKE="ubuntu debian"\n')
    (pathlib.Path(raiz) / "etc").mkdir(parents=True, exist_ok=True)
    os.symlink("../usr/lib/os-release", pathlib.Path(raiz) / "etc/os-release")
    poner(raiz, "etc/lsb-release", "DISTRIB_ID=Markai\nDISTRIB_DESCRIPTION=\"Markai OS 1\"\n")
    poner(raiz, "etc/issue", "Markai OS 1 \\n \\l\n")
    poner(raiz, "etc/calamares/settings.conf", "branding: markai\n")
    poner(raiz, "etc/sudoers", "# NOPASSWD aquí solo en un comentario\n%sudo ALL=(ALL:ALL) ALL\n@includedir /etc/sudoers.d\n", 0o440)
    poner(raiz, "etc/sudoers.d/README", "# léeme\n", 0o440)
    for f in ("LICENSE", "LICENSE-ARTE", "CREDITOS.md", "MARCA.md"):
        poner(raiz, f"usr/share/doc/markai/{f}", (ORIGEN / f).read_bytes())
    poner(raiz, "usr/share/doc/markai/paquetes.txt", "plasma-workspace 4:6.6.0-0ubuntu1 (fuente: plasma-workspace 4:6.6.0)\n")
    poner(raiz, "usr/share/markai/firma/actualizaciones.pem",
          (ORIGEN / "sistema/actualizacion/firma-actualizaciones.pem").read_bytes())
    poner(raiz, "usr/lib/markai/v3/nucleo/hola.py", "print('hola')\n")
    # la voz limpia (davefx) sí va, en el sitio de la voz del equipo: no es la ald
    poner(raiz, "usr/lib/markai/voz/piper/modelo.onnx", b"davefx de juguete")
    poner(raiz, "usr/lib/markai/v3/nucleo/__pycache__/hola.cpython-314.pyc",
          b"\xe3\x0d\x0d\x0a\x00\x00\x00\x00/usr/lib/markai/v3/nucleo/hola.py\x00\x01")
    # falsos positivos de la lista blanca: ejemplos de documentación, pruebas de Python, ancla de DNSSEC, macOS en Python
    poner(raiz, "usr/share/doc/openssl/ejemplo.txt", "-----BEGIN PRIVATE KEY" "-----\nMIIEejemplo\n-----END PRIVATE KEY" "-----\n")
    poner(raiz, "usr/lib/python3/dist-packages/tornado/test/test.key", "-----BEGIN RSA PRIVATE KEY" "-----\nMIIC\n")
    poner(raiz, "usr/share/dns/root.key", ". IN DS 20326 8 2 E06D44B8\n")
    poner(raiz, "usr/lib/python3.14/posixpath.py", "# en macOS las casas están en /Users/\n")
    poner(raiz, "usr/share/doc/libgtk-3-0t64/copyright", f"Copyright: Otra Persona <{USUARIO}@gnome.org>\n")
    # un archivo grande (no se mira como texto; sí su nombre y su huella)
    poner(raiz, "usr/share/markai/ia/modelo.gguf", os.urandom(3 << 20))


def iso_limpia(base):
    """Carpeta con el contenido de una ISO; el sistema va en live/filesystem.squashfs (como carpeta)."""
    poner(base, ".disk/info", "Markai OS 20261126")
    poner(base, "boot/grub/grub.cfg", 'menuentry "Markai OS" {\n  linux /live/vmlinuz boot=live\n}\n')
    sistema_limpio(pathlib.Path(base) / "live/filesystem.squashfs")
    return pathlib.Path(base)


def comprobar(iso, env=None):
    r = subprocess.run(["bash", str(SCRIPT), str(iso)], capture_output=True, text=True, timeout=600, env=env)
    return r.returncode, r.stdout + r.stderr


# ───────────────────────── las pruebas ─────────────────────────

class Lector(unittest.TestCase):
    """leer_iso.py lee lo que escribe hacer_squashfs (y mksquashfs) igual que el original."""

    def test_ida_y_vuelta(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="markai-iso-"))
        self.addCleanup(shutil.rmtree, t, True)
        arbol = t / "arbol"
        grande = os.urandom(300_000) + b"a" * 500_000   # varios bloques, unos comprimidos y otros no
        poner(arbol, "a/b/grande.bin", grande)
        poner(arbol, "a/vacio", b"")
        poner(arbol, "a/texto.txt", "hola " * 3000)   # metadatos de más de un bloque con muchos archivos
        for i in range(400):
            poner(arbol, f"muchos/archivo-con-nombre-largo-{i:04}.txt", f"{i}\n")
        os.symlink("b/grande.bin", arbol / "a/enlace")
        hacer_squashfs(arbol, t / "x.squashfs")
        leer_iso.sacar(t / "x.squashfs", 0, t / "sacado", t / "lista", t / "huellas", tope=600_000)
        self.assertEqual((t / "sacado/a/texto.txt").read_text(), "hola " * 3000)
        self.assertEqual((t / "sacado/a/vacio").read_bytes(), b"")
        self.assertEqual((t / "sacado/muchos/archivo-con-nombre-largo-0399.txt").read_text(), "399\n")
        self.assertFalse((t / "sacado/a/b/grande.bin").exists())   # grande: solo su huella
        self.assertIn(f"{hashlib.sha256(grande).hexdigest()}\t{len(grande)}\t/a/b/grande.bin",
                      (t / "huellas").read_text())
        lista = (t / "lista").read_text()
        self.assertIn("l\t12\t/a/enlace\tb/grande.bin\n", lista)
        self.assertEqual(lista.count("\n"), 1 + 3 + 3 + 1 + 400)   # raíz, 3 carpetas, 3 archivos, el enlace y los muchos
        self.assertEqual(leer_iso.real(t / "lista", "/a/enlace"), "/a/b/grande.bin")

    def test_igual_que_mksquashfs(self):
        if not shutil.which("mksquashfs"):
            self.skipTest("sin mksquashfs")
        t = pathlib.Path(tempfile.mkdtemp(prefix="markai-iso-"))
        self.addCleanup(shutil.rmtree, t, True)
        poner(t / "arbol", "uno/dos.txt", "dos\n" * 50_000)
        poner(t / "arbol", "tres", "pequeño (va en un fragmento)\n")
        for comp in ("gzip", "xz", "zstd"):
            sq = t / f"{comp}.squashfs"
            if subprocess.run(["mksquashfs", str(t / "arbol"), str(sq), "-comp", comp, "-noappend", "-quiet"],
                              capture_output=True).returncode:
                continue
            leer_iso.sacar(sq, 0, t / comp, t / "l", t / "h")
            self.assertEqual((t / comp / "uno/dos.txt").read_text(), "dos\n" * 50_000)
            self.assertEqual((t / comp / "tres").read_text(), "pequeño (va en un fragmento)\n")

    def test_enlaces_de_la_imagen_no_los_del_mac(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="markai-iso-"))
        self.addCleanup(shutil.rmtree, t, True)
        (t / "lista").write_text("l\t7\t/lib\tusr/lib\nl\t20\t/etc/os-release\t../usr/lib/os-release\n"
                                 "l\t5\t/usr/lib/x\t/etc/os-release\n")
        self.assertEqual(leer_iso.real(t / "lista", "/etc/os-release"), "/usr/lib/os-release")
        self.assertEqual(leer_iso.real(t / "lista", "/lib/x"), "/usr/lib/os-release")


class Comprobacion(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="markai-iso-"))
        self.addCleanup(shutil.rmtree, self.t, True)
        self.iso = iso_limpia(self.t / "iso")
        self.fs = self.iso / "live/filesystem.squashfs"

    def assertLimpia(self, iso=None):
        codigo, salida = comprobar(iso or self.iso)
        self.assertEqual(codigo, 0, salida)
        self.assertIn("LIMPIA", salida)
        return salida

    def assertMal(self, categoria, *textos, iso=None):
        codigo, salida = comprobar(iso or self.iso)
        self.assertEqual(codigo, 1, salida)
        self.assertIn(f"MAL   {categoria}", salida)
        for t in textos:
            self.assertIn(t, salida)
        self.assertIn("NO PUBLICAR", salida)
        return salida

    def test_limpia_pasa(self):
        salida = self.assertLimpia()
        self.assertIn("bien  Llaves y secretos", salida)
        self.assertIn("bien  Rutas y nombres del Mac", salida)

    def test_rutas_del_mac(self):
        poner(self.fs, "usr/lib/markai/v3/nucleo/config.py", f"RUTA = '/Users/{USUARIO}/markai-libre/v3'\n")
        self.assertMal("Rutas y nombres del Mac", "/usr/lib/markai/v3/nucleo/config.py", f"/Users/{USUARIO}")

    def test_correo_de_git_aunque_este_en_la_lista_blanca(self):
        if not CORREO:
            self.skipTest("sin correo en git")
        poner(self.fs, "usr/share/doc/markai-algo/notas.txt", f"escribir a {CORREO}\n")
        self.assertMal("Rutas y nombres del Mac", "/usr/share/doc/markai-algo/notas.txt", CORREO)

    def test_correo_de_jc_fijo_aunque_git_no_lo_tenga(self):
        # Sin la configuración de git (otro equipo, otro usuario): el correo de JC se busca igual, también en la
        # documentación (lista blanca de lo genérico, no de lo personal). Por trozos: aquí tampoco va escrito.
        dato = "juan" + "kor" + "227"
        poner(self.fs, "usr/share/doc/markai-algo/notas.txt", f"escribir a {dato}@ejemplo.example\n")
        vacio = self.t / "gitconfig-vacio"
        vacio.write_text("")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(vacio), GIT_CONFIG_NOSYSTEM="1")
        sin_git = subprocess.run(["git", "-C", str(ORIGEN), "config", "user.email"], capture_output=True, text=True,
                                 env=env).stdout.strip()
        self.assertNotIn(dato, sin_git, "la prueba debe correr sin el correo de git")
        codigo, salida = comprobar(self.iso, env=env)
        self.assertEqual(codigo, 1, salida)
        self.assertIn("MAL   Rutas y nombres del Mac", salida)
        self.assertIn("/usr/share/doc/markai-algo/notas.txt", salida)
        self.assertIn(f"«{dato}»", salida)
        # y el propio comprobador no lo lleva escrito entero
        self.assertNotIn(dato, SCRIPT.read_text())

    def test_usuario_solo_en_lo_nuestro(self):
        poner(self.fs, "etc/skel/.config/markai/quien", f"hecho por {USUARIO}\n")
        self.assertMal("Rutas y nombres del Mac", "/etc/skel/.config/markai/quien")

    def test_pyc_con_la_ruta_del_mac(self):
        poner(self.fs, "usr/lib/markai/v3/brazo/__pycache__/reglas.cpython-314.pyc",
              b"\xe3\x0d\x0d\x0a\x00\x00\x00\x00" + f"/Users/{USUARIO}/markai-libre/v3/brazo/reglas.py".encode() + b"\x00\xff")
        self.assertMal("Rutas y nombres del Mac", "reglas.cpython-314.pyc (binario)")

    def test_llaves_y_secretos(self):
        # los patrones se arman a trozos: que este archivo no parezca tener llaves
        poner(self.fs, "etc/ssl/private/servidor.pem", "-----BEGIN " + "PRIVATE KEY" "-----\nMC4CAQ" + "AwBQYDK2VwBCIEIA\n")
        poner(self.fs, "usr/lib/markai/v3/nucleo/llaves.py", "CLAUDE = 'sk-" + "ant-api03-" + "x" * 40 + "'\n")
        poner(self.fs, "etc/markai/gh", "ghp" + "_" + "A" * 36 + "\n")
        poner(self.fs, "etc/markai/google", "AI" + "za" + "B" * 35 + "\n")
        poner(self.fs, "etc/markai/eleven", "xi-api" + "-key: " + "0123456789abcdef" * 2 + "\n")
        poner(self.fs, "root/.ssh/id_ed25519", "x")
        poner(self.fs, "etc/markai/servidor.key", "x")
        self.assertMal("Llaves y secretos", "/etc/ssl/private/servidor.pem", "/usr/lib/markai/v3/nucleo/llaves.py",
                       "/etc/markai/gh", "/etc/markai/google", "/etc/markai/eleven", "/root/.ssh/id_ed25519",
                       "/etc/markai/servidor.key")

    def test_la_llave_de_firma_privada(self):
        # sin la de verdad (nunca se lee): una llave Ed25519 nueva cuya pública se pone como «la del proyecto»
        if not shutil.which("openssl"):
            self.skipTest("sin openssl")
        origen = self.t / "origen"
        shutil.copytree(ORIGEN / "sistema/ubuntu", origen / "sistema/ubuntu")
        shutil.copytree(ORIGEN / "v3/sistema/modelos", origen / "v3/sistema/modelos")
        shutil.copy(ORIGEN / "v3/sistema/voz_local.py", origen / "v3/sistema/voz_local.py")   # VETADAS
        for f in ("LICENSE", "LICENSE-ARTE", "CREDITOS.md", "MARCA.md"):
            shutil.copy(ORIGEN / f, origen / f)
        privada = self.fs / "opt/olvidada/firma.pem"
        privada.parent.mkdir(parents=True)
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(privada)], check=True)
        (origen / "sistema/actualizacion").mkdir(parents=True)
        subprocess.run(["openssl", "pkey", "-in", str(privada), "-pubout", "-out",
                        str(origen / "sistema/actualizacion/firma-actualizaciones.pem")], check=True)
        shutil.copy(origen / "sistema/actualizacion/firma-actualizaciones.pem",
                    self.fs / "usr/share/markai/firma/actualizaciones.pem")
        r = subprocess.run(["bash", str(origen / "sistema/ubuntu/comprobar-iso-limpia.sh"), str(self.iso)],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("ES LA LLAVE PRIVADA DE FIRMA", r.stdout)
        self.assertNotIn(privada.read_text().splitlines()[1], r.stdout)   # nunca se imprime la llave

    def test_falta_la_publica_de_firma_o_no_es_la_nuestra(self):
        (self.fs / "usr/share/markai/firma/actualizaciones.pem").write_text("otra\n")
        self.assertMal("Llave de firma de las actualizaciones", "no es la del proyecto")
        (self.fs / "usr/share/markai/firma/actualizaciones.pem").unlink()
        self.assertMal("Llave de firma de las actualizaciones", "falta la pública")

    def test_historiales_y_restos(self):
        for r in ("root/.bash_history", "etc/skel/.zsh_history", "home/invitado/.python_history", "root/.lesshst",
                  "root/.viminfo", "usr/lib/markai/.DS_Store", "usr/lib/markai/.git/HEAD",
                  "usr/lib/markai/.claude/settings.json", "usr/lib/markai/research_notes/notas.md"):
            poner(self.fs, r, "x\n")
        self.assertMal("Historiales y restos", "/root/.bash_history", "/etc/skel/.zsh_history", ".python_history",
                       "/root/.lesshst", "/root/.viminfo", "/usr/lib/markai/.DS_Store", "/usr/lib/markai/.git",
                       "/usr/lib/markai/.claude", "/usr/lib/markai/research_notes")

    def test_marcas_de_prueba(self):
        poner(self.fs, "etc/markai/PRUEBA-NO-PUBLICAR", "ISO de pruebas\n")
        poner(self.fs, "etc/sudoers.d/prueba", "invitado ALL=(ALL) NOPASSWD: ALL\n", 0o440)
        poner(self.fs, "etc/skel/.ssh/authorized_keys", "ssh-ed25519 AAAA prueba\n", 0o600)
        poner(self.iso, "boot/grub/grub.cfg", 'menuentry "Markai OS PRUEBA-NO-PUBLICAR" {}\n')
        self.assertMal("Marcas de prueba", "/etc/markai/PRUEBA-NO-PUBLICAR", "/etc/sudoers.d/prueba: sudo sin contraseña",
                       "/etc/skel/.ssh/authorized_keys", "[iso] /boot/grub/grub.cfg")

    def test_nopasswd_en_otro_archivo(self):
        poner(self.fs, "etc/sudoers.d/90-invitado", "invitado ALL=(ALL) NOPASSWD: ALL\n", 0o440)
        self.assertMal("Marcas de prueba", "/etc/sudoers.d/90-invitado: sudo sin contraseña")

    def test_nombre_de_la_iso_de_prueba(self):
        otra = self.t / "markai-os-1-pc-2611-PRUEBA-NO-PUBLICAR"
        self.iso.rename(otra)
        self.assertMal("Marcas de prueba", "el nombre de la ISO lleva", iso=otra)

    def test_voz_ald(self):
        poner(self.fs, "opt/voces/es_MX-ald-medium.onnx.json", "{}")
        self.assertMal("Voz por decidir (Piper ald)", "es_MX-ald-medium.onnx.json")

    def test_voz_ald_por_su_huella(self):
        # con otro nombre: se reconoce por la huella (aquí, la de un archivo de juguete puesta como «la de la ald»)
        origen = self.t / "origen"
        for d in ("sistema/ubuntu", "sistema/actualizacion"):
            shutil.copytree(ORIGEN / d, origen / d)
        (origen / "v3/sistema/modelos").mkdir(parents=True)
        for f in ("LICENSE", "LICENSE-ARTE", "CREDITOS.md", "MARCA.md"):
            shutil.copy(ORIGEN / f, origen / f)
        voz = os.urandom(3 << 20)
        poner(self.fs, "usr/share/sonidos/otra-cosa.bin", voz)
        vl = (ORIGEN / "v3/sistema/voz_local.py").read_text()
        viejo = "c60cf7bc853eb01a875fba0756523fecf9d9f46c763b19785d223fc981fb4fb6"
        (origen / "v3/sistema/voz_local.py").write_text(vl.replace(viejo, hashlib.sha256(voz).hexdigest()))
        r = subprocess.run(["bash", str(origen / "sistema/ubuntu/comprobar-iso-limpia.sh"), str(self.iso)],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("/usr/share/sonidos/otra-cosa.bin (su huella es la de la ald)", r.stdout)

    def test_licencias(self):
        (self.fs / "usr/share/doc/markai/LICENSE").unlink()
        (self.fs / "usr/share/doc/markai/MARCA.md").write_text("otra marca\n")
        (self.fs / "usr/share/doc/markai/paquetes.txt").unlink()
        self.assertMal("Licencias", "falta /usr/share/doc/markai/LICENSE", "MARCA.md no es la del proyecto",
                       "falta /usr/share/doc/markai/paquetes.txt")

    def test_ubuntu_en_la_marca(self):
        poner(self.fs, "usr/lib/os-release", 'NAME="Ubuntu"\nID_LIKE=debian\n')   # por el enlace de /etc/os-release
        poner(self.iso, ".disk/info", "Ubuntu 26.04")
        (self.fs / "etc/calamares/settings.conf").write_text("branding: kubuntu\n")
        self.assertMal("«Ubuntu» en la marca", "/etc/os-release dice Ubuntu", "/.disk/info", "el instalador no lleva")

    def test_squashfs_de_verdad(self):
        # el sistema en un squashfs (el de aquí, gzip): limpio pasa; con suciedad dentro, la encuentra
        sq = self.t / "filesystem.squashfs"
        poner(self.fs, "root/.bash_history", "sudo algo\n")
        hacer_squashfs(self.fs, sq)
        shutil.rmtree(self.fs)
        shutil.copy(sq, self.fs)
        self.assertMal("Historiales y restos", "[filesystem] /root/.bash_history")
        # y uno limpio
        limpio = self.t / "limpio"
        sistema_limpio(limpio)
        hacer_squashfs(limpio, self.fs)
        self.assertLimpia()

    def test_iso_de_verdad(self):
        # una ISO 9660 de verdad (hdiutil en el Mac; xorriso o genisoimage en Linux) con el squashfs dentro
        if not (shutil.which("bsdtar") or shutil.which("7z") or shutil.which("xorriso")):
            self.skipTest("sin bsdtar, 7z ni xorriso para leer la ISO")
        limpio = self.t / "limpio"
        sistema_limpio(limpio)
        poner(limpio, "etc/sudoers.d/prueba", "invitado ALL=(ALL) NOPASSWD: ALL\n", 0o440)
        shutil.rmtree(self.fs)
        hacer_squashfs(limpio, self.fs)
        iso = self.t / "markai-os-1-pc-2611.iso"
        if shutil.which("hdiutil"):
            orden = ["hdiutil", "makehybrid", "-iso", "-joliet", "-o", str(iso), str(self.iso)]
        elif shutil.which("xorriso"):
            orden = ["xorriso", "-as", "mkisofs", "-R", "-J", "-o", str(iso), str(self.iso)]
        elif shutil.which("genisoimage"):
            orden = ["genisoimage", "-R", "-J", "-o", str(iso), str(self.iso)]
        else:
            self.skipTest("sin hdiutil, xorriso ni genisoimage para hacer la ISO")
        subprocess.run(orden, check=True, capture_output=True)
        antes = hashlib.sha256(iso.read_bytes()).hexdigest()
        salida = self.assertMal("Marcas de prueba", "[filesystem] /etc/sudoers.d/prueba", iso=iso)
        self.assertIn(f"sha256: {antes}", salida)
        self.assertEqual(hashlib.sha256(iso.read_bytes()).hexdigest(), antes)   # solo lee


if __name__ == "__main__":
    unittest.main()
