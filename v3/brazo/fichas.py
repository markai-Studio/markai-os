# SPDX-License-Identifier: GPL-3.0-or-later
"""fichas · permisos de un solo uso que el modelo no puede inventar.

El núcleo pide una ficha DESPUÉS del «sí» de la persona (voz o botón). La ficha es un número al azar de 256 bits
que solo existe en la memoria del brazo, atada a: quién la pidió (uid), el verbo y los argumentos exactos.
Vale una vez (se gasta aunque falle) y caduca a los 2 minutos. Nada de ella sale al registro.
"""
import hmac
import secrets
import time

DURACION = 120.0       # segundos
MAX_POR_PERSONA = 16   # fichas vivas a la vez por uid (si se pasan, se tiran las más viejas)


class Fichas:
    def __init__(self, reloj=time.monotonic):
        self.reloj = reloj
        self._vivas = {}  # ficha → (uid, verbo, args_canónicos, caduca)

    def _limpiar(self):
        ahora = self.reloj()
        for f in [f for f, v in self._vivas.items() if v[3] <= ahora]:
            del self._vivas[f]

    def emitir(self, uid, verbo, args_canonicos):
        self._limpiar()
        mias = [f for f, v in self._vivas.items() if v[0] == uid]
        for f in mias[:max(0, len(mias) - MAX_POR_PERSONA + 1)]:
            del self._vivas[f]
        ficha = secrets.token_urlsafe(32)
        self._vivas[ficha] = (uid, verbo, args_canonicos, self.reloj() + DURACION)
        return ficha

    def canjear(self, uid, verbo, args_canonicos, ficha):
        """True solo si la ficha existe, no ha caducado y es de ESE uid para ESE verbo con ESOS argumentos.
        Se gasta siempre: un intento con otros argumentos la quema."""
        if not isinstance(ficha, str) or not ficha:
            return False
        guardada = self._vivas.pop(ficha, None)
        if guardada is None:
            return False
        g_uid, g_verbo, g_args, caduca = guardada
        return (caduca > self.reloj() and g_uid == uid and g_verbo == verbo
                and hmac.compare_digest(g_args.encode(), args_canonicos.encode()))

    def pendientes(self):
        self._limpiar()
        return len(self._vivas)
