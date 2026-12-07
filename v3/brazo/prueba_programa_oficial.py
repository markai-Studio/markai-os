# SPDX-License-Identifier: GPL-3.0-or-later
"""«programa.oficial» en el brazo (JC 30/11, Asus 2912): lo que no está en la tienda, desde la web de su fabricante.

JC: «instala AnyDesk» → «solo Flathub / no verificado»; probó un repositorio con «sí», falló y Markai se rindió. Ahora:
- Lista cerrada (fuentes_oficiales.py, el mismo archivo en el núcleo y en el brazo): del núcleo solo llega el nombre.
- Repositorio del fabricante: llave por https (con la huella publicada, si la hay, comprobada), fuente con signed-by,
  prioridad baja, update e install. Un intento de antes a medias no bloquea (las rutas de la receta se reescriben).
- Si el repositorio falla, la fuente se quita (no rompe la tienda) y se prueba su .deb oficial (que sea ESE paquete).
- Dependencias rotas: «apt-get -f install» una vez (sin quitar nada) y otra vez. Si nada sale, vuelve lo que salió.
- Sin ficha, nada.

Uso: python3 -m unittest prueba_programa_oficial   (desde v3/brazo)
"""
import hashlib
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import formas_root  # noqa: E402
import fuentes_oficiales  # noqa: E402
import verbos  # noqa: E402
from prueba_terminal_root import ConTerminal, _Base  # noqa: E402

AQUI = pathlib.Path(__file__).resolve().parent


def llave_falsa(semilla=b"markai"):
    """Un paquete de llave pública OpenPGP v4 (RSA) mínimo y su huella."""
    n = hashlib.sha256(semilla).digest() * 8
    cuerpo = bytes([4]) + (1_700_000_000).to_bytes(4, "big") + bytes([1]) + \
        (len(n) * 8).to_bytes(2, "big") + n + (17).to_bytes(2, "big") + bytes([1, 0, 1])
    paquete = bytes([0x99]) + len(cuerpo).to_bytes(2, "big") + cuerpo   # vieja cabecera, tag 6, largo de 2 bytes
    return paquete, hashlib.sha1(b"\x99" + len(cuerpo).to_bytes(2, "big") + cuerpo).hexdigest().upper()


class Sis(ConTerminal):
    def __init__(self):
        super().__init__()
        self.llave, self.huella = llave_falsa()
        self.contenido = {}          # destino bajado → bytes
        self.borrados = []
        self.falla_update = False
        self.falla_install = []      # salidas para los próximos «apt-get install» que fallan
        self.paquete_deb = None      # lo que dice dpkg-deb del .deb bajado (None: el de la receta)

    def bajar(self, url, destino, tope, espera=600):
        self.bajadas.append((url, destino))
        self.contenido[destino] = self.llave if "deb" not in destino.rsplit("/", 1)[-1] else b"!<arch>"
        return None

    def bytes_de(self, ruta, tope=1_000_000):
        return self.contenido.get(ruta, b"")

    def borrar(self, ruta):
        self.borrados.append(ruta)
        self.contenido.pop(ruta, None)

    def correr(self, argv, espera=30):
        if argv[:3] == ["dpkg-deb", "-f", argv[2]] and argv[-1] == "Package":
            self.ordenes.append(argv)
            return 0, (self.paquete_deb or pathlib.PurePath(argv[2]).stem) + "\n"
        return super().correr(argv, espera)

    def terminal(self, argv, espera=1800, entrada=None):
        self.terminales.append(list(argv))
        self.entradas.append(entrada)
        if argv[:2] == ["apt-get", "update"] and self.falla_update:
            return 100, "E: The repository 'https://deb.anydesk.com all Release' is not signed.\nNO_PUBKEY A2FB21D5A8772835"
        if argv[:2] == ["apt-get", "install"] and "-f" not in argv:
            if self.falla_install:
                return 100, self.falla_install.pop(0)
            objetivo = argv[-1]
            self.instalados.add(pathlib.PurePath(objetivo).stem if objetivo.endswith(".deb") else objetivo)
        return 0, "Hecho.\n"


class _B(_Base):
    def setUp(self):
        super().setUp()
        self.sis = Sis()
        self.brazo = verbos.Brazo(self.sis, verbos.Auditoria(self.ruta_registro), reloj=lambda: self.reloj[0])
        # la llave falsa hace de la FIJADA de las recetas sin huella publicada (Google y Microsoft siguen con la suya)
        for k in ("anydesk", "teamviewer", "brave-browser", "spotify-client"):
            parche = mock.patch.dict(fuentes_oficiales.RECETAS[k], {"huellas": (self.sis.huella,)})
            parche.start()
            self.addCleanup(parche.stop)

    def oficial(self, nombre):
        return self.con_permiso("programa.oficial", {"nombre": nombre})

    def pasos_de(self, primero):
        return [a for a in self.sis.terminales if a[:len(primero)] == primero]


class ListaCerrada(_B):
    def test_el_mismo_archivo_en_el_nucleo_y_en_el_brazo(self):
        self.assertEqual((AQUI / "fuentes_oficiales.py").read_bytes(),
                         (AQUI.parent / "nucleo" / "fuentes_oficiales.py").read_bytes())
        self.assertIn("fuentes_oficiales", (AQUI / "instalar" / "instalar.sh").read_text())
        for guion in ("sistema/montar-sistema.sh", "sistema/actualizacion/plantilla.sh",
                      "sistema/actualizacion/hacer-actualizacion.sh"):
            self.assertIn("fuentes_oficiales", (AQUI.parent.parent / guion).read_text(), guion)

    def test_solo_los_de_la_lista_y_solo_el_nombre(self):
        for args in ({"nombre": "cowsay"}, {"nombre": "anydesk", "url": "https://malo.example/k"}, {},
                     {"nombre": ["anydesk"]}):
            ficha, r = self.brazo.permiso(self.yo(), "programa.oficial", verbos.json.dumps(args))
            self.assertIsNone(ficha, args)
            self.assertEqual(r["motivo"], "argumentos")

    def test_sin_ficha_nada(self):
        r = self.hacer("programa.oficial", {"nombre": "anydesk"}, "")
        self.assertEqual(r["motivo"], "sin_ficha")
        self.assertEqual(self.sis.terminales, [])

    def test_las_recetas_son_de_la_lista_cerrada_de_root(self):
        """Lo que se enseña antes del «sí» cabe en las formas de root de la terminal (nada que no se haría)."""
        for k in fuentes_oficiales.RECETAS:
            r = fuentes_oficiales.RECETAS[k]
            self.assertTrue(r["linea"] or r["deb"], k)
            if r["linea"]:
                pasos, motivo = formas_root.analizar(fuentes_oficiales.ordenes(k)[0])
                self.assertEqual(motivo, "", k)
                self.assertTrue(r["llave"].startswith("https://") and r["llave_ruta"].startswith("/etc/apt/keyrings/"))
                self.assertIn(f"signed-by={r['llave_ruta']}", r["linea"], k)
            if r["deb"]:
                self.assertTrue(r["deb"].startswith("https://"), k)


class PorSuRepositorio(_B):
    def test_anydesk_llave_fuente_e_instalar(self):
        r = self.oficial("anydesk")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["texto"], "Instalado AnyDesk.")
        self.assertEqual(self.sis.bajadas[0][0], "https://keys.anydesk.com/repos/DEB-GPG-KEY")
        self.assertIn(["install", "-D", "-m", "0644", self.sis.bajadas[0][1], "/etc/apt/keyrings/keys.anydesk.com.asc"],
                      self.sis.terminales)
        i = self.sis.terminales.index(["tee", "/etc/apt/sources.list.d/anydesk-stable.list"])
        self.assertEqual(self.sis.entradas[i], "deb [signed-by=/etc/apt/keyrings/keys.anydesk.com.asc] "
                                               "https://deb.anydesk.com all main\n")
        pin = self.pasos_de(["tee", "/etc/apt/preferences.d/markai-terminal-deb-anydesk-com"])
        self.assertEqual(len(pin), 1, "lo demás de ese repositorio, con prioridad baja")
        self.assertEqual(self.pasos_de(["apt-get", "install"]),
                         [["apt-get", "install", "-y", *verbos.APT_OPCIONES, "--", "anydesk"]])
        self.assertEqual(r["deshacer"]["verbo"], "paquete.quitar")

    def test_un_intento_de_antes_no_bloquea(self):
        self.sis.archivos["/etc/apt/keyrings/keys.anydesk.com.asc"] = "vieja"
        self.sis.archivos["/etc/apt/sources.list.d/anydesk-stable.list"] = "deb http://deb.anydesk.com all main"
        self.assertTrue(self.oficial("anydesk")["ok"])

    def test_ya_instalado(self):
        self.sis.instalados.add("anydesk")
        r = self.oficial("anydesk")
        self.assertTrue(r["ok"])
        self.assertEqual(self.sis.terminales, [])

    def test_con_huella_publicada_la_llave_tiene_que_casar(self):
        r = self.oficial("google-chrome-stable")   # la llave falsa no es la de Google
        self.assertFalse(any(a[:2] == ["install", "-D"] for a in self.sis.terminales), "la llave mala no se pone")
        self.assertFalse(self.pasos_de(["tee", "/etc/apt/sources.list.d/google-chrome.list"]))
        self.assertEqual(self.sis.bajadas[-1][0], fuentes_oficiales.RECETAS["google-chrome-stable"]["deb"],
                         "y prueba su .deb oficial")
        self.assertTrue(r["ok"], r)
        r2 = fuentes_oficiales.RECETAS["google-chrome-stable"]
        with mock.patch.dict(r2, {"huellas": (self.sis.huella,)}):
            self.sis.instalados.discard("google-chrome-stable")
            self.sis.terminales.clear()
            self.assertTrue(self.oficial("google-chrome-stable")["ok"])
            self.assertTrue(self.pasos_de(["tee", "/etc/apt/sources.list.d/google-chrome.list"]), "con la buena, sí")

    def test_un_archivo_que_no_es_una_llave(self):
        self.sis.llave = b"<html>404</html>"
        r = self.oficial("anydesk")
        self.assertFalse(r["ok"])
        self.assertFalse(any(a[:2] == ["install", "-D"] for a in self.sis.terminales))


class SiFallaLoArregla(_B):
    def test_el_repositorio_falla_se_quita_y_va_el_deb(self):
        self.sis.falla_update = True
        r = self.oficial("teamviewer")
        self.assertTrue(r["ok"], r)
        self.assertTrue(any(a[:3] == ["rm", "-f", "--"] and "/etc/apt/sources.list.d/teamviewer.list" in a
                            for a in self.sis.terminales), "una fuente rota haría fallar la tienda")
        self.assertEqual(self.sis.bajadas[-1][0], "https://download.teamviewer.com/download/linux/teamviewer_amd64.deb")
        deb = self.sis.bajadas[-1][1]
        self.assertIn(["apt-get", "install", "-y", *verbos.APT_OPCIONES, "--", deb], self.sis.terminales)
        self.assertIn(deb, self.sis.borrados)
        self.assertEqual(r["datos"]["via"], "deb")

    def test_un_deb_que_no_es_ese_paquete_no(self):
        self.sis.paquete_deb = "otra-cosa"
        r = self.oficial("zoom")
        self.assertFalse(r["ok"])
        self.assertFalse(self.pasos_de(["apt-get", "install"]))

    def test_dependencias_rotas_un_arreglo_y_otra_vez(self):
        self.sis.falla_install = ["E: Unmet dependencies. Try 'apt --fix-broken install'"]
        r = self.oficial("anydesk")
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(self.pasos_de(["apt-get", "install", "-f", "-y", "--no-remove"])), 1,
                         "Lupa 5: el arreglo tampoco quita nada aunque cambie algo tras la simulación")
        self.assertEqual(len([a for a in self.pasos_de(["apt-get", "install"]) if "-f" not in a]), 2)

    def test_si_nada_sale_vuelve_lo_que_salio(self):
        self.sis.falla_update = True   # AnyDesk no tiene .deb fijo
        r = self.oficial("anydesk")
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "oficial")
        self.assertEqual(r["texto"], "No pude instalar AnyDesk desde su web oficial.")
        self.assertIn("NO_PUBKEY", r["datos"]["salida"])
        self.assertEqual(r["datos"]["causa"], "llave")


class SiFallaSeQuitaLoPuesto(_B):
    """Lupa 5 (30/11): si al final no se instala, el repositorio del fabricante no se queda activo para root: se quitan
    la fuente, la llave y el pin que puso ESTE intento (lo que ya estaba, no) y se vuelve a leer las fuentes."""
    PUESTO = ["/etc/apt/keyrings/keys.anydesk.com.asc", "/etc/apt/sources.list.d/anydesk-stable.list",
              "/etc/apt/preferences.d/markai-terminal-deb-anydesk-com"]

    def quitado(self):
        return [a[3:] for a in self.sis.terminales if a[:3] == ["rm", "-f", "--"]]

    def test_si_falla_el_update_se_quita_todo_lo_nuevo(self):
        self.sis.falla_update = True
        self.assertFalse(self.oficial("anydesk")["ok"])
        self.assertEqual(self.quitado(), [self.PUESTO])
        rm = self.sis.terminales.index(["rm", "-f", "--", *self.PUESTO])
        self.assertEqual(self.sis.terminales[rm + 1][:2], ["apt-get", "update"], "y apt deja de ver ese repositorio")

    def test_si_falla_la_instalacion_tambien(self):
        self.sis.falla_install = ["E: Unable to locate package anydesk"] * 4
        self.assertFalse(self.oficial("anydesk")["ok"])
        self.assertEqual(self.quitado(), [self.PUESTO])
        self.assertEqual(self.sis.terminales[-1][:2], ["apt-get", "update"])

    def test_lo_que_ya_estaba_no_se_toca(self):
        """VS Code ya puso la llave de Microsoft: si Edge falla, esa llave se queda (y la fuente nueva se va)."""
        self.sis.archivos["/etc/apt/keyrings/microsoft.asc"] = "de VS Code"
        self.sis.archivos["/etc/apt/preferences.d/markai-terminal-packages-microsoft-com"] = "de VS Code"
        self.sis.falla_install = ["E: Unable to locate package microsoft-edge-stable"] * 4
        with mock.patch.dict(fuentes_oficiales.RECETAS["microsoft-edge-stable"], {"huellas": (self.sis.huella,)}):
            self.assertFalse(self.oficial("microsoft-edge-stable")["ok"])
        self.assertEqual(self.quitado(), [["/etc/apt/sources.list.d/microsoft-edge.list"]])

    def test_si_sale_bien_no_se_quita_nada(self):
        self.assertTrue(self.oficial("anydesk")["ok"])
        self.assertEqual(self.quitado(), [])

    def test_si_falla_el_repositorio_y_va_el_deb_tampoco_queda(self):
        self.sis.falla_install = ["E: Unable to locate package teamviewer"]   # el repositorio; el .deb, bien
        r = self.oficial("teamviewer")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["datos"]["via"], "deb")
        self.assertIn(["rm", "-f", "--", "/etc/apt/keyrings/teamviewer.asc", "/etc/apt/sources.list.d/teamviewer.list",
                       "/etc/apt/preferences.d/markai-terminal-linux-teamviewer-com"], self.sis.terminales)


class LaLlaveEntera(_B):
    """Lupa 5 (30/11): apt confía en TODAS las llaves del llavero. Un archivo con la llave de verdad MÁS otra (la de
    quien cambió el archivo en el servidor) no se pone; ni un trozo de huella; ni un archivo que no se entiende."""

    def test_la_de_verdad_mas_otra_no(self):
        otra, _ = llave_falsa(b"atacante")
        self.sis.llave = self.sis.llave + otra
        r = self.oficial("anydesk")
        self.assertFalse(r["ok"])
        self.assertFalse(any(a[:2] == ["install", "-D"] for a in self.sis.terminales), "esa llave no se pone")
        self.assertIn("no la pongo", r["datos"]["salida"])
        self.assertEqual(r["datos"]["causa"], "llave")

    def test_dos_bloques_armados_tampoco(self):
        otra, _ = llave_falsa(b"atacante")
        armar = lambda b: ("-----BEGIN PGP PUBLIC KEY BLOCK-----\n\n" + __import__("base64").b64encode(b).decode()
                           + "\n-----END PGP PUBLIC KEY BLOCK-----\n")
        self.assertTrue(fuentes_oficiales.llave_buena("anydesk", armar(self.sis.llave).encode()))
        self.assertFalse(fuentes_oficiales.llave_buena("anydesk", (armar(self.sis.llave) + armar(otra)).encode()))

    def test_las_llaves_que_se_esperan_todas(self):
        otra, huella_otra = llave_falsa(b"segunda")
        with mock.patch.dict(fuentes_oficiales.RECETAS["anydesk"], {"huellas": (self.sis.huella, huella_otra)}):
            self.assertTrue(fuentes_oficiales.llave_buena("anydesk", self.sis.llave + otra), "Google trae dos")
            self.assertTrue(fuentes_oficiales.llave_buena("anydesk", self.sis.llave), "o solo una de las suyas")

    def test_un_trozo_de_huella_no_vale(self):
        with mock.patch.dict(fuentes_oficiales.RECETAS["anydesk"], {"huellas": (self.sis.huella[-16:],)}):
            self.assertFalse(fuentes_oficiales.llave_buena("anydesk", self.sis.llave))

    def test_un_archivo_cortado_no_vale(self):
        self.assertFalse(fuentes_oficiales.llave_buena("anydesk", self.sis.llave + b"\x99\x01"))
        self.assertFalse(fuentes_oficiales.llave_buena("anydesk", self.sis.llave + b"basura"))

    def test_sin_huellas_ninguna_llave(self):
        with mock.patch.dict(fuentes_oficiales.RECETAS["anydesk"], {"huellas": ()}):
            self.assertFalse(fuentes_oficiales.llave_buena("anydesk", self.sis.llave))

    def test_si_el_fabricante_cambia_de_llave_se_dice(self):
        self.sis.llave, _ = llave_falsa(b"llave-nueva-de-anydesk")
        r = self.oficial("anydesk")
        self.assertFalse(r["ok"])
        self.assertIn("no la pongo", r["datos"]["salida"])


class Huellas(unittest.TestCase):
    def test_las_huellas_de_una_llave(self):
        paquete, huella = llave_falsa()
        self.assertEqual(fuentes_oficiales.huellas(paquete), [huella])
        armada = ("-----BEGIN PGP PUBLIC KEY BLOCK-----\n\n" + verbos.json.dumps("x")[0:0]
                  + __import__("base64").b64encode(paquete).decode() + "\n=abcd\n-----END PGP PUBLIC KEY BLOCK-----\n")
        self.assertEqual(fuentes_oficiales.huellas(armada), [huella])
        self.assertEqual(fuentes_oficiales.huellas(b"<html>"), [])

    def test_toda_receta_con_fuente_tiene_huellas_enteras(self):
        """Lupa 5 (30/11): nada de «vale lo que llegue por https»: cada receta con repositorio lleva sus huellas
        (publicadas o FIJADAS el 30/11), enteras (40 o 64 cifras), y Spotify con la entera, no su id largo."""
        for k, r in fuentes_oficiales.RECETAS.items():
            if r["linea"]:
                self.assertTrue(r["huellas"], k)
                for h in r["huellas"]:
                    self.assertRegex(h, r"^(?:[0-9A-F]{40}|[0-9A-F]{64})$", k)
        self.assertEqual(fuentes_oficiales.RECETAS["spotify-client"]["huellas"],
                         ("E1096BCBFF6D418796DE78515384CE82BA52C83A",))
        texto = (AQUI / "fuentes_oficiales.py").read_text()
        self.assertIn("FIJADA el 30/11/2026", texto)
        self.assertIn("renovar", texto, "dice que hay que renovarlas si el fabricante cambia de llave")

    def test_principales_y_subllaves(self):
        paquete, huella = llave_falsa()
        sub = bytearray(paquete)
        sub[0] = 0xB9   # vieja cabecera, tag 14 (subllave), largo de 2 bytes
        self.assertEqual(fuentes_oficiales.principales(paquete + bytes(sub)), [huella])
        self.assertEqual(len(fuentes_oficiales.huellas(paquete + bytes(sub))), 2)

    def test_causas(self):
        self.assertEqual(fuentes_oficiales.causa("W: GPG error: … NO_PUBKEY 1234"), "llave")
        self.assertEqual(fuentes_oficiales.causa("E: The repository 'x resolute Release' does not have a Release file."),
                         "version")
        self.assertEqual(fuentes_oficiales.causa("The following packages have unmet dependencies:"), "dependencias")
        self.assertEqual(fuentes_oficiales.causa("Could not resolve 'deb.anydesk.com'"), "red")
        self.assertEqual(fuentes_oficiales.causa("algo raro"), "")


if __name__ == "__main__":
    unittest.main()
