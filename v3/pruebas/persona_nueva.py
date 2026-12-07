# SPDX-License-Identifier: GPL-3.0-or-later
"""La puerta de salida: una persona nueva usa Markai desde el primer segundo.

Reproduce lo que rompió la versión 2 en el Asus:
  1. Arranque en frío: desde t=0 manda un pedido cada segundo mientras el
     núcleo arranca, sin wifi y con la IA local todavía cargando
     (primero no escucha, luego contesta 503 «cargando», luego bien).
  2. Persona nueva: con internet ya, cada frase una a una, midiendo los
     tiempos del contrato (reacción ≤ 200 ms, rápido ≤ 1 s, nube ≤ 2 s,
     nunca > 1 s sin cambio visible, siempre una respuesta final).
  3. Reposo: el núcleo quieto no gasta CPU (nada pregunta en bucle).
En todo momento: ninguna frase prohibida (Errno, Traceback, urlopen,
Connection, HTTP, None, Exception, JSON, trazas, inglés técnico…) llega
a la cara ni a la voz, y nadie vuelve a preguntar el nombre.

Uso:  python3 persona_nueva.py [--minimo | --nucleo "orden"] [--rampa 20]
"""

import argparse
import re
import sys
import threading
import time

from comun import (Cliente, Diario, Escenario, ProveedorFalso, Resultado, REACCION_MAX, HUECO_MAX,
                   argumentos_comunes, comando_nucleo, es_final, es_visible, esperar_reposo,
                   imprimir_resumen, medir_pedido, no_arranca, revisar_diario, revisar_pedido)

PEGADO = ("Hola Markai, te pego el acta de la reunión de vecinos para que me digas lo más importante. "
          "Se habló del ascensor, de la limpieza de la escalera, de la derrama y de las plantas del patio. ")
PEGADO = (PEGADO * 60)[:5000]

FRASES = [
    "hola",
    "qué puedes hacer",
    "abre la calculadora",
    "cuánto es 15 por 12",
    "revisa los controladores",
    "flor azul martes cuchara volando despacio",
    "",
    PEGADO,
    "🙂🚀 ¿me ayudas con esto? 🎉",
]
RAPIDAS = {"hola", "qué puedes hacer", "abre la calculadora", "cuánto es 15 por 12"}
ESPERA_ARRANQUE = re.compile(r"\s*dame un momento", re.IGNORECASE)
PIDE_NOMBRE = re.compile(r"c[oó]mo te llamas|tu nombre|c[oó]mo quieres que te llame", re.IGNORECASE)


def nombre_corto(texto):
    if texto == "":
        return "«» (vacío)"
    if len(texto) > 40:
        return f"«{texto[:25]}…» ({len(texto)} letras)"
    return f"«{texto}»"


def revisar_nombre(r, diario, desde=0.0):
    for e in diario.desde(desde, "cara"):
        d = e.datos or {}
        if d.get("tipo") == "tarjeta" and PIDE_NOMBRE.search(d.get("texto") or ""):
            r.falla(f"vuelve a preguntar el nombre sin que nadie lo pida: «{d.get('texto')[:60]}»")
            return


# ---------------------------------------------------------------------------
def socket_propio(orden, guardar):
    """Sin systemd: cuánto tarda el núcleo en abrir su socket él solo (dato, no veredicto)."""
    esc = Escenario(orden, [], guardar=guardar, conectar=False)
    try:
        return esc.nucleo.esperar_socket(15)
    finally:
        esc.cerrar()


def rampa_en_frio(orden, segundos, guardar, activacion=True):
    como = "socket abierto por systemd" if activacion else "sin systemd: el núcleo abre su socket"
    r = Resultado(f"Arranque en frío: un pedido cada segundo durante {segundos} s desde t=0 "
                  f"(sin wifi, IA local cargando; {como})")
    nube = ProveedorFalso("nube", espera=1.2, encendido=False)          # sin wifi al principio
    local = ProveedorFalso("local", espera=1.5, local=True, encendido=False)
    esc = Escenario(orden, [nube, local], guardar=guardar, conectar=False, activacion=activacion)

    def motor_local():
        # la IA local: 3 s sin escuchar, luego «cargando» (503), a los 8 s bien
        time.sleep(max(0.0, esc.nucleo.t0 + 3 - time.monotonic()))
        local.modo = "503"
        local.encender()
        time.sleep(max(0.0, esc.nucleo.t0 + 8 - time.monotonic()))
        local.modo = "sano"
    threading.Thread(target=motor_local, daemon=True).start()
    diario, cara, voz = esc.diario, esc.cara, esc.voz
    t0 = esc.nucleo.t0
    enviados = []        # (t, texto, entregado)
    try:
        conectado = False
        for k in range(segundos):
            objetivo = t0 + k
            while time.monotonic() < objetivo:
                time.sleep(0.005)
            if not conectado:
                conectado = cara.conectar(timeout=0.3)
                if conectado:
                    voz.conectar(timeout=0.3)
                    r.nota(f"el socket aceptó a los {time.monotonic() - t0:.2f} s")
            texto = FRASES[k % len(FRASES)]
            if conectado and cara.vivo:
                enviados.append((cara.pedido(texto), texto, True))
            else:
                enviados.append((time.monotonic(), texto, False))
        fin_rampa = time.monotonic()

        # --- que se vacíe la cola (máx. 90 s) ---
        no_vacios = [e for e in enviados if e[2] and e[1].strip()]

        def finales():
            # «Dame un momento, estoy terminando de arrancar» (frase del contrato) es un aviso de espera:
            # vale como primera respuesta, pero el pedido se tiene que atender después.
            return [e for e in diario.desde(t0, "cara") if es_final(e)
                    and not ESPERA_ARRANQUE.match((e.datos or {}).get("texto") or "")]
        diario.esperar(lambda: len(finales()) >= len(no_vacios) and diario.ultimo_estado("cara") == "reposo", 90)
        diario.esperar(lambda: False, 1.0)

        # --- 1. el socket tiene que estar desde el primer segundo ---
        perdidos = [e for e in enviados if not e[2]]
        if perdidos:
            r.falla(f"{len(perdidos)} pedidos ni siquiera llegaron (el socket no existía o rechazó): "
                    f"el primero a t={perdidos[0][0] - t0:.1f} s, el último a t={perdidos[-1][0] - t0:.1f} s. "
                    "La cara habría pintado «Connection refused» o nada")
        if not esc.nucleo.vivo():
            r.falla(f"el núcleo se murió durante el arranque (registro: {esc.nucleo.ultimas_lineas(3)[:200]})")

        # --- 2. cada pedido: eco y estado en ≤ 200 ms ---
        ecos_usados = set()
        lentos, sin_eco = [], []
        for t, texto, ok in enviados:
            if not ok or not texto.strip():
                continue
            eco = None
            for i, e in enumerate(diario.eventos):
                d = e.datos or {}
                eco_txt = (d.get("texto") or "").strip().rstrip("…").rstrip(".").strip()
                if (e.t >= t and e.para == "cara" and d.get("tipo") == "eco" and i not in ecos_usados
                        and eco_txt and texto.strip().startswith(eco_txt)):
                    eco = (i, e.t - t)
                    break
            if eco is None:
                sin_eco.append(f"{nombre_corto(texto)} a t={t - t0:.0f} s")
                continue
            ecos_usados.add(eco[0])
            previo = diario.ultimo_estado("cara", hasta=t)
            movido = any((e.datos or {}).get("tipo") == "estado" and (e.datos or {}).get("estado") != "reposo"
                         for e in diario.desde(t, "cara") if e.t <= t + REACCION_MAX)
            estado = "cambia" if movido else previo
            if eco[1] > REACCION_MAX or not (movido or previo not in (None, "reposo")):
                lentos.append(f"{nombre_corto(texto)} a t={t - t0:.0f} s ({eco[1] * 1000:.0f} ms, estado {estado})")
        if sin_eco:
            r.falla(f"{len(sin_eco)} pedidos sin «eco» (no se ve que los ha oído): " + "; ".join(sin_eco[:4]))
        if lentos:
            r.falla(f"{len(lentos)} pedidos sin reacción en ≤ 200 ms: " + "; ".join(lentos[:4]))

        # --- 3. todos con respuesta final ---
        nf = len(finales())
        if nf < len(no_vacios):
            r.falla(f"solo {nf} respuestas finales para {len(no_vacios)} pedidos entregados "
                    f"(se quedaron sin contestar o se colgó; esperé hasta {time.monotonic() - fin_rampa:.0f} s tras la rampa)")
        if diario.ultimo_estado("cara") != "reposo":
            r.falla(f"al final no vuelve a «reposo» (se queda en «{diario.ultimo_estado('cara')}»)")

        # --- 4. nunca > 1 s sin cambio visible mientras trabaja ---
        hueco, donde, ultimo, trabajando = 0.0, "", None, False
        for e in diario.desde(t0):
            d = e.datos or {}
            if e.para == "cara" and d.get("tipo") == "estado":
                if trabajando and ultimo is not None and e.t - ultimo > hueco:
                    hueco, donde = e.t - ultimo, f"a t={ultimo - t0:.1f} s"
                trabajando = d.get("estado") not in ("reposo", "permiso")
                ultimo = e.t
                continue
            if es_visible(e):
                if trabajando and ultimo is not None and e.t - ultimo > hueco:
                    hueco, donde = e.t - ultimo, f"a t={ultimo - t0:.1f} s"
                ultimo = e.t
        # pedidos enviados en reposo que no movieron nada en 1 s también son hueco
        for t, texto, ok in enviados:
            if ok and texto.strip():
                sig = [e for e in diario.desde(t) if es_visible(e)]
                if not sig or sig[0].t - t > HUECO_MAX:
                    espera = (sig[0].t - t) if sig else 99
                    if espera > hueco:
                        hueco, donde = espera, f"tras el pedido de t={t - t0:.0f} s"
        if hueco > HUECO_MAX:
            r.falla(f"{hueco:.1f} s sin ningún cambio visible mientras trabaja ({donde})")

        revisar_diario(r, diario)
        revisar_nombre(r, diario)
        r.nota(f"{len(enviados)} pedidos enviados, {len(enviados) - len(perdidos)} entregados, {len(finales())} respuestas finales")
        llego = [e for e in diario.desde(t0, "cara") if (e.datos or {}).get("tipo") == "listo"]
        if llego:
            r.nota(f"«listo» a los {llego[0].t - t0:.1f} s: {llego[0].datos.get('partes')}")
    finally:
        esc.cerrar()
    return r


# ---------------------------------------------------------------------------
def frase_a_frase(orden, guardar):
    resultados = []
    nube = ProveedorFalso("nube", espera=1.2)        # una nube real rápida: 1,2 s hasta el primer byte
    local = ProveedorFalso("local", espera=4.0, local=True)
    esc = Escenario(orden, [nube, local], guardar=guardar)
    try:
        if no_arranca(r := Resultado("Persona nueva: el núcleo arranca"), esc):
            return [r]
        esperar_reposo(esc.diario, 3)
        for texto in FRASES:
            r = Resultado(f"Persona nueva escribe {nombre_corto(texto)}"
                          + (" (camino rápido ≤ 1 s)" if texto in RAPIDAS else ""))
            antes = len(esc.diario.violaciones)
            ia_antes = len(nube.peticiones_chat()) + len(local.peticiones_chat())
            if not esc.cara.vivo:
                r.falla("la cara ya no está conectada (el núcleo cerró la conexión)")
                resultados.append(r)
                continue
            if texto.strip() == "":
                t = esc.cara.pedido(texto)
                esc.diario.esperar(lambda: False, 1.5)
                evs = [e for e in esc.diario.desde(t) if es_visible(e)]
                if evs:   # si reacciona, tiene que acabar bien
                    from comun import Medida, analizar
                    m = analizar(esc.diario, Medida(texto, t))
                    esc.diario.esperar(lambda: esc.diario.ultimo_estado("cara") == "reposo", 10)
                    m = analizar(esc.diario, Medida(texto, t))
                    if m.final is None and esc.diario.ultimo_estado("cara") != "reposo":
                        r.falla("reacciona al vacío pero no termina")
                    if m.hueco_max > HUECO_MAX:
                        r.falla(f"{m.hueco_max:.1f} s sin cambio visible")
                else:
                    r.nota("lo ignora en silencio (vale)")
            else:
                m = medir_pedido(esc.diario, esc.cara, texto)
                revisar_pedido(r, m, rapido=texto in RAPIDAS, nube=texto not in RAPIDAS)
                fue_ia = len(nube.peticiones_chat()) + len(local.peticiones_chat()) > ia_antes
                tiempos = (f"reacción {m.reaccion * 1000:.0f} ms" if m.reaccion is not None else "sin reacción")
                tiempos += f", final {m.final:.2f} s" if m.final is not None else ", sin final"
                r.nota(tiempos + (", fue a la IA" if fue_ia else ", sin IA"))
                if m.textos:
                    r.nota("dijo: «" + " ".join(m.textos)[:90].replace("\n", " ") + "»")
                if texto in RAPIDAS and fue_ia:
                    r.nota("ojo: una orden rápida pasó por la IA (en el PC viejo no llegará a 1 s)")
            for v in esc.diario.violaciones[antes:]:
                r.falla(v)
            revisar_nombre(r, esc.diario, esc.diario.enviados[-1][0] if esc.diario.enviados else 0)
            if not esc.nucleo.vivo():
                r.falla(f"el núcleo se murió (registro: {esc.nucleo.ultimas_lineas(3)[:200]})")
            resultados.append(r)
            esperar_reposo(esc.diario, 5)
    finally:
        esc.cerrar()
    return resultados


# ---------------------------------------------------------------------------
def reposo_sin_cpu(orden, guardar, segundos):
    r = Resultado(f"En reposo no gasta CPU (< 1 % durante {segundos} s, nada pregunta en bucle)")
    esc = Escenario(orden, [ProveedorFalso("nube")], guardar=guardar)
    try:
        if no_arranca(r, esc):
            return r
        esc.diario.esperar(lambda: False, 2.0)
        c0, t0 = esc.nucleo.cpu_segundos(), time.monotonic()
        n0 = len(esc.diario.eventos)
        esc.diario.esperar(lambda: False, segundos)
        c1, t1 = esc.nucleo.cpu_segundos(), time.monotonic()
        if c0 is None or c1 is None:
            r.falla("no se pudo medir (el núcleo no está vivo)")
        else:
            pct = 100 * (c1 - c0) / (t1 - t0)
            r.nota(f"CPU en reposo: {pct:.2f} % de un núcleo (ps cuenta de 1 en 1 s; para medir fino, usar el PC viejo)")
            r.comprobar(pct < 1.0, f"gasta {pct:.1f} % de CPU sin hacer nada (máx. 1 %)")
        ruido = len(esc.diario.eventos) - n0
        r.comprobar(ruido == 0, f"manda {ruido} eventos en reposo sin que pase nada (despierta a la cara)")
    finally:
        esc.cerrar()
    return r


def correr(args):
    orden = comando_nucleo(args.nucleo, args.minimo)
    print(f"[persona_nueva] núcleo: {' '.join(orden)}", flush=True)
    rampa = 8 if args.rapido else args.rampa
    res = [rampa_en_frio(orden, rampa, args.guardar, activacion=not args.sin_activacion)]
    propio = socket_propio(orden, args.guardar)
    res[0].nota("sin systemd, el núcleo abre su socket a los "
                + (f"{propio:.2f} s" if propio is not None else "— (nunca)")
                + " (en el PC viejo será más: hay que arrancarlo con markai-nucleo.socket)")
    print("[persona_nueva] rampa hecha; ahora frase a frase", flush=True)
    res += frase_a_frase(orden, args.guardar)
    res.append(reposo_sin_cpu(orden, args.guardar, 5 if args.rapido else 10))
    return res


def main():
    p = argumentos_comunes(argparse.ArgumentParser(description=__doc__.splitlines()[0]))
    p.add_argument("--rampa", type=int, default=20, help="segundos de la rampa en frío (para el PC viejo, 180)")
    p.add_argument("--sin-activacion", action="store_true", help="rampa sin imitar el socket de systemd")
    args = p.parse_args()
    ok = imprimir_resumen("PERSONA NUEVA (puerta de salida)", correr(args))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
