#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""oido.py · `markai-oido`: el oído de Markai OS v3. Un proceso que se queda cargado.

Cadena: micrófono (UN flujo de PipeWire siempre abierto, también mientras Markai habla) → anillo de 3 s en memoria →
«Markai» (KWS, ~1 % de un núcleo, lo único que corre en reposo) → al oírlo: `oido.despierto` al momento → detector de
voz (Silero) para saber cuándo acabas → vistazos con el Whisper ligero (`oido.parcial`, solo si la frase empieza por
«Markai») → texto final con el Whisper fiable → `pedido` con `origen: voz`.

Privacidad (reglas de la v2, se mantienen):
- El audio nunca se guarda: vive en memoria y se suelta al acabar la frase.
- El texto de lo que no empieza por «Markai» no se escribe en ningún sitio ni sale del proceso: ni al núcleo, ni a
  la pantalla, ni al registro. Del descarte solo se cuenta cuántos hubo.
- Mientras Markai habla: el micrófono sigue abierto (nada se pierde al acabar), pero sin cancelador de eco el detector
  no se usa (su propia voz lo despertaría). Con el cancelador («markai-eco», ver pipewire-eco.conf) se escucha
  normal y el núcleo decide callarla al recibir `oido.despierto`. Medido el 01/11 en la VM con eco simulado:
  «Markai, para» con las dos voces a la vez NO se detecta de forma fiable (0/7; la vigía con Whisper, 1/7 y
  ~60 % de CPU, va apagada). Parar seguro hoy: el botón del micrófono o la tecla. Falta probarlo en el PC real.

Uso:  oido.py                       (el servicio: micrófono de verdad)
      oido.py --archivo X.wav [--tiempo-real] [--imprimir]   (pruebas sin micrófono)
"""
import argparse
import collections
import difflib
import json
import logging
import os
import pathlib
import queue
import re
import select
import signal
import subprocess
import sys
import threading
import time
import wave

for ruta in os.environ.get("MARKAI_PY", "/usr/lib/markai/voz/py").split(":"):
    if ruta and os.path.isdir(ruta) and ruta not in sys.path:
        sys.path.append(ruta)  # numpy, onnxruntime y sherpa-onnx de la carga de Markai

import numpy as np  # noqa: E402

registro = logging.getLogger("markai.oido")

MUESTREO = 16000
BLOQUE = 512                      # 32 ms
SEG = BLOQUE / MUESTREO
ANILLO = int(3.0 / SEG)           # memoria corta: 3 s (solo RAM)
PREVIO = int(1.5 / SEG)           # al oír «Markai» la frase empieza 1,5 s antes (el propio nombre)
FIN_SILENCIO = float(os.environ.get("MARKAI_OIDO_FIN", "0.8"))   # silencio que cierra la frase (sin Smart Turn)
# Con Smart Turn (fin_de_frase.py): a los 0,25 s de silencio se le pregunta si la frase suena acabada. Si sí, se cierra
# ya; si no («abre… el documento de ayer»), se espera hasta 1,5 s de silencio. Solo se usa si el modelo está instalado
# (no lo está de serie): medido el 01/11 con voces sintéticas, cortó MÁS frases con pausa (9 de 14) que el silencio
# de 0,8 s (4 de 14). Hay que medirlo con voces reales antes de instalarlo.
TURNO_PREGUNTA, TURNO_ESPERA, TURNO_UMBRAL = 0.25, 1.5, 0.5
SOLO_NOMBRE = 1.2                 # tras «Markai», si no sigue nada en 1,2 s, se cierra (y se espera el pedido)
MAXIMO = 15.0                     # una frase dura como mucho 15 s
ESPERA = 8.0                      # tras «Markai» a secas, 8 s para decir el pedido
VISTAZO = 0.9                     # cada cuánto se mira lo que va entendiendo (si el Whisper ligero está libre)
UMBRAL_VOZ = 0.5
# Puerta de silencio: si no suena nada (por debajo del ruido de fondo + 8 dB, o de −55 dBFS), ni se le pasa el audio
# al detector de «Markai». Al volver el sonido se le dan los 0,6 s previos. En una sala callada el oído casi no gasta.
PUERTA = os.environ.get("MARKAI_OIDO_PUERTA", "1") != "0"
SUELO = 10 ** (-55 / 20)
COLA_PUERTA = int(1.5 / SEG)     # sigue abierta 1,5 s tras el último sonido
PREVIO_PUERTA = 19               # 0,6 s

# Cómo oye Whisper el nombre (v2 y medido el 01/11 con voces sintéticas: «Markai», «Marcai», «Marca y», «Mark ai»…).
NOMBRE = re.compile(r"(oye\s+)?(markai|marcai|markay|marcay|mark\s?ai|mar\s?kai|marca\s?(?:y|i|ahi|ai)|macai|marki)\b"
                    r"[\s,.:;!¡?¿]*", re.IGNORECASE)
PARAR = re.compile(r"^(para|paras|parate|para ya|calla|callate|basta|stop|silencio|ya|ya esta|vale ya|detente)\b", re.I)

# Rama idioma-en (14/12): en inglés Whisper oye el nombre también como «Mark eye», «Marky», «Mark I» y se dice
# «hey Markai»; y para callarlo, «stop», «be quiet», «enough»… El español queda exactamente como estaba.
if (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower() == "en":
    NOMBRE = re.compile(r"((?:oye|hey|hi|ok|okay)\s+)?(markai|marcai|markay|marcay|mark\s?ai|mar\s?kai|mark\s?(?:eye|i|aye)|"
                        r"marky|markie|marqui|macai|marki)\b[\s,.:;!¡?¿]*", re.IGNORECASE)
    PARAR = re.compile(r"^(stop|stop it|stop talking|be quiet|quiet|shut up|enough|that's enough|cancel|never mind|"
                       r"para|calla|basta|silencio)\b", re.I)
elif (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower() == "it":
    # Rama idioma-it: Whisper oye el nombre en italiano como «Markai», «Marcai», «Mark ai», «Marki»; y para callarlo,
    # «basta», «fermati», «stop», «annulla», «smettila»… (el español queda exactamente como estaba).
    NOMBRE = re.compile(r"((?:ehi|ei|ciao|ok|okay|oh|oye)\s+)?(markai|marcai|markay|marcay|mark\s?ai|mar\s?kai|"
                        r"marca\s?(?:y|i|ai)|mark\s?(?:eye|i|aye)|marky|markie|marki|macai)\b[\s,.:;!¡?¿]*", re.IGNORECASE)
    PARAR = re.compile(r"^(stop|basta|ora basta|fermati|fermo|ferma|smettila|annulla|zitta|zitto|silenzio|"
                       r"lascia stare|lascia perdere|para|calla)\b", re.I)


def _sin_tildes(texto):
    return texto.lower().translate(str.maketrans("áéíóúü", "aeiouu"))


def buscar_nombre(texto, primeras=3):
    """¿Dónde acaba «Markai» en el texto? Solo se busca en las 3 primeras palabras. None si no está.
    Primero las formas conocidas; después, una palabra muy parecida (≥ 0,8 con «markai»; «marcas» o «mercado» no)."""
    m = NOMBRE.search(_sin_tildes(texto))
    if m and len(texto[:m.start()].split()) < primeras:
        return m.end()
    palabras = list(re.finditer(r"[\wáéíóúüñ]+", texto, re.IGNORECASE))[:primeras]
    for i, p in enumerate(palabras):
        if difflib.SequenceMatcher(None, _sin_tildes(p.group()), "markai").ratio() >= 0.8:
            fin = p.end()
            return fin + len(re.match(r"[\s,.:;!¡?¿]*", texto[fin:]).group())
    return None


def pide_parar(texto):
    """¿Dice «Markai, para» (o «calla», «basta»…) en cualquier sitio? Mientras Markai habla, lo de antes del nombre
    suele ser su propia voz colándose en el micrófono: por eso aquí no se exige que el nombre vaya al principio."""
    t = _sin_tildes(texto)
    for m in NOMBRE.finditer(t):
        if PARAR.match(t[m.end():].lstrip(" ,.;:!¡?¿")):
            return True
    palabras = re.findall(r"[a-zñ]+", t)
    return any(difflib.SequenceMatcher(None, a, "markai").ratio() >= 0.8 and PARAR.match(b)
               for a, b in zip(palabras, palabras[1:]))


def limpiar_pedido(texto):
    return texto.strip(" \t,.;:¡!¿?").strip()


class Oido:
    """La lógica, sin micrófono: se le dan bloques de 32 ms (`bloque`) y mensajes del núcleo (`mensaje`).
    `mandar(**evento)` va al núcleo. `oir_rapido`/`oir_fiable`: audio → texto (los Whisper cargados)."""

    def __init__(self, mandar, despertador, vad, oir_rapido, oir_fiable, reloj=time.monotonic, hay_eco=False,
                 en_hilo=True, con_vigia=None, fin_de_frase=None):
        self.mandar, self.despertador, self.vad = mandar, despertador, vad
        self.fin_de_frase = fin_de_frase  # Smart Turn (o None: solo silencio)
        self.oir_rapido, self.oir_fiable, self.reloj = oir_rapido, oir_fiable, reloj
        self.hay_eco = hay_eco
        self.con_vigia = os.environ.get("MARKAI_OIDO_VIGIA") == "1" if con_vigia is None else con_vigia
        self.candado = threading.RLock()
        self.anillo = collections.deque(maxlen=ANILLO)
        self.estado = "reposo"          # reposo | escucho | espero
        self.markai_habla = False       # el núcleo dice «hablo»
        self.gen = 0                    # número de frase (para tirar vistazos viejos)
        self.descartadas = 0
        self.ocupado = threading.Event()  # el trabajador está con algo
        self.trabajos = queue.Queue()
        self.en_hilo = en_hilo
        self.medidas = collections.defaultdict(lambda: collections.deque(maxlen=200))  # solo números, para pruebas
        self.ruido, self.abierta = SUELO, 0  # ruido de fondo (RMS) y bloques que le quedan abierta a la puerta
        self.vigia, self.vigia_n = collections.deque(maxlen=int(2.5 / SEG)), 0  # «Markai, para» mientras habla
        self.ultimo_para = -10.0
        self._nuevo_turno()
        if en_hilo:
            threading.Thread(target=self._trabajar, name="oido-whisper", daemon=True).start()

    # ---- entradas ----
    def mensaje(self, evento):
        tipo = evento.get("tipo")
        if tipo == "estado":
            with self.candado:
                self.markai_habla = evento.get("estado") == "hablo"
                self.vigia.clear()
                self.vigia_n = 0
        elif tipo == "escuchar" or (tipo == "escucha" and evento.get("accion") == "empieza"):  # «pulsa y habla»
            with self.candado:
                if self.estado == "reposo":
                    self._empezar(pulsado=True)

    def bloque(self, x):
        with self.candado:
            self.anillo.append(x)
            if self.estado == "reposo":
                if self.markai_habla:
                    if self.con_vigia:
                        self._vigilar(x)
                    if not self.hay_eco:
                        return  # sin cancelador, el detector oiría su propia voz (y con dos voces falla igual)
                if not self._suena(x):
                    return  # silencio: el detector descansa
                if self.despertador.oir(x):
                    self._empezar(pulsado=False)
                return
            self._escuchar(x)

    def _vigilar(self, x):
        """Mientras Markai habla: el detector de «Markai» falla con dos voces a la vez (medido el 01/11: 0 de 7 con
        su voz colándose en el micrófono). La vigía pasa los últimos 2,5 s por el Whisper ligero cada ~0,6 s y solo
        busca «Markai, para». Nada de lo que oye sale de aquí salvo ese «para».
        APAGADA de serie (MARKAI_OIDO_VIGIA=1 la enciende): en la VM acertó 1 de 7 y gastó ~60 % de un núcleo
        mientras Markai hablaba. Queda para probarla en el PC real con micrófono de verdad."""
        self.vigia.append(x)
        self.vigia_n += 1
        if self.vigia_n * SEG >= 0.6 and not self.ocupado.is_set() and self.trabajos.empty():
            self.vigia_n = 0
            self._encargar(("vigia", self.gen, np.concatenate(self.vigia), {"solo_para": True, "avisado": False}))

    def _suena(self, x):
        """Puerta de silencio (ver PUERTA). Devuelve si el detector de «Markai» tiene que oír este bloque."""
        if not PUERTA:
            return True
        rms = float(np.sqrt(np.dot(x, x) / len(x)))
        if rms < self.ruido:
            self.ruido = rms
        else:
            self.ruido += (rms - self.ruido) * 0.001  # sube despacio (~30 s): una voz no lo mueve
        if rms > max(SUELO, self.ruido * 2.5):
            if self.abierta == 0:  # vuelve el sonido: el detector empieza limpio con lo de justo antes
                self.despertador.reiniciar()
                for previo in list(self.anillo)[-PREVIO_PUERTA - 1:-1]:
                    self.despertador.oir(previo)
            self.abierta = COLA_PUERTA
            return True
        if self.abierta > 0:
            self.abierta -= 1
            return True
        return False

    # ---- estados ----
    def _nuevo_turno(self):
        self.frase, self.silencio, self.voz_vista, self.ult_vistazo = [], 0, False, 0.0
        self.pulsado = self.solo_para = self.avisado = self.confirmado = self.turno_acabado = False
        self.inicio = self.reloj()

    def _empezar(self, pulsado):
        self.gen += 1
        self._nuevo_turno()
        self.estado, self.pulsado = "escucho", pulsado
        self.solo_para = self.markai_habla and not self.hay_eco and not pulsado
        registro.debug("«Markai» oído (pulsado=%s, solo «para»=%s)", pulsado, self.solo_para)
        if not self.solo_para:
            self.mandar(tipo="oido.despierto")  # la esfera reacciona ya; el resto llega después
            self.avisado = True
            self.medidas["despierto"].append(self.reloj())
        if not pulsado:
            self.frase = list(self.anillo)[-PREVIO:]
        self.vad.reiniciar()

    def _escuchar(self, x):
        self.frase.append(x)
        voz = self.vad.prob(x) > UMBRAL_VOZ
        if voz:
            self.voz_vista, self.silencio = True, 0
        else:
            self.silencio += 1
        dur = len(self.frase) * SEG
        if self.estado == "espero" and not self.voz_vista:
            self.frase = self.frase[-10:]  # aún no habla: solo 0,3 s previos
            if self.reloj() - self.inicio > ESPERA:
                self._acabar_sin_nada()
            return
        silencio = self.silencio * SEG
        fin = 0.5 if self.solo_para else FIN_SILENCIO  # «para» es una palabra: no hace falta esperar tanto
        if self.fin_de_frase is not None and self.voz_vista and not self.solo_para:
            if self.silencio == int(TURNO_PREGUNTA / SEG):
                t = self.reloj()
                self.turno_acabado = self.fin_de_frase.completa(np.concatenate(self.frase)) >= TURNO_UMBRAL
                self.medidas["turno_s"].append(self.reloj() - t)
            fin = TURNO_PREGUNTA if self.turno_acabado else TURNO_ESPERA
        if voz:
            self.turno_acabado = False
        if (self.voz_vista and silencio >= fin) or dur >= MAXIMO or \
                (not self.voz_vista and self.estado == "escucho" and silencio >= (4.0 if self.pulsado else SOLO_NOMBRE)):
            self._terminar()
        elif dur - self.ult_vistazo >= (0.5 if self.solo_para else VISTAZO) and not self.ocupado.is_set() \
                and self.trabajos.empty():
            self.ult_vistazo = dur
            self._encargar(("parcial", self.gen, np.concatenate(self.frase), self._contexto()))

    def _contexto(self):
        return {"pulsado": self.pulsado, "espero": self.estado == "espero", "solo_para": self.solo_para,
                "avisado": self.avisado, "fin": self.reloj()}

    def _terminar(self):
        if self.pulsado and not self.voz_vista:
            return self._acabar_sin_nada()  # pulsó y no dijo nada: ni se pasa el silencio a Whisper
        audio = np.concatenate(self.frase) if self.frase else np.zeros(0, np.float32)
        ctx = self._contexto()
        self.gen += 1
        self.estado = "reposo"
        self.frase = []
        self.despertador.reiniciar()
        self.medidas["fin_frase"].append(ctx["fin"])
        self._encargar(("final", self.gen, audio, ctx))

    def _acabar_sin_nada(self):
        self.gen += 1
        self.estado = "reposo"
        self.frase = []
        self.mandar(tipo="oido.nada")

    # ---- el trabajador (Whisper) ----
    def _encargar(self, trabajo):
        if self.en_hilo:
            self.trabajos.put(trabajo)
        else:
            self._hacer(trabajo)

    def _trabajar(self):
        while True:
            trabajo = self.trabajos.get()
            self.ocupado.set()
            try:
                self._hacer(trabajo)
            except Exception:
                registro.exception("fallo al pasar a texto")  # sin el texto: solo que falló
                if trabajo[0] == "final" and trabajo[3]["avisado"]:
                    self.mandar(tipo="oido.nada")
            finally:
                self.ocupado.clear()

    def _hacer(self, trabajo):
        clase, gen, audio, ctx = trabajo
        if clase == "vigia":
            t = self.reloj()
            texto = self.oir_rapido(audio)
            self.medidas["vigia_s"].append(self.reloj() - t)
            if pide_parar(texto):
                with self.candado:
                    self.vigia.clear()
                self._pedido("para", ctx)
            return
        if clase == "parcial":
            if gen != self.gen:
                return
            t = self.reloj()
            texto = self.oir_rapido(audio)
            self.medidas["parcial_s"].append(self.reloj() - t)
            with self.candado:
                if gen != self.gen:
                    return
                if ctx["solo_para"]:  # mientras habla: «Markai, para» corta en cuanto se ve, sin esperar al final
                    if pide_parar(texto):
                        self.gen += 1
                        self.estado, self.frase = "reposo", []
                        self.despertador.reiniciar()
                        self._pedido("para", ctx)
                    return
                if ctx["pulsado"] or ctx["espero"]:
                    resto = texto[buscar_nombre(texto) or 0:]
                else:
                    corte = buscar_nombre(texto)
                    if corte is None:
                        return  # aún no parece «Markai»: no se enseña nada (privacidad)
                    self.confirmado, resto = True, texto[corte:]
                resto = limpiar_pedido(resto)
                if resto:
                    self.mandar(tipo="oido.parcial", texto=resto)
            return
        t = self.reloj()
        # Mientras habla (sin cancelador de eco) solo se busca «para»: con el Whisper ligero basta y corta antes.
        oir = self.oir_rapido if ctx["solo_para"] else self.oir_fiable
        texto = oir(audio) if len(audio) else ""
        self.medidas["final_s"].append(self.reloj() - t)
        self._decidir(texto, ctx)

    def _decidir(self, texto, ctx):
        if ctx["solo_para"]:
            if pide_parar(texto):
                self._pedido("para", ctx)
            else:
                self._descartar(ctx)
            return
        corte = buscar_nombre(texto)
        if ctx["pulsado"] or ctx["espero"]:
            pedido = limpiar_pedido(texto[corte or 0:])
        elif corte is None:
            self._descartar(ctx)  # no era para Markai: el texto se olvida aquí mismo
            return
        else:
            pedido = limpiar_pedido(texto[corte:])
        if not pedido:
            if ctx["pulsado"] or ctx["espero"]:
                self.mandar(tipo="oido.nada")
                return
            with self.candado:  # «Markai» a secas: el pedido viene en la frase siguiente, sin nombre
                if self.estado == "reposo":
                    self.gen += 1
                    self._nuevo_turno()
                    self.estado, self.avisado = "espero", True
                    desde = max(1, int((self.reloj() - ctx["fin"]) / SEG) + 10)
                    self.frase = list(self.anillo)[-desde:]
                    self.voz_vista = False
                    self.vad.reiniciar()
            return
        self._pedido(pedido, ctx)

    def _pedido(self, pedido, ctx):
        if pedido == "para":  # la vigía y el detector pueden oír el mismo «para»: uno basta
            if self.reloj() - self.ultimo_para < 3.0:
                return
            self.ultimo_para = self.reloj()
        self.medidas["pedido"].append(self.reloj())
        if os.environ.get("MARKAI_DEPURAR"):
            registro.info("para Markai · «%s»", pedido)  # solo en pruebas; y solo lo que era para Markai
        self.mandar(tipo="pedido", texto=pedido, origen="voz")

    def _descartar(self, ctx):
        self.descartadas += 1
        registro.debug("frase descartada (%d en total)", self.descartadas)
        if ctx["avisado"]:
            self.mandar(tipo="oido.nada")

    def esperar_trabajos(self, tope=60.0):
        """Para las pruebas: espera a que el Whisper acabe lo pendiente."""
        limite = time.monotonic() + tope
        while (not self.trabajos.empty() or self.ocupado.is_set()) and time.monotonic() < limite:
            time.sleep(0.01)


# ---------------------------------------------------------------- el micrófono
def _pactl_json(*args):
    hecho = subprocess.run(["pactl", "--format=json", *args], capture_output=True, text=True, timeout=5)
    return json.loads(hecho.stdout or "[]")


def elegir_fuente():
    """(nombre, es_salida). Orden: MARKAI_OIDO_FUENTE → el micrófono sin eco de Markai → el micrófono por defecto →
    cualquier micrófono de verdad. Nunca el «monitor» de los altavoces (Markai se oiría a sí misma), salvo que se
    pida a propósito para pruebas (MARKAI_OIDO_FUENTE_ES_SALIDA=1: un altavoz falso hace de micrófono)."""
    fija = os.environ.get("MARKAI_OIDO_FUENTE")
    if fija:
        return fija, bool(os.environ.get("MARKAI_OIDO_FUENTE_ES_SALIDA"))
    try:
        nombres = [f["name"] for f in _pactl_json("list", "sources")
                   if not f.get("name", "").endswith(".monitor")
                   and (f.get("properties") or {}).get("device.class") != "monitor"]
        if "markai-eco" in nombres:
            return "markai-eco", False
        defecto = subprocess.run(["pactl", "get-default-source"], capture_output=True, text=True, timeout=5).stdout.strip()
        if defecto in nombres:
            return defecto, False
        return (nombres[0], False) if nombres else (None, False)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None, False


class Microfono:
    """Un `pw-record` que se queda abierto y entrega bloques de 32 ms por una tubería. Si el micrófono cambia o
    desaparece, se entera por los avisos de PipeWire (`pactl subscribe`), sin preguntar en bucle."""

    def __init__(self, al_bloque, al_elegir=lambda fuente: None, necesita_silencio=lambda: False,
                 al_faltar=lambda falta: None):
        self.al_bloque, self.al_elegir, self.necesita_silencio = al_bloque, al_elegir, necesita_silencio
        self.al_faltar = al_faltar  # avisa al núcleo: True si no hay micrófono, False cuando vuelve
        self.grabadora, self.fuente = None, None
        self.cambio = threading.Event()
        self.sin_micro_dicho = False

    def _avisos(self):
        while True:
            try:
                proc = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True,
                                        stderr=subprocess.DEVNULL)
            except OSError:
                return
            for linea in proc.stdout:
                if " on source " in linea or " on server" in linea:
                    if "'new'" in linea or "'remove'" in linea or "server" in linea:
                        nueva, _ = elegir_fuente()
                        if nueva != self.fuente:
                            self.cambio.set()
                            if self.grabadora:
                                self.grabadora.terminate()
            proc.wait()
            time.sleep(2)  # PipeWire se reinició: se vuelve a suscribir

    def _leer(self, fd):
        """Bloques de 32 ms de la tubería. Si el micrófono deja de mandar (un micro USB que se duerme, una fuente
        suspendida), a los 0,25 s se rellena con silencio: así una frase a medias se cierra igual y no se queda
        esperando a que vuelva a sonar algo."""
        tam, resto, ultimo = BLOQUE * 2, b"", time.monotonic()
        while True:
            listo, _, _ = select.select([fd], [], [], 0.25)
            if not listo:
                if self.necesita_silencio():
                    falta = int((time.monotonic() - ultimo) / SEG)
                    for _ in range(falta):
                        self.al_bloque(np.zeros(BLOQUE, np.float32))
                    ultimo += falta * SEG
                else:
                    ultimo = time.monotonic()
                continue
            datos = os.read(fd, 65536)
            if not datos:
                return
            resto += datos
            ultimo = time.monotonic()
            while len(resto) >= tam:
                self.al_bloque(np.frombuffer(resto[:tam], "<i2").astype(np.float32) / 32768)
                resto = resto[tam:]

    def vivir(self):
        threading.Thread(target=self._avisos, name="oido-avisos", daemon=True).start()
        while True:
            self.cambio.clear()
            self.fuente, es_salida = elegir_fuente()
            if not self.fuente:
                if not self.sin_micro_dicho:
                    registro.warning("no hay micrófono; se espera a que aparezca uno")
                    self.sin_micro_dicho = True
                    self.al_faltar(True)
                self.cambio.wait()  # despierta solo cuando PipeWire avisa de un micrófono nuevo
                continue
            if self.sin_micro_dicho:
                self.al_faltar(False)
            self.sin_micro_dicho = False
            self.al_elegir(self.fuente)
            props = "{ node.dont-fallback = true node.dont-reconnect = true media.role = Communication " \
                    "node.name = markai-oido node.description = \"Oído de Markai\"" + \
                    (" stream.capture.sink = true" if es_salida else "") + " }"
            registro.info("escuchando de %s", self.fuente)
            self.grabadora = subprocess.Popen(
                ["pw-record", "-P", props, "--target", self.fuente, "--raw", "--rate", str(MUESTREO), "--channels", "1",
                 "--format", "s16", "--latency", "32ms", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self._leer(self.grabadora.stdout.fileno())
            self.grabadora.wait()
            self.grabadora = None
            if not self.cambio.is_set():
                time.sleep(1)  # se cortó sin aviso (PipeWire reiniciando): un respiro y se vuelve a abrir


# ---------------------------------------------------------------- arranque
def leer_wav(ruta):
    """WAV → float32 16 kHz mono (pruebas)."""
    with wave.open(str(ruta)) as w:
        datos = w.readframes(w.getnframes())
        frec, canales, ancho = w.getframerate(), w.getnchannels(), w.getsampwidth()
    x = np.frombuffer(datos, "<i2" if ancho == 2 else "<i4").astype(np.float32) / (32768 if ancho == 2 else 2 ** 31)
    if canales > 1:
        x = x.reshape(-1, canales).mean(axis=1)
    if frec != MUESTREO:
        n = int(len(x) * MUESTREO / frec)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def dar_archivo(oido, x, tiempo_real=False, cola_silencio=2.5):
    """Mete un audio en el oído como si llegara del micrófono (bloques de 32 ms)."""
    x = np.concatenate([x, np.zeros(int(cola_silencio * MUESTREO), np.float32)])
    inicio = time.monotonic()
    for i in range(0, len(x) - BLOQUE + 1, BLOQUE):
        if tiempo_real:
            espera = inicio + (i + BLOQUE) / MUESTREO - time.monotonic()
            if espera > 0:
                time.sleep(espera)
        oido.bloque(x[i:i + BLOQUE])
    oido.esperar_trabajos()


def crear(mandar, hay_eco=False, en_hilo=True):
    import despertador
    import stt
    rapido = stt.cargar(rapido=True)
    final = os.environ.get("MARKAI_OIDO_FINAL", "fiable")
    fiable = rapido if final == "rapido" else stt.cargar(rapido=False)
    turno = None
    modelo_turno = pathlib.Path(os.environ.get("MARKAI_FIN_DE_FRASE", "/usr/lib/markai/oido/smart-turn-v3.2-cpu.onnx"))
    if modelo_turno.is_file():
        import fin_de_frase
        turno = fin_de_frase.FinDeFrase(modelo_turno)
    return Oido(mandar, despertador.cargar_despertador(), despertador.cargar_vad(),
                lambda a: rapido.oir(a, rapido=True), lambda a: fiable.oir(a), hay_eco=hay_eco, en_hilo=en_hilo,
                fin_de_frase=turno)


def main():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    p = argparse.ArgumentParser(description="El oído de Markai OS")
    p.add_argument("--archivo", help="un .wav hace de micrófono (pruebas)")
    p.add_argument("--tiempo-real", action="store_true", help="con --archivo: al ritmo real")
    p.add_argument("--imprimir", action="store_true", help="los eventos a la salida estándar, sin núcleo")
    a = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if os.environ.get("MARKAI_DEPURAR") else logging.INFO,
                        format="%(name)s: %(message)s")
    import canal

    if a.imprimir:
        def mandar(**e):
            print(json.dumps(e, ensure_ascii=False), flush=True)
        linea = None
    else:
        oido_ref = []
        linea = canal.Canal("oido", lambda e: oido_ref[0].mensaje(e))
        mandar = linea.mandar
    oido = crear(mandar)
    if linea is not None:
        oido_ref.append(oido)
        linea.arrancar()
    if a.archivo:
        dar_archivo(oido, leer_wav(a.archivo), tiempo_real=a.tiempo_real)
        time.sleep(0.2)
        return 0
    # Ctrl+Alt+Espacio (si el atajo manda una señal en vez de pasar por el núcleo): «pulsa y habla»
    signal.signal(signal.SIGUSR1, lambda *_: oido.mensaje({"tipo": "escuchar"}))
    Microfono(oido.bloque, lambda fuente: setattr(oido, "hay_eco", fuente == "markai-eco" or
                                                 os.environ.get("MARKAI_OIDO_ECO") == "1"),
              lambda: oido.estado != "reposo",
              lambda falta: mandar(tipo="oido.sin_micro", falta=falta)).vivir()


if __name__ == "__main__":
    sys.exit(main())
