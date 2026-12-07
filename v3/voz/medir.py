#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""medir.py · mide el oído y la voz de v3 en el banco de pruebas (no es una prueba de aprobado/suspenso).

Las cifras de la máquina virtual (Apple M4, 4 núcleos) NO son las del PC de destino (doble núcleo de 2012):
sirven para comparar versiones. Cada cifra sale con su condición.

  medir.py oido <corpus> [--tiempo-real] [--final rapido|fiable]   aciertos, falsas alarmas, tiempos
  medir.py cpu-oido <segundos> [--fuente NULO] [--corpus C]       % de CPU del servicio (reposo / con voz)
  medir.py voz                                                     carga, primer audio por frase, tiempo real
  medir.py callar [--salida NULO]                                  lo que tarda en callar
  medir.py cpu-voz <segundos>                                      % de CPU de la voz en reposo
"""
import argparse
import json
import os
import pathlib
import re
import socket
import statistics
import subprocess
import sys
import threading
import time

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import oido as O  # noqa: E402
import voz as V  # noqa: E402

TICK = os.sysconf("SC_CLK_TCK")


def cpu_s(pid):
    """Segundos de CPU de un proceso (todos sus hilos) y de sus hijos directos vivos."""
    total = 0.0
    pids = [pid]
    try:
        for tarea in pathlib.Path(f"/proc/{pid}/task").iterdir():
            pids += [int(h) for h in (tarea / "children").read_text().split()]
    except OSError:
        pass
    for p in pids:
        try:
            campos = pathlib.Path(f"/proc/{p}/stat").read_text().rsplit(")", 1)[1].split()
            total += (int(campos[11]) + int(campos[12])) / TICK
        except (OSError, IndexError):
            pass
    return total


def resumen(nombre, valores, unidad="s"):
    if not valores:
        return f"{nombre}: sin datos"
    v = sorted(valores)
    return (f"{nombre}: mediana {statistics.median(v):.3f} {unidad} · p90 {v[int(0.9 * (len(v) - 1))]:.3f} · "
            f"mín {v[0]:.3f} · máx {v[-1]:.3f} (n={len(v)})")


class NucleoFalso:
    """Un socket con el contrato: acepta clientes y apunta cada evento con su hora."""

    def __init__(self, ruta):
        self.ruta = pathlib.Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.unlink(missing_ok=True)
        self.s = socket.socket(socket.AF_UNIX)
        self.s.bind(str(self.ruta))
        self.s.listen()
        self.eventos, self.clientes = [], []
        threading.Thread(target=self._aceptar, daemon=True).start()

    def _aceptar(self):
        while True:
            c, _ = self.s.accept()
            self.clientes.append(c)
            threading.Thread(target=self._leer, args=(c,), daemon=True).start()

    def _leer(self, c):
        for linea in c.makefile("rb"):
            self.eventos.append((time.monotonic(), json.loads(linea)))

    def mandar(self, **e):
        for c in self.clientes:
            c.sendall((json.dumps(e) + "\n").encode())


# ---------------------------------------------------------------- oído con el corpus
def medir_oido(carpeta, tiempo_real, final, solo_si=False):
    os.environ["MARKAI_OIDO_FINAL"] = final
    carpeta = pathlib.Path(carpeta)
    indice = json.loads((carpeta / "indice.json").read_text())
    if solo_si:
        indice = [i for i in indice if i["clase"] == "si"]
    eventos = []
    base = O.crear(lambda **e: eventos.append((time.monotonic(), e)))
    r = {"si": 0, "despierta_si": 0, "pedido_bien": 0, "pedido_parecido": 0, "pedido_llega": 0, "no": 0, "despierta_no": 0, "pedido_no": 0, "parciales": 0}
    lat_despierto, lat_pedido, fallos, finales, parciales_s = [], [], [], [], []
    for item in indice:
        eventos.clear()
        base.despertador.reiniciar()
        oido = O.Oido(base.mandar, base.despertador, base.vad, base.oir_rapido, base.oir_fiable)
        x = O.leer_wav(carpeta / item["archivo"])
        t0 = time.monotonic()
        O.dar_archivo(oido, x, tiempo_real=tiempo_real)
        finales += list(oido.medidas["final_s"])
        parciales_s += list(oido.medidas["parcial_s"])
        tipos = [e["tipo"] for _, e in eventos]
        pedidos = [e["texto"] for _, e in eventos if e["tipo"] == "pedido"]
        r["parciales"] += tipos.count("oido.parcial")
        if item["clase"] == "si":
            r["si"] += 1
            r["despierta_si"] += "oido.despierto" in tipos
            bien = any(item["espera"] in p.lower() for p in pedidos)
            r["pedido_bien"] += bien
            r["pedido_parecido"] += any(item["espera"] in re.sub(r"\bora\b", "hora", O._sin_tildes(p)) for p in pedidos)
            r["pedido_llega"] += bool(pedidos)
            if not bien:
                fallos.append(f"{item['archivo']}: {tipos} {pedidos}")
            if tiempo_real:
                td = [t for t, e in eventos if e["tipo"] == "oido.despierto"]
                tp = [t for t, e in eventos if e["tipo"] == "pedido"]
                if td and item.get("nombre_fin"):
                    lat_despierto.append(td[0] - (t0 + item["nombre_fin"]))
                if tp:
                    lat_pedido.append(tp[0] - (t0 + item["voz_fin"]))
        else:
            r["no"] += 1
            r["despierta_no"] += "oido.despierto" in tipos
            r["pedido_no"] += bool(pedidos)
            if pedidos:
                fallos.append(f"FALSO {item['archivo']}: {pedidos}")
    print(f"final con «{final}» · {'tiempo real' if tiempo_real else 'lo más rápido posible'}")
    print(f"positivas: «Markai» oído {r['despierta_si']}/{r['si']} · llega un pedido {r['pedido_llega']}/{r['si']} · "
          f"pedido exacto {r['pedido_bien']}/{r['si']} · casi exacto («ke ora es») {r['pedido_parecido']}/{r['si']}")
    print(f"negativas: despierta (KWS) {r['despierta_no']}/{r['no']} · pedido falso {r['pedido_no']}/{r['no']}")
    print(f"vistazos parciales mandados: {r['parciales']}")
    print(resumen("Whisper final (s por frase)", finales))
    print(resumen("Whisper vistazo parcial (s)", parciales_s))
    if tiempo_real:
        print(resumen("fin de «Markai» → oido.despierto (aprox.)", lat_despierto))
        print(resumen("fin de la voz → pedido", lat_pedido))
    for f in fallos:
        print("  ·", f)


# ---------------------------------------------------------------- CPU del servicio
def medir_cpu_oido(segundos, fuente, corpus, clase="si"):
    run = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "markai-medir"
    nucleo = NucleoFalso(run / "nucleo.sock")
    entorno = dict(os.environ, MARKAI_NUCLEO_SOCKET=str(nucleo.ruta), MARKAI_OIDO_FUENTE=fuente,
                   MARKAI_OIDO_FUENTE_ES_SALIDA="1")
    proc = subprocess.Popen([sys.executable, str(AQUI / "oido.py")], env=entorno, stderr=subprocess.DEVNULL)
    time.sleep(8)  # que cargue los modelos y abra el micrófono
    c0, t0 = cpu_s(proc.pid), time.monotonic()
    reproductor = None
    if corpus:
        lista = [str(pathlib.Path(corpus) / i["archivo"]) for i in json.loads((pathlib.Path(corpus) / "indice.json")
                                                                             .read_text()) if i["clase"] == clase]

        def tocar():
            for f in lista:
                if time.monotonic() - t0 > segundos - 3:
                    return
                subprocess.run(["pw-play", "--target", fuente, f], capture_output=True)
        reproductor = threading.Thread(target=tocar, daemon=True)
        reproductor.start()
    time.sleep(segundos)
    c1, t1 = cpu_s(proc.pid), time.monotonic()
    tipos = [e["tipo"] for _, e in nucleo.eventos]
    pct = 100 * (c1 - c0) / (t1 - t0)
    try:
        rss = int(next(l for l in pathlib.Path(f"/proc/{proc.pid}/status").read_text().splitlines()
                       if l.startswith("VmRSS")).split()[1]) // 1024
    except (OSError, StopIteration):
        rss = 0
    que = {"si": "con «Markai, …» seguidos", "no": "con charla ajena seguida (como una tele)"}.get(clase) \
        if corpus else "en reposo (silencio)"
    print(f"oído {que} {segundos} s: {pct:.2f} % de UN núcleo · memoria {rss} MB "
          f"(proceso + pw-record) · eventos: despierto {tipos.count('oido.despierto')}, pedido {tipos.count('pedido')}")
    proc.terminate()
    proc.wait()
    return pct


# ---------------------------------------------------------------- voz
RESPUESTAS = [
    "Son las cinco y media de la tarde.",
    "Listo, he abierto la calculadora.",
    "Mañana en Bogotá habrá nubes y unos dieciocho grados, con lluvia por la tarde.",
    "He encontrado tres documentos que hablan de la factura de octubre.",
    "Claro, te lo explico: primero abre el correo, luego pulsa en redactar y escribe la dirección.",
    "No tengo internet ahora mismo, pero puedo hacerlo cuando vuelva la conexión.",
    "La capital de Colombia es Bogotá.",
    "He creado la nota con el texto que me has dicho.",
    "Tienes dos reuniones hoy, la primera a las diez con el equipo de ventas.",
    "¿Quieres que la instale?",
]


def medir_voz():
    for nombre, crear in (("Kokoro int8 (ef_dora)", lambda: V.Kokoro(hilos=2)),
                          ("Supertonic 3 (F1)", lambda: V.Supertonic(hilos=2))):
        t = time.monotonic()
        try:
            motor = crear()
        except Exception as e:  # noqa: BLE001
            print(nombre, "no carga:", e)
            continue
        carga = time.monotonic() - t
        t = time.monotonic()
        motor.sintetizar("Hola.")
        calentar = time.monotonic() - t
        primeras, rtf = [], []
        for texto in RESPUESTAS:
            primera = V.frases(texto)[0]
            t = time.monotonic()
            x = motor.sintetizar(primera)
            dt = time.monotonic() - t
            primeras.append(dt)
            rtf.append(dt / (len(x) / motor.frecuencia))
        print(f"{nombre}: carga {carga:.2f} s · primera síntesis {calentar:.2f} s")
        print("  " + resumen("primer audio (síntesis de la 1.ª frase)", primeras))
        print("  " + resumen("tiempo real (síntesis / duración; <1 = más rápido que hablar)", rtf, "×"))


def medir_callar(salida):
    if salida:
        os.environ["MARKAI_VOZ_SALIDA"] = salida
    eventos = []
    voz = V.Voz(lambda **e: eventos.append((time.monotonic(), e)))
    voz.listo.wait(120)
    empieza, cortes = [], []
    for i in range(5):
        eventos.clear()
        t = time.monotonic()
        voz.mensaje({"tipo": "decir", "id": f"d{i}", "texto": RESPUESTAS[4] + " " + RESPUESTAS[8]})
        while not any(e["tipo"] == "voz.empieza" for _, e in eventos):
            time.sleep(0.005)
        empieza.append(next(tt for tt, e in eventos if e["tipo"] == "voz.empieza") - t)
        time.sleep(1.2)
        proc = voz.reproductor.proc
        t = time.monotonic()
        voz.mensaje({"tipo": "callar"})
        cortes.append(time.monotonic() - t)
        vivo = proc is not None and proc.poll() is None
        niveles = [tt for tt, e in eventos if e["tipo"] == "voz.nivel"]
        despues = [tt for tt in niveles if tt > t + 0.01]
        print(f"  ronda {i}: flujo de sonido {'VIVO (mal)' if vivo else 'cortado'} · niveles tras callar: {len(despues)} · "
              f"niveles/s mientras hablaba: {len([x for x in niveles if x <= t]) / max(0.01, t - niveles[0]):.1f}")
        time.sleep(0.5)
    print(resumen("decir → voz.empieza (síntesis + adelanto de 0,1 s)", empieza))
    print(resumen("callar → flujo cortado (falta sumar ~1 ciclo de PipeWire, ≤ 40 ms)", cortes))


def medir_cpu_voz(segundos):
    run = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "markai-medir"
    nucleo = NucleoFalso(run / "nucleo.sock")
    proc = subprocess.Popen([sys.executable, str(AQUI / "voz.py")], env=dict(os.environ, MARKAI_NUCLEO_SOCKET=str(nucleo.ruta)),
                            stderr=subprocess.DEVNULL)
    time.sleep(8)
    c0, t0 = cpu_s(proc.pid), time.monotonic()
    time.sleep(segundos)
    pct = 100 * (cpu_s(proc.pid) - c0) / (time.monotonic() - t0)
    proc.terminate()
    proc.wait()
    print(f"voz en reposo {segundos} s: {pct:.2f} % de UN núcleo")


def medir_eco(corpus):
    """«Markai, para» mientras Markai habla, con su voz colándose en el micrófono (eco simulado: lo que suena por el
    altavoz falso entra tal cual en el micrófono falso). Sin cancelador y con el cancelador WebRTC de PipeWire."""
    corpus = pathlib.Path(corpus)
    para = [i["archivo"] for i in json.loads((corpus / "indice.json").read_text())
            if i["clase"] == "si" and i["espera"] == "para" and i["velocidad"] == 1.0]
    eco = subprocess.Popen(["pw-cli", "-m", "load-module", "libpipewire-module-echo-cancel",
                            "{ library.name = aec/libspa-aec-webrtc monitor.mode = false "
                            "aec.args = { webrtc.high_pass_filter = true webrtc.noise_suppression = true "
                            "webrtc.gain_control = true webrtc.voice_detection = false } "
                            "capture.props = { node.name = markai-eco-captura-prueba target.object = markai-prueba-mic "
                            "stream.capture.sink = true node.dont-fallback = true } "
                            "source.props = { node.name = markai-eco-prueba } "
                            "sink.props = { node.name = markai-eco-salida-prueba } "
                            "playback.props = { target.object = markai-prueba-altavoz node.dont-fallback = true } }"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    # el «eco»: el altavoz falso se oye en el micrófono falso, 30 ms tarde (como una sala pequeña)
    lazo = subprocess.Popen(["pw-loopback", "-c", "1", "-m", "[ MONO ]", "-d", "0.03", "-C", "markai-prueba-altavoz",
                             "-P", "markai-prueba-mic", "-i", "{ stream.capture.sink = true node.dont-fallback = true }",
                             "-o", "{ node.dont-fallback = true }"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    run = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "markai-medir"
    texto = ("Hola, soy Markai. Te cuento lo que he encontrado: hay tres documentos sobre la factura de octubre, "
             "uno de ellos es del proveedor de la luz y los otros dos son del agua. Markai puede abrirlos si quieres.")
    os.environ["MARKAI_VOZ_SALIDA"] = "markai-eco-salida-prueba"
    voz = V.Voz(lambda **e: None)
    voz.listo.wait(60)
    casos = [(n, f, s, e, vol) for vol in ("1", "4") for n, f, s, e in
             (("sin cancelador (micrófono crudo)", "markai-prueba-mic", "1", "0"),
              ("con cancelador WebRTC", "markai-eco-prueba", "", "1"))]
    for nombre, fuente, es_salida, con_eco, volumen in casos:
        nucleo = NucleoFalso(run / "nucleo.sock")
        entorno = dict(os.environ, MARKAI_NUCLEO_SOCKET=str(nucleo.ruta), MARKAI_OIDO_FUENTE=fuente,
                       MARKAI_OIDO_FUENTE_ES_SALIDA=es_salida, MARKAI_OIDO_ECO=con_eco)
        proc = subprocess.Popen([sys.executable, str(AQUI / "oido.py")], env=entorno, stderr=subprocess.DEVNULL)
        time.sleep(8)
        nucleo.mandar(tipo="estado", estado="hablo")
        aciertos, autodisparos, cortes, pct_oido = 0, 0, [], []
        for archivo in para:
            nucleo.eventos.clear()
            c0, t0, o0 = cpu_s(eco.pid), time.monotonic(), cpu_s(proc.pid)
            voz.mensaje({"tipo": "decir", "id": "e", "texto": texto})
            time.sleep(2.5)
            subprocess.run(["pw-play", "--volume", volumen, "--target", "markai-prueba-mic", str(corpus / archivo)],
                           capture_output=True)
            t_fin = time.monotonic()
            time.sleep(3)
            tp = [t for t, e in nucleo.eventos if e["tipo"] == "pedido" and e.get("texto") == "para"]
            if tp:
                cortes.append(tp[0] - t_fin)
            voz.callar()
            pct_eco = 100 * (cpu_s(eco.pid) - c0) / (time.monotonic() - t0)
            pct_oido.append(100 * (cpu_s(proc.pid) - o0) / (time.monotonic() - t0))
            pedidos = [e.get("texto") for _, e in nucleo.eventos if e["tipo"] == "pedido"]
            aciertos += "para" in pedidos
            time.sleep(1)
        # su propia voz sola (dice «Markai» dos veces): no debe pararse a sí misma
        nucleo.eventos.clear()
        voz.mensaje({"tipo": "decir", "id": "s", "texto": texto + " " + texto})
        time.sleep(24)
        voz.callar()
        autodisparos = len([e for _, e in nucleo.eventos if e["tipo"] in ("pedido", "oido.despierto")])
        relacion = {"1": "persona 6 dB MÁS BAJA que el eco", "4": "persona 6 dB más alta que el eco"}[volumen]
        print(f"{nombre} ({relacion}): «Markai, para» mientras habla {aciertos}/{len(para)} · su propia voz la despierta "
              f"{autodisparos} veces en ~24 s · CPU del cancelador {pct_eco:.1f} % de un núcleo")
        print("   " + resumen("fin de «para» → pedido «para»", cortes))
        print("   " + resumen("CPU del oído mientras Markai habla", pct_oido, "%"))
        proc.terminate()
        proc.wait()
    eco.terminate()
    eco.wait()
    lazo.terminate()
    lazo.wait()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("que")
    p.add_argument("arg", nargs="?")
    p.add_argument("--tiempo-real", action="store_true")
    p.add_argument("--final", default="fiable")
    p.add_argument("--fuente", default="markai-prueba-mic")
    p.add_argument("--corpus")
    p.add_argument("--salida")
    p.add_argument("--solo-si", action="store_true")
    p.add_argument("--clase", default="si")
    a = p.parse_args()
    if a.que == "oido":
        medir_oido(a.arg, a.tiempo_real, a.final, a.solo_si)
    elif a.que == "cpu-oido":
        medir_cpu_oido(int(a.arg or 60), a.fuente, a.corpus, a.clase)
    elif a.que == "voz":
        medir_voz()
    elif a.que == "callar":
        medir_callar(a.salida)
    elif a.que == "eco":
        medir_eco(a.arg)
    elif a.que == "cpu-voz":
        medir_cpu_voz(int(a.arg or 30))


if __name__ == "__main__":
    main()
