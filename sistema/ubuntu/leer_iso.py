# SPDX-License-Identifier: GPL-3.0-or-later
"""leer_iso.py · lee una ISO y sus squashfs SIN montarlos ni cambiarlos (para comprobar-iso-limpia.sh).

En el Mac no hay unsquashfs ni 7z (y hdiutil no entiende squashfs), así que esto lee el formato a mano, solo con lo
que trae Python (zstd desde 3.14, xz y gzip). Lee el squashfs DENTRO de la ISO (los archivos de una ISO van seguidos:
basta saber dónde empieza), sin copiarlo: la ISO de 4,5 GB no cabe dos veces en el disco del Mac.

  python3 -I leer_iso.py squashfs ISO                       → «desplazamiento<TAB>tamaño<TAB>ruta» de cada squashfs
  python3 -I leer_iso.py sacar ARCHIVO DESPL DESTINO LISTA HUELLAS [TOPE]
        saca del squashfs (que empieza en DESPL dentro de ARCHIVO) los archivos de hasta TOPE bytes (2 MiB) a DESTINO;
        LISTA recibe «tipo<TAB>tamaño<TAB>ruta<TAB>destino del enlace» de TODO (d, f, l, o) y HUELLAS «sha256<TAB>tamaño<TAB>ruta» de los
        archivos más grandes que no se sacan (para buscar por huella, p. ej. la voz con licencia de investigación).
  python3 -I leer_iso.py indexar CARPETA LISTA HUELLAS [TOPE] [--sin-squashfs]
        lo mismo para una carpeta ya sacada (unsquashfs, o la ISO de juguete; sin sus *.squashfs, que van aparte)
  python3 -I leer_iso.py real LISTA RUTA     la ruta siguiendo los enlaces DE LA IMAGEN (/etc/os-release → /usr/lib/…)

Solo lee: abre la ISO en modo «rb» y escribe únicamente en DESTINO, LISTA y HUELLAS.
"""
import hashlib
import lzma
import os
import struct
import sys
import zlib

try:
    from compression import zstd   # Python 3.14+
except ImportError:
    zstd = None

SECTOR = 2048
MAGIA = b"hsqs"
SIN_FRAGMENTO = 0xFFFFFFFF


# ───────────────────────── ISO 9660: dónde empieza cada squashfs ─────────────────────────

def _registros(f, lba, tam, joliet=False):
    """Las entradas de un directorio de la ISO: (nombre, lba, tamaño, es_dir)."""
    f.seek(lba * SECTOR)
    datos = f.read(tam)
    i = 0
    while i < len(datos):
        n = datos[i]
        if n == 0:   # resto del sector vacío
            i = (i // SECTOR + 1) * SECTOR
            continue
        r = datos[i:i + n]
        i += n
        lba_h, tam_h, banderas, largo = struct.unpack_from("<I", r, 2)[0], struct.unpack_from("<I", r, 10)[0], r[25], r[32]
        crudo = r[33:33 + largo]
        if crudo in (b"\x00", b"\x01"):   # «.» y «..»
            continue
        nombre = crudo.decode("utf-16-be" if joliet else "latin-1", "replace").split(";")[0].rstrip(".")
        su = r[33 + largo + (1 - largo % 2):]   # Rock Ridge: el nombre de verdad va en «NM»
        j = 0
        while j + 4 <= len(su):
            firma, ln = su[j:j + 2], su[j + 2]
            if ln < 4:
                break
            if firma == b"NM":
                nombre = su[j + 5:j + ln].decode("utf-8", "replace")
            j += ln
        yield nombre, lba_h, tam_h, bool(banderas & 2)


def squashfs_en_iso(ruta):
    """[(desplazamiento, tamaño, ruta)] de cada squashfs de la ISO, por su firma «hsqs» (no por el nombre)."""
    hallados = []
    with open(ruta, "rb") as f:
        # el primario (con Rock Ridge, como las de live-build) o, si hay, el Joliet (nombres largos sin Rock Ridge:
        # las que hace hdiutil en el Mac para la prueba)
        raiz, joliet = None, False
        for sector in range(16, 64):
            f.seek(sector * SECTOR)
            vd = f.read(SECTOR)
            if vd[1:6] != b"CD001" or vd[0] == 255:
                break
            if vd[0] == 1 and raiz is None:
                raiz = vd[156:156 + 34]
            elif vd[0] == 2 and vd[88:91] in (b"%/@", b"%/C", b"%/E"):
                raiz, joliet = vd[156:156 + 34], True
        if raiz is None:
            raise SystemExit(f"{ruta}: no es una ISO 9660")
        pendientes = [("", struct.unpack_from("<I", raiz, 2)[0], struct.unpack_from("<I", raiz, 10)[0])]
        vistos = set()
        while pendientes:
            base, lba, tam = pendientes.pop()
            if lba in vistos:
                continue
            vistos.add(lba)
            for nombre, lba_h, tam_h, es_dir in _registros(f, lba, tam, joliet):
                camino = f"{base}/{nombre}"
                if es_dir:
                    pendientes.append((camino, lba_h, tam_h))
                elif tam_h >= 96:
                    f.seek(lba_h * SECTOR)
                    if f.read(4) == MAGIA:
                        hallados.append((lba_h * SECTOR, tam_h, camino.lstrip("/")))
    return sorted(hallados, key=lambda h: h[2])


# ───────────────────────── squashfs 4.0 ─────────────────────────

class Squashfs:
    def __init__(self, ruta, desplazamiento=0):
        self.f = open(ruta, "rb")
        self.d = desplazamiento
        sb = self._leer(0, 96)
        if sb[:4] != MAGIA:
            raise SystemExit(f"{ruta}@{desplazamiento}: no es un squashfs")
        (_, self.n_inodos, _, self.bloque, self.n_frag, comp, _, _, _, mayor, _, self.raiz, self.usados,
         _, _, self.t_inodos, self.t_dirs, self.t_frag, _) = struct.unpack("<IIIIIHHHHHHQQQQQQQQ", sb)
        if mayor != 4:
            raise SystemExit(f"squashfs versión {mayor}: solo se lee la 4")
        self.descomprimir = {
            1: zlib.decompress,
            2: lambda b: lzma.decompress(b, format=lzma.FORMAT_ALONE),
            4: lzma.decompress,
            6: zstd.decompress if zstd else None,
        }.get(comp)
        if self.descomprimir is None:
            print(f"squashfs comprimido con el método {comp}: este Python no lo lee", file=sys.stderr)
            sys.exit(3)   # comprobar-iso-limpia.sh prueba entonces con unsquashfs
        self._meta = {}
        self._frags = None

    def _leer(self, pos, n):
        self.f.seek(self.d + pos)
        return self.f.read(n)

    def _bloque_meta(self, pos):
        """Bloque de metadatos en pos (relativo al squashfs): (datos, posición del siguiente)."""
        if pos not in self._meta:
            cab = struct.unpack("<H", self._leer(pos, 2))[0]
            n = cab & 0x7FFF
            crudo = self._leer(pos + 2, n)
            self._meta[pos] = (crudo if cab & 0x8000 else self.descomprimir(crudo), pos + 2 + n)
            if len(self._meta) > 4096:
                self._meta.pop(next(iter(self._meta)))
        return self._meta[pos]

    def _meta_leer(self, pos, off, n):
        """n bytes de los metadatos desde (bloque en pos, desplazamiento off); devuelve (bytes, pos, off)."""
        partes = []
        while n > 0:
            datos, sig = self._bloque_meta(pos)
            trozo = datos[off:off + n]
            partes.append(trozo)
            n -= len(trozo)
            off += len(trozo)
            if off >= len(datos):
                pos, off = sig, 0
        return b"".join(partes), pos, off

    def _inodo(self, ref):
        pos, off = self.t_inodos + (ref >> 16), ref & 0xFFFF
        cab, pos, off = self._meta_leer(pos, off, 16)
        tipo = struct.unpack_from("<H", cab)[0]
        if tipo == 1:    # directorio
            c, _, _ = self._meta_leer(pos, off, 16)
            bloque, _, tam, desp, _ = struct.unpack("<IIHHI", c)
            return {"tipo": "d", "bloque": bloque, "desp": desp, "tam": tam}
        if tipo == 8:    # directorio extendido
            c, _, _ = self._meta_leer(pos, off, 24)
            _, tam, bloque, _, _, desp, _ = struct.unpack("<IIIIHHI", c)
            return {"tipo": "d", "bloque": bloque, "desp": desp, "tam": tam}
        if tipo in (2, 9):   # archivo (básico o extendido)
            if tipo == 2:
                c, pos, off = self._meta_leer(pos, off, 16)
                inicio, frag, frag_off, tam = struct.unpack("<IIII", c)
            else:
                c, pos, off = self._meta_leer(pos, off, 40)
                inicio, tam, _, _, frag, frag_off, _ = struct.unpack("<QQQIIII", c)
            n = tam // self.bloque if frag != SIN_FRAGMENTO else -(-tam // self.bloque)
            tams, _, _ = self._meta_leer(pos, off, 4 * n)
            return {"tipo": "f", "inicio": inicio, "tam": tam, "frag": frag, "frag_off": frag_off,
                    "bloques": struct.unpack(f"<{n}I", tams)}
        if tipo in (3, 10):  # enlace simbólico
            c, pos, off = self._meta_leer(pos, off, 8)
            _, n = struct.unpack("<II", c)
            destino, _, _ = self._meta_leer(pos, off, n)
            return {"tipo": "l", "tam": n, "destino": destino}
        return {"tipo": "o", "tam": 0}   # dispositivos, tuberías, sockets

    def _hijos(self, ino):
        """(nombre, ref del inodo) de cada entrada de un directorio."""
        resto = ino["tam"] - 3
        pos, off = self.t_dirs + ino["bloque"], ino["desp"]
        while resto > 0:
            c, pos, off = self._meta_leer(pos, off, 12)
            cuenta, inicio, _ = struct.unpack("<III", c)
            resto -= 12
            for _ in range(cuenta + 1):
                e, pos, off = self._meta_leer(pos, off, 8)
                desp, _, _, largo = struct.unpack("<HhHH", e)
                nombre, pos, off = self._meta_leer(pos, off, largo + 1)
                resto -= 8 + largo + 1
                yield nombre.decode("utf-8", "surrogateescape"), (inicio << 16) | desp

    def recorrer(self):
        """(ruta, inodo) de todo, desde la raíz."""
        pila = [("", self.raiz)]
        while pila:
            ruta, ref = pila.pop()
            ino = self._inodo(ref)
            yield ruta or "/", ino
            if ino["tipo"] == "d":
                for nombre, hijo in self._hijos(ino):
                    if nombre in ("", ".", "..") or "/" in nombre or "\x00" in nombre:
                        raise SystemExit(f"squashfs con un nombre inválido en {ruta}/: {nombre!r}")
                    pila.append((f"{ruta}/{nombre}", hijo))

    def _fragmento(self, i):
        if self._frags is None:
            n_bloques = -(-self.n_frag // 512)
            punteros = struct.unpack(f"<{n_bloques}Q", self._leer(self.t_frag, 8 * n_bloques))
            entradas = b"".join(self._meta_leer(p, 0, 16 * min(512, self.n_frag - k * 512))[0]
                                for k, p in enumerate(punteros))
            self._frags = [struct.unpack_from("<QI", entradas, 16 * k) for k in range(self.n_frag)]
        return self._frags[i]

    def _bloque_datos(self, pos, tam_crudo, esperado):
        tam = tam_crudo & 0xFFFFFF
        if tam == 0:
            return bytes(esperado)   # bloque disperso (todo ceros)
        crudo = self._leer(pos, tam)
        return crudo if tam_crudo & 0x1000000 else self.descomprimir(crudo)

    def contenido(self, ino):
        """El archivo a trozos (bloques de 128 KiB normalmente)."""
        pos, quedan = ino["inicio"], ino["tam"]
        for b in ino["bloques"]:
            datos = self._bloque_datos(pos, b, min(self.bloque, quedan))
            pos += b & 0xFFFFFF
            yield datos[:quedan]
            quedan -= len(datos[:quedan])
        if ino["frag"] != SIN_FRAGMENTO and quedan > 0:
            inicio, tam = self._fragmento(ino["frag"])
            datos = self._bloque_datos(inicio, tam, self.bloque)
            yield datos[ino["frag_off"]:ino["frag_off"] + quedan]


def sacar(archivo, despl, destino, lista, huellas, tope=2 << 20):
    sq = Squashfs(archivo, int(despl))
    destino = os.path.abspath(destino)
    os.makedirs(destino, exist_ok=True)
    with open(lista, "w", encoding="utf-8", errors="surrogateescape") as fl, \
            open(huellas, "w", encoding="utf-8", errors="surrogateescape") as fh:
        for ruta, ino in sq.recorrer():
            destino_enlace = ino["destino"].decode("utf-8", "surrogateescape") if ino["tipo"] == "l" else ""
            fl.write(f"{ino['tipo']}\t{ino['tam']}\t{ruta}\t{destino_enlace}\n")
            local = destino + ruta
            if ino["tipo"] == "d":
                os.makedirs(local, exist_ok=True)
            elif ino["tipo"] == "f" and ino["tam"] <= tope:
                with open(local, "wb") as s:   # los enlaces no se crean: nada apunta fuera de la carpeta
                    for trozo in sq.contenido(ino):
                        s.write(trozo)
            elif ino["tipo"] == "f":
                h = hashlib.sha256()
                for trozo in sq.contenido(ino):
                    h.update(trozo)
                fh.write(f"{h.hexdigest()}\t{ino['tam']}\t{ruta}\n")
    sq.f.close()


def indexar(carpeta, lista, huellas, tope=2 << 20, sin_squashfs=False):
    """Lo mismo que «sacar» (LISTA y HUELLAS) para una carpeta ya extraída (unsquashfs, o la ISO de juguete de la
    prueba). No sigue enlaces ni cambia nada. sin_squashfs: deja fuera los *.squashfs (van aparte, cada uno su raíz)."""
    carpeta = os.path.abspath(carpeta)
    with open(lista, "w", encoding="utf-8", errors="surrogateescape") as fl, \
            open(huellas, "w", encoding="utf-8", errors="surrogateescape") as fh:
        fl.write("d\t0\t/\t\n")
        for raiz, dirs, archivos in os.walk(carpeta):
            if sin_squashfs:
                dirs[:] = [d for d in dirs if not d.endswith(".squashfs")]
                archivos = [a for a in archivos if not a.endswith(".squashfs")]
            for n in sorted(dirs + archivos):
                local = os.path.join(raiz, n)
                ruta = local[len(carpeta):]
                st = os.lstat(local)
                if os.path.islink(local):
                    fl.write(f"l\t{st.st_size}\t{ruta}\t{os.readlink(local)}\n")
                elif os.path.isdir(local):
                    fl.write(f"d\t0\t{ruta}\t\n")
                elif os.path.isfile(local):
                    fl.write(f"f\t{st.st_size}\t{ruta}\t\n")
                    if st.st_size > tope:
                        h = hashlib.sha256()
                        with open(local, "rb") as e:
                            for trozo in iter(lambda: e.read(1 << 20), b""):
                                h.update(trozo)
                        fh.write(f"{h.hexdigest()}\t{st.st_size}\t{ruta}\n")
                else:
                    fl.write(f"o\t0\t{ruta}\t\n")


def real(lista, ruta):
    """La ruta de verdad dentro de la imagen, siguiendo sus enlaces (los de la imagen, nunca los del Mac)."""
    enlaces = {}
    with open(lista, encoding="utf-8", errors="surrogateescape") as fl:
        for linea in fl:
            c = linea.rstrip("\n").split("\t")
            if c[0] == "l":
                enlaces[c[2]] = c[3]
    partes, hecho, saltos = [p for p in ruta.split("/") if p], "", 0
    while partes:
        p = partes.pop(0)
        if p == ".":
            continue
        if p == "..":
            hecho = hecho.rsplit("/", 1)[0]
            continue
        siguiente = f"{hecho}/{p}"
        if siguiente in enlaces:
            saltos += 1
            if saltos > 40:
                raise SystemExit(f"demasiados enlaces en {ruta}")
            destino = enlaces[siguiente]
            partes = [x for x in destino.split("/") if x] + partes
            if destino.startswith("/"):
                hecho = ""
        else:
            hecho = siguiente
    return hecho or "/"


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["squashfs"] and len(a) == 2:
        for despl, tam, ruta in squashfs_en_iso(a[1]):
            print(f"{despl}\t{tam}\t{ruta}")
    elif a[:1] == ["sacar"] and len(a) in (6, 7):
        sacar(*a[1:6], *(int(x) for x in a[6:]))
    elif a[:1] == ["indexar"] and 4 <= len(a) <= 6:
        sin = "--sin-squashfs" in a
        a = [x for x in a if x != "--sin-squashfs"]
        indexar(*a[1:4], *(int(x) for x in a[4:]), sin_squashfs=sin)
    elif a[:1] == ["real"] and len(a) == 3:
        print(real(a[1], a[2]))
    else:
        sys.exit(__doc__)
