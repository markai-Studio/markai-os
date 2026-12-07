# SPDX-License-Identifier: GPL-3.0-or-later
"""qr · un código QR hecho aquí, sin paquetes (JC 25/11: el código de este equipo para el celular y el otro computador).

El código de un equipo (su «ID de dispositivo» de Syncthing, 63 letras) cambia en cada equipo, así que no vale un QR
hecho a mano como el de la app del celular (celular.QR_KDECONNECT). Esto es el método de la norma ISO/IEC 18004, en
corto: modo alfanumérico (A-Z, 0-9 y «-», lo del ID) o de bytes, corrección de errores M (aguanta ~15 % de manchas),
versiones 1 a 10 y la mejor de las 8 máscaras. Sale una lista de filas de «0» y «1» sin margen, lo que pinta la barra
(Nucleo.tarjeta(qr=…)). Seguido el algoritmo de la implementación de referencia de Nayuki (licencia MIT).
prueba_equipos.py lo comprueba contra textos conocidos; y lo leyó el lector de QR de macOS (CoreImage).
"""

ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
# Nivel M, versiones 1 a 10: códigos de corrección por bloque y número de bloques
_ECC_POR_BLOQUE = (None, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26)
_BLOQUES = (None, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5)
_FORMATO_M = 0
MAX_VERSION = 10


def _modulos_datos(v):
    r = (16 * v + 128) * v + 64
    if v >= 2:
        n = v // 7 + 2
        r -= (25 * n - 10) * n - 55
        if v >= 7:
            r -= 36
    return r


def _capacidad(v):
    """Bytes de datos que caben en la versión v (nivel M)."""
    return _modulos_datos(v) // 8 - _ECC_POR_BLOQUE[v] * _BLOQUES[v]


def _bits_datos(texto, v):
    """El texto en bits (modo alfanumérico si se puede; si no, bytes UTF-8)."""
    bits = []

    def poner(valor, n):
        bits.extend((valor >> i) & 1 for i in reversed(range(n)))

    if texto and all(c in ALNUM for c in texto):
        poner(0x2, 4)
        poner(len(texto), 9 if v <= 9 else 11)
        for i in range(0, len(texto) - 1, 2):
            poner(ALNUM.index(texto[i]) * 45 + ALNUM.index(texto[i + 1]), 11)
        if len(texto) % 2:
            poner(ALNUM.index(texto[-1]), 6)
    else:
        datos = texto.encode("utf-8")
        poner(0x4, 4)
        poner(len(datos), 8 if v <= 9 else 16)
        for b in datos:
            poner(b, 8)
    return bits


def _mul(x, y):
    z = 0
    for i in reversed(range(8)):
        z = ((z << 1) ^ ((z >> 7) * 0x11D)) & 0xFF
        z ^= ((y >> i) & 1) * x
    return z


def _divisor(grado):
    r = [0] * (grado - 1) + [1]
    raiz = 1
    for _ in range(grado):
        for j in range(grado):
            r[j] = _mul(r[j], raiz)
            if j + 1 < grado:
                r[j] ^= r[j + 1]
        raiz = _mul(raiz, 0x02)
    return r


def _resto(datos, divisor):
    r = [0] * len(divisor)
    for b in datos:
        f = b ^ r.pop(0)
        r.append(0)
        for i, c in enumerate(divisor):
            r[i] ^= _mul(c, f)
    return r


def _con_correccion(datos, v):
    bloques_n, ecc = _BLOQUES[v], _ECC_POR_BLOQUE[v]
    crudos = _modulos_datos(v) // 8
    cortos = bloques_n - crudos % bloques_n
    largo_corto = crudos // bloques_n
    div = _divisor(ecc)
    bloques, k = [], 0
    for i in range(bloques_n):
        trozo = datos[k:k + largo_corto - ecc + (0 if i < cortos else 1)]
        k += len(trozo)
        e = _resto(trozo, div)
        if i < cortos:
            trozo = trozo + [0]
        bloques.append(trozo + e)
    salida = []
    for i in range(len(bloques[0])):
        for j, b in enumerate(bloques):
            if i != largo_corto - ecc or j >= cortos:
                salida.append(b[i])
    return salida


def _alineacion(v):
    if v == 1:
        return []
    n = v // 7 + 2
    paso = (v * 4 + n * 2 + 1) // (n * 2 - 2) * 2
    lado = v * 4 + 17
    return [6] + sorted(lado - 7 - i * paso for i in range(n - 1))


_MASCARAS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


class _Matriz:
    def __init__(self, v):
        self.v, self.lado = v, v * 4 + 17
        self.m = [[False] * self.lado for _ in range(self.lado)]
        self.fija = [[False] * self.lado for _ in range(self.lado)]

    def poner(self, x, y, oscuro):
        self.m[y][x] = bool(oscuro)
        self.fija[y][x] = True

    def patrones(self):
        n = self.lado
        for i in range(n):
            self.poner(6, i, i % 2 == 0)
            self.poner(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self.poner(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        pos = _alineacion(self.v)
        for i, a in enumerate(pos):
            for j, b in enumerate(pos):
                if (i, j) in ((0, 0), (0, len(pos) - 1), (len(pos) - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.poner(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
        self.formato(0)
        if self.v >= 7:
            r = self.v
            for _ in range(12):
                r = (r << 1) ^ ((r >> 11) * 0x1F25)
            bits = self.v << 12 | r
            for i in range(18):
                bit = (bits >> i) & 1
                a, b = n - 11 + i % 3, i // 3
                self.poner(a, b, bit)
                self.poner(b, a, bit)

    def formato(self, mascara):
        datos = _FORMATO_M << 3 | mascara
        r = datos
        for _ in range(10):
            r = (r << 1) ^ ((r >> 9) * 0x537)
        bits = (datos << 10 | r) ^ 0x5412
        n = self.lado

        def bit(i):
            return (bits >> i) & 1
        for i in range(6):
            self.poner(8, i, bit(i))
        self.poner(8, 7, bit(6))
        self.poner(8, 8, bit(7))
        self.poner(7, 8, bit(8))
        for i in range(9, 15):
            self.poner(14 - i, 8, bit(i))
        for i in range(8):
            self.poner(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.poner(8, n - 15 + i, bit(i))
        self.poner(8, n - 8, True)

    def datos(self, codigos):
        n, i, total = self.lado, 0, len(codigos) * 8
        derecha = n - 1
        while derecha >= 1:
            if derecha == 6:
                derecha = 5
            for vert in range(n):
                for j in range(2):
                    x = derecha - j
                    arriba = ((derecha + 1) & 2) == 0
                    y = n - 1 - vert if arriba else vert
                    if not self.fija[y][x] and i < total:
                        self.m[y][x] = bool((codigos[i >> 3] >> (7 - (i & 7))) & 1)
                        i += 1
            derecha -= 2

    def enmascarar(self, k):
        f = _MASCARAS[k]
        for y in range(self.lado):
            for x in range(self.lado):
                if not self.fija[y][x] and f(x, y):
                    self.m[y][x] = not self.m[y][x]


def _castigo(m):
    """Las 4 reglas de la norma: tiras largas, cuadros 2×2, falsos buscadores y balance de oscuro y claro."""
    n, puntos = len(m), 0
    lineas = [fila for fila in m] + [[m[y][x] for y in range(n)] for x in range(n)]
    patron = (True, False, True, True, True, False, True)
    for linea in lineas:
        tira, ant = 0, None
        for c in linea:
            if c == ant:
                tira += 1
            else:
                if tira >= 5:
                    puntos += tira - 2
                tira, ant = 1, c
        if tira >= 5:
            puntos += tira - 2
        borde = [False] * 4 + list(linea) + [False] * 4
        for i in range(len(borde) - 10):
            w = tuple(borde[i:i + 11])
            if w == (False,) * 4 + patron or w == patron + (False,) * 4:
                puntos += 40
    for y in range(n - 1):
        for x in range(n - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                puntos += 3
    oscuros = sum(sum(f) for f in m)
    total = n * n
    k = (abs(oscuros * 20 - total * 10) + total - 1) // total - 1
    return puntos + max(0, k) * 10


def hacer(texto):
    """texto → [«0101…», …] (1 = oscuro), cuadrado y sin margen; None si no cabe en la versión 10."""
    texto = str(texto or "")
    for v in range(1, MAX_VERSION + 1):
        bits = _bits_datos(texto, v)
        cabe = _capacidad(v) * 8
        if len(bits) <= cabe:
            break
    else:
        return None
    bits += [0] * min(4, cabe - len(bits))
    bits += [0] * (-len(bits) % 8)
    codigos = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    relleno = 0
    while len(codigos) < _capacidad(v):
        codigos.append((0xEC, 0x11)[relleno % 2])
        relleno += 1
    todos = _con_correccion(codigos, v)
    mejor = None
    for k in range(8):
        q = _Matriz(v)
        q.patrones()
        q.datos(todos)
        q.enmascarar(k)
        q.formato(k)
        c = _castigo(q.m)
        if mejor is None or c < mejor[0]:
            mejor = (c, q)
    return ["".join("1" if c else "0" for c in fila) for fila in mejor[1].m]
