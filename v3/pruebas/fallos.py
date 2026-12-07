# SPDX-License-Identifier: GPL-3.0-or-later
"""Inyección de fallos: todo lo que puede romperse alrededor del núcleo.

Una IA falsa compatible con OpenAI que está caída al empezar, tarda 8 s,
contesta 429, 503 o 401, manda SSE roto o se corta a mitad; sin internet;
el brazo que se cae a mitad de una acción; la voz que se desconecta; y el
núcleo que se reinicia con la cara conectada.

Lo que se espera siempre: paso silencioso al siguiente proveedor, frases
humanas (nunca técnicas), nada colgado más del tiempo máximo, nunca más de
1 s sin un cambio visible y vuelta a «reposo».

Uso:  python3 fallos.py [--minimo | --nucleo "orden"]
"""

import argparse
import os
import signal
import subprocess
import sys
import time

from comun import (Escenario, ProveedorFalso, Resultado, TEXTO_SANO, argumentos_comunes, comando_nucleo,
                   esperar_reposo, imprimir_resumen, medir_pedido, no_arranca, proveedor_inexistente,
                   proveedor_puerto_cerrado, revisar_diario, revisar_pedido)

PIDE_IA = "escribe un poema corto sobre el mar"


def vivo_despues(r, esc, etiqueta="después"):
    """El núcleo sigue vivo y atiende un «hola»."""
    if not esc.nucleo.vivo():
        r.falla(f"el núcleo se murió {etiqueta} (registro: {esc.nucleo.ultimas_lineas(3)[:200]})")
        return
    if not esc.cara.vivo:
        r.falla(f"el núcleo cerró la conexión de la cara {etiqueta}")
        return
    esperar_reposo(esc.diario, 5)
    m = medir_pedido(esc.diario, esc.cara, "hola", tope=10)
    if m.final is None:
        r.falla(f"{etiqueta}, un «hola» ya no recibe respuesta (se quedó colgado)")


def uso(prov):
    return len(prov.peticiones_chat())


def caso_respaldo(orden, guardar, nombre, malo, exigir_siguiente=True, tope_final=4.0):
    """El primer proveedor falla de una forma; el segundo está sano. Se espera paso silencioso."""
    r = Resultado(f"Fallo de la IA: {nombre} → pasa al siguiente sin decir nada técnico")
    sano = ProveedorFalso("nube2", espera=0.3)
    with Escenario(orden, [malo, sano], guardar=guardar) as esc:
        if no_arranca(r, esc):
            return r
        esperar_reposo(esc.diario, 3)
        m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
        revisar_pedido(r, m, nube=True)
        if m.final is not None and m.final > tope_final:
            r.falla(f"tarda {m.final:.1f} s en responder (máx. {tope_final:.0f} s con un proveedor sano detrás)")
        if exigir_siguiente and uso(sano) == 0:
            r.falla("nunca pidió al siguiente proveedor (no hay respaldo)")
        r.nota(f"peticiones: {malo.nombre if hasattr(malo, 'nombre') else malo['nombre']}="
               f"{uso(malo) if isinstance(malo, ProveedorFalso) else '?'}, nube2={uso(sano)}"
               + (f"; final a {m.final:.2f} s" if m.final is not None else ""))
        if m.textos:
            r.nota("dijo: «" + " ".join(m.textos)[:90] + "»")
        vivo_despues(r, esc)
        revisar_diario(r, esc.diario)
    return r


def caida_al_empezar(orden, guardar):
    r = Resultado("IA de la nube caída al arrancar: responde la local; cuando vuelve la nube, se usa")
    nube = ProveedorFalso("nube", espera=0.3, encendido=False)
    local = ProveedorFalso("local", espera=0.5, local=True)
    with Escenario(orden, [nube, local], guardar=guardar) as esc:
        if no_arranca(r, esc):
            return r
        esperar_reposo(esc.diario, 3)
        m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
        revisar_pedido(r, m)
        if uso(local) == 0:
            r.falla("con la nube caída no usó la IA local")
        nube.encender()
        esperar_reposo(esc.diario, 5)
        m2 = medir_pedido(esc.diario, esc.cara, "escribe otro poema, ahora sobre el bosque")
        revisar_pedido(r, m2, etiqueta="segundo pedido (nube ya de vuelta)")
        r.nota(f"peticiones: nube={uso(nube)}, local={uso(local)}")
        revisar_diario(r, esc.diario)
    return r


def sin_internet(orden, guardar):
    res = []
    r = Resultado("Sin internet (nombres que no resuelven, puertos cerrados): responde la IA local")
    local = ProveedorFalso("local", espera=0.5, local=True)
    with Escenario(orden, [proveedor_inexistente("groq"), proveedor_puerto_cerrado("gemini"), local],
                   guardar=guardar) as esc:
        if not no_arranca(r, esc):
            esperar_reposo(esc.diario, 3)
            m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
            revisar_pedido(r, m)
            if uso(local) == 0:
                r.falla("sin internet no usó la IA local")
            if m.final is not None and m.final > 5:
                r.falla(f"tarda {m.final:.1f} s (máx. 5 s cuando la local está lista)")
            revisar_diario(r, esc.diario)
    res.append(r)

    r = Resultado("Sin internet y sin IA local: frase honesta en ≤ 10 s, nada colgado")
    with Escenario(orden, [proveedor_inexistente("groq"), proveedor_puerto_cerrado("gemini"),
                           proveedor_puerto_cerrado("local", local=True)], guardar=guardar) as esc:
        if not no_arranca(r, esc):
            esperar_reposo(esc.diario, 3)
            m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
            revisar_pedido(r, m)
            if m.final is not None and m.final > 10:
                r.falla(f"la frase honesta llega a los {m.final:.1f} s (máx. 10 s)")
            if m.textos:
                r.nota("dijo: «" + " ".join(m.textos)[:90] + "»")
            vivo_despues(r, esc)
            revisar_diario(r, esc.diario)
    res.append(r)

    r = Resultado("Todos los proveedores fallan a la vez (429, 503, 401): frase honesta, vuelve a reposo")
    with Escenario(orden, [ProveedorFalso("a", "429"), ProveedorFalso("b", "503"), ProveedorFalso("c", "401")],
                   guardar=guardar) as esc:
        if not no_arranca(r, esc):
            esperar_reposo(esc.diario, 3)
            m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
            revisar_pedido(r, m)
            if m.final is not None and m.final > 5:
                r.falla(f"la frase honesta llega a los {m.final:.1f} s (máx. 5 s)")
            if m.textos:
                r.nota("dijo: «" + " ".join(m.textos)[:90] + "»")
            vivo_despues(r, esc)
            revisar_diario(r, esc.diario)
    res.append(r)
    return res


def guion_instalar(cuerpo, n):
    """El modelo pide instalar GIMP; tras el resultado de la herramienta, dice «ya está»."""
    mensajes = cuerpo.get("messages") or []
    if mensajes and mensajes[-1].get("role") == "tool":
        return [{"texto": "Ya he terminado con GIMP."}]
    return [{"herramienta": "paquetes", "args": {"accion": "instalar", "nombre": "gimp"}}]


def brazo_se_cae(orden, guardar):
    r = Resultado("El brazo se cae a mitad de instalar: frase humana, sin «Hecho» falso, núcleo vivo")
    ia = ProveedorFalso("nube", "guion", espera=0.2, guion=guion_instalar)
    with Escenario(orden, [ia], brazo_modo="cae", guardar=guardar) as esc:
        if no_arranca(r, esc):
            return r
        esperar_reposo(esc.diario, 3)
        m = medir_pedido(esc.diario, esc.cara, "instala gimp", cuando_pregunta=lambda t: "si")
        hechos = esc.brazo.hechos()
        if not hechos:
            r.falla("no se pudo provocar la caída: el núcleo nunca llamó al brazo "
                    f"(¿usa ${'MARKAI_BRAZO_SOCKET'}? llamadas vistas: {esc.brazo.todas()[:2]})")
        revisar_pedido(r, m)
        if any((e.datos or {}).get("clase") == "hecho" for e in m.eventos):
            r.falla("dice «Hecho» aunque el brazo se cayó sin terminar (mentira a la persona)")
        if m.textos:
            r.nota("dijo: «" + " | ".join(m.textos)[:110] + "»")
        vivo_despues(r, esc, "tras la caída del brazo")
        revisar_diario(r, esc.diario)
    return r


def voz_se_va(orden, guardar):
    r = Resultado("La voz se desconecta a mitad de una respuesta: la cara recibe el final, el núcleo sigue")
    largo = " ".join([TEXTO_SANO] * 6)
    ia = ProveedorFalso("nube", "guion", espera=0.3, guion=lambda c, n: [{"texto": largo}])
    with Escenario(orden, [ia], guardar=guardar) as esc:
        if no_arranca(r, esc):
            return r
        esperar_reposo(esc.diario, 3)
        t = time.monotonic()
        # cortar la voz en cuanto empiece a llegar la respuesta
        import threading

        def cortar():
            esc.diario.esperar(lambda: any((e.datos or {}).get("tipo") in ("trozo", "decir", "tarjeta")
                                           for e in esc.diario.desde(t)), 10)
            esc.voz.cerrar(brusco=True)
        threading.Thread(target=cortar, daemon=True).start()
        m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
        revisar_pedido(r, m)
        vivo_despues(r, esc, "tras irse la voz")
        # una voz nueva puede volver a entrar
        from comun import Cliente
        nueva = Cliente(esc.nucleo.sock, "voz", esc.diario)
        if not nueva.conectar():
            r.falla("una voz nueva ya no puede conectarse")
        nueva.cerrar()
        revisar_diario(r, esc.diario)
    return r


def nucleo_reinicia(orden, guardar):
    r = Resultado("El núcleo muere (SIGKILL) con la cara conectada y se reinicia: vuelve en ≤ 2 s y atiende")
    ia = ProveedorFalso("nube", espera=0.3)
    with Escenario(orden, [ia], guardar=guardar) as esc:
        if no_arranca(r, esc):
            return r
        esperar_reposo(esc.diario, 3)
        esc.nucleo.matar()
        # la cara se entera (EOF) y el sistema (systemd) lo vuelve a arrancar
        if not esc.diario.esperar(lambda: not esc.cara.vivo, 3):
            r.falla("la cara no se entera de que el núcleo murió (la conexión sigue abierta)")
        esc.nucleo.arrancar()
        vuelta = esc.nucleo.esperar_socket(10)
        if vuelta is None:
            r.falla(f"tras morir, el núcleo no vuelve a abrir el socket (¿socket viejo sin borrar?). "
                    f"Registro: {esc.nucleo.ultimas_lineas(3)[:200]}")
            return r
        r.comprobar(vuelta <= 2.0, f"tras reiniciar, el socket tarda {vuelta:.1f} s (máx. 2 s)")
        r.nota(f"socket de vuelta a los {vuelta:.2f} s")
        from comun import Cliente
        esc.cara = Cliente(esc.nucleo.sock, "cara", esc.diario)
        esc.voz = Cliente(esc.nucleo.sock, "voz", esc.diario)
        if not esc.cara.conectar():
            r.falla("la cara no puede reconectarse")
            return r
        esc.voz.conectar()
        m = medir_pedido(esc.diario, esc.cara, "hola", tope=10)
        revisar_pedido(r, m, etiqueta="«hola» tras reiniciar")
        m = medir_pedido(esc.diario, esc.cara, PIDE_IA)
        revisar_pedido(r, m, etiqueta="pedido a la IA tras reiniciar")
        revisar_diario(r, esc.diario)
    return r


def nucleo_se_para_y_vuelve(orden, guardar):
    r = Resultado("systemd para el núcleo (SIGTERM) con la cara conectada y lo vuelve a arrancar con su socket")
    ia = ProveedorFalso("nube", espera=0.3)
    with Escenario(orden, [ia], guardar=guardar, activacion=True) as esc:
        if no_arranca(r, esc):
            return r
        esperar_reposo(esc.diario, 3)
        if not esc.nucleo.vivo():
            r.falla(f"el núcleo ya se había caído solo (registro: {esc.nucleo.ultimas_lineas(3)[:200]})")
            return r
        t = time.monotonic()
        try:
            os.killpg(esc.nucleo.proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            r.falla("el núcleo se cayó solo justo antes de pararlo")
            return r
        try:
            esc.nucleo.proc.wait(timeout=5)
            r.comprobar(time.monotonic() - t <= 3.0,
                        f"tarda {time.monotonic() - t:.1f} s en pararse (máx. 3 s; si no, systemd lo mata a los 90 s)")
        except subprocess.TimeoutExpired:
            r.falla("con la cara conectada no se para (systemd tendría que matarlo a los 90 s)")
            esc.nucleo.matar()
        # el socket es de systemd: sigue escuchando mientras el núcleo no está
        if not os.path.exists(esc.nucleo.sock):
            r.falla("al pararse borra el archivo del socket de systemd: al volver, nadie podría entrar")
            return r
        esc.nucleo.arrancar(activacion=True)
        from comun import Cliente
        esc.cara = Cliente(esc.nucleo.sock, "cara", esc.diario)
        if not esc.cara.conectar(timeout=5):
            r.falla("tras volver a arrancar, la cara no puede conectarse")
            return r
        m = medir_pedido(esc.diario, esc.cara, "hola", tope=10)
        revisar_pedido(r, m, etiqueta="«hola» tras pararlo y arrancarlo")
        revisar_diario(r, esc.diario)
    return r


def correr(args):
    orden = comando_nucleo(args.nucleo, args.minimo)
    print(f"[fallos] núcleo: {' '.join(orden)}", flush=True)
    g = args.guardar
    res = [caida_al_empezar(orden, g)]
    for nombre, malo, siguiente in [
        ("tarda 8 s en contestar", ProveedorFalso("nube", "lento"), True),
        ("429 cuota agotada", ProveedorFalso("nube", "429"), True),
        ("503 servicio caído", ProveedorFalso("nube", "503"), True),
        ("401 llave mala", ProveedorFalso("nube", "401"), True),
        ("SSE roto (basura en el streaming)", ProveedorFalso("nube", "sse_roto"), False),
        ("se corta a mitad de la respuesta", ProveedorFalso("nube", "corta"), False),
    ]:
        print(f"[fallos] {nombre}", flush=True)
        res.append(caso_respaldo(orden, g, nombre, malo, exigir_siguiente=siguiente,
                                 tope_final=4.0 if siguiente else 10.0))
        malo.apagar()
    print("[fallos] sin internet", flush=True)
    res += sin_internet(orden, g)
    print("[fallos] brazo, voz y reinicio", flush=True)
    res.append(brazo_se_cae(orden, g))
    res.append(voz_se_va(orden, g))
    res.append(nucleo_reinicia(orden, g))
    res.append(nucleo_se_para_y_vuelve(orden, g))
    return res


def main():
    p = argumentos_comunes(argparse.ArgumentParser(description=__doc__.splitlines()[0]))
    args = p.parse_args()
    ok = imprimir_resumen("FALLOS (inyección de fallos)", correr(args))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
