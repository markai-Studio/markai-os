# SPDX-License-Identifier: GPL-3.0-or-later
"""claude · Claude por su puerta propia (la API Messages de Anthropic), no por la de compatibilidad con OpenAI.

Por qué (auditoría 22/11, rumbo.md): la puerta de compatibilidad no guarda nada en la caché (cada paso pagaba entero
el mismo principio: instrucciones y herramientas) y Anthropic dice que no es para producción. Por la propia:
- herramientas nativas (`tools` con `input_schema`; las llamadas y sus resultados como bloques tool_use/tool_result);
- caché de lo fijo con `cache_control`: las herramientas, las instrucciones y la conversación hasta el último paso
  (en un pedido de varios pasos, cada paso relee lo anterior a 0,1 × el precio);
- respuesta en streaming (los mismos eventos que Proveedor.chat: texto, llamada, uso, fin);
- 401/403 → llave mala; 429 → sin cupo; 529/5xx/«overloaded» → saturada: el puente pasa a la siguiente sin decir nada.
Lo que entra y sale es el formato de siempre del núcleo (mensajes y herramientas estilo OpenAI): solo cambia aquí.
Solo biblioteca estándar, como el resto del puente. La llave va en la cabecera x-api-key y nunca al registro.
"""
import json
import logging
import urllib.parse

import gasto
from puente import (CuotaAgotada, FalloProveedor, LlaveMala, Proveedor, RespuestaMala, _abrir, _cuerpo_de_error,
                    _iterar, _lineas, espera_de_cuota)

registro = logging.getLogger("markai.nucleo")

VERSION = "2023-06-01"
HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
TOPE_MINIMO = 1024   # Haiku 5.5 y Sonnet 5.5 piensan antes de contestar y eso gasta del mismo tope (como Gemini 3)
# Cuánto piensa: lo de todos los días, poco (la barra tiene que contestar rápido); lo largo o difícil, medio
ESFUERZO = {HAIKU: "low", SONNET: "medium"}
PASOS_LARGO = 4      # con 4 o más llamadas ya hechas en este pedido, es una tarea larga


def es_anthropic(url):
    """¿Es la API de Anthropic? Por el host exacto (revisión 24/11: «https://otra.com/api.anthropic.com» o
    «api.anthropic.com.otra.com» no lo son; ahí no va su llave con x-api-key)."""
    try:
        partes = urllib.parse.urlsplit(str(url or "").strip())
        host = (partes.hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    return partes.scheme == "https" and host == "api.anthropic.com"


def cabeceras(llave):
    c = {"anthropic-version": VERSION}
    if llave:
        c["x-api-key"] = llave
    return c


# ---------- del formato del núcleo (OpenAI) al de Anthropic ----------
def herramientas_nativas(herramientas):
    """[{type: function, function: {name, description, parameters}}] → [{name, description, input_schema}], con la
    marca de caché en la última (todo lo de antes, herramientas incluidas, se cobra barato al repetirse)."""
    salida = []
    for h in herramientas or []:
        f = (h or {}).get("function") or {}
        if not f.get("name"):
            continue
        esquema = f.get("parameters") or {"type": "object", "properties": {}}
        salida.append({"name": f["name"], "description": f.get("description") or "", "input_schema": esquema})
    if salida:
        salida[-1] = {**salida[-1], "cache_control": {"type": "ephemeral"}}
    return salida


def _texto(contenido):
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        return "".join(str(p.get("text", "")) for p in contenido if isinstance(p, dict) and p.get("type") == "text")
    return "" if contenido is None else str(contenido)


def _bloques(contenido):
    """El contenido de un mensaje de la persona en bloques (texto e imágenes en base64)."""
    if isinstance(contenido, list):
        bloques = []
        for p in contenido:
            if not isinstance(p, dict):
                continue
            if p.get("type") == "text" and p.get("text"):
                bloques.append({"type": "text", "text": str(p["text"])})
            elif p.get("type") == "image_url":
                url = str((p.get("image_url") or {}).get("url", ""))
                if url.startswith("data:") and ";base64," in url:
                    tipo, datos = url[5:].split(";base64,", 1)
                    bloques.append({"type": "image", "source": {"type": "base64", "media_type": tipo, "data": datos}})
        return bloques
    texto = _texto(contenido)
    return [{"type": "text", "text": texto}] if texto else []


def _args(texto):
    if isinstance(texto, dict):
        return texto
    try:
        a = json.loads(texto or "{}")
    except ValueError:
        return {}
    return a if isinstance(a, dict) else {}


def mensajes_nativos(mensajes):
    """(system, messages) para la API Messages.
    - Los mensajes de sistema del principio van a `system`; el primero (las instrucciones fijas) lleva la marca de caché.
    - Un mensaje de sistema a mitad (la pista de un reintento, la ficha…) pasa a una nota de la persona en su sitio.
    - tool_calls → bloques tool_use (con los bloques de pensar que los precedieron, si vinieron de Claude); los mensajes
      «tool» seguidos → un solo mensaje de la persona con sus tool_result.
    - Dos mensajes seguidos del mismo lado se juntan; una llamada sin resultado recibe uno vacío marcado como error (la
      API no acepta tool_use sin su tool_result) y un resultado sin su llamada pasa a texto."""
    system, salida = [], []
    principio = True
    for m in mensajes or []:
        if not isinstance(m, dict):
            continue
        rol = m.get("role")
        if rol == "system" and principio:
            texto = _texto(m.get("content"))
            if texto:
                system.append({"type": "text", "text": texto})
            continue
        principio = False
        if rol == "system":
            bloques = [{"type": "text", "text": f"(Nota del sistema: {_texto(m.get('content'))})"}]
            rol = "user"
        elif rol == "tool":
            bloques = [{"type": "tool_result", "tool_use_id": str(m.get("tool_call_id") or ""),
                        "content": _texto(m.get("content")) or "(vacío)"}]
            rol = "user"
        elif rol == "assistant":
            bloques, pensar = [], []
            for tc in m.get("tool_calls") or []:
                extra = (tc.get("extra_content") or {}).get("anthropic") if isinstance(tc, dict) else None
                if isinstance(extra, dict) and isinstance(extra.get("pensar"), list) and not pensar:
                    pensar = [b for b in extra["pensar"] if isinstance(b, dict)]
            bloques += pensar   # tal cual llegaron (con su firma): la API los pide de vuelta junto a las llamadas
            texto = _texto(m.get("content"))
            if texto.strip():
                bloques.append({"type": "text", "text": texto})
            for tc in m.get("tool_calls") or []:
                f = (tc or {}).get("function") or {}
                bloques.append({"type": "tool_use", "id": str(tc.get("id") or ""), "name": str(f.get("name") or ""),
                                "input": _args(f.get("arguments"))})
        else:
            bloques, rol = _bloques(m.get("content")), "user"
        if not bloques:
            continue
        if salida and salida[-1]["role"] == rol:
            salida[-1]["content"] += bloques
        else:
            salida.append({"role": rol, "content": list(bloques)})
    _emparejar(salida)
    if salida and salida[0]["role"] != "user":
        salida.insert(0, {"role": "user", "content": [{"type": "text", "text": "hola"}]})
    if system:
        system[0] = {**system[0], "cache_control": {"type": "ephemeral"}}
    if salida:   # lo dicho hasta aquí también se guarda: en el paso siguiente se relee barato
        ultimo = salida[-1]["content"][-1]
        if ultimo.get("type") in ("text", "tool_result", "image"):
            salida[-1]["content"][-1] = {**ultimo, "cache_control": {"type": "ephemeral"}}
    return system, salida


def _huerfano(b):
    return {"type": "text", "text": f"(Resultado de antes: {_texto(b.get('content'))})"}


def _emparejar(salida):
    """Cada tool_use con su tool_result justo detrás (y los resultados los primeros del mensaje)."""
    i = 0
    while i < len(salida):
        m = salida[i]
        if m["role"] == "assistant":
            ids = [b["id"] for b in m["content"] if b.get("type") == "tool_use"]
            siguiente = salida[i + 1] if i + 1 < len(salida) and salida[i + 1]["role"] == "user" else None
            if ids and siguiente is None:
                siguiente = {"role": "user", "content": []}
                salida.insert(i + 1, siguiente)
            if siguiente is not None:
                buenos = [b for b in siguiente["content"] if b.get("type") == "tool_result" and b.get("tool_use_id") in ids]
                tienen = {b["tool_use_id"] for b in buenos}
                faltan = [{"type": "tool_result", "tool_use_id": x, "content": "(sin resultado)", "is_error": True}
                          for x in ids if x not in tienen]
                otros = [(_huerfano(b) if b.get("type") == "tool_result" else b) for b in siguiente["content"]
                         if not (b.get("type") == "tool_result" and b.get("tool_use_id") in ids)]
                siguiente["content"] = buenos + faltan + otros
                i += 1
        elif m["role"] == "user":   # sin una llamada justo antes: un resultado suelto pasa a texto
            m["content"] = [_huerfano(b) if b.get("type") == "tool_result" else b for b in m["content"]]
        i += 1


# ---------- el proveedor ----------
class ProveedorClaude(Proveedor):
    """La llave propia de la persona cuando es de Anthropic. Mismos eventos que Proveedor.chat."""

    def __init__(self, nombre, url, modelos, **k):
        k.setdefault("tope_minimo", TOPE_MINIMO)
        k.pop("extra", None)   # temperature, reasoning_effort…: son del formato OpenAI (y temperature da 400 en 5.5)
        super().__init__(nombre, url, modelos or [HAIKU], **k)
        self.salud = self.url + "/models"
        self.nativo = True

    def cabeceras(self, llave):
        return cabeceras(llave)

    def modelos_para(self, fuerte=False, mensajes=None, cuenta=None):
        """Haiku para lo de todos los días. Sonnet solo si la persona lo permitió (cuenta.json → claude_modelo):
        «auto» → para el modo agente o una tarea ya larga; «sonnet» → siempre. Nunca se pasa a Sonnet por un fallo
        de Haiku si no lo permitió (eso cobraría más sin que lo sepa)."""
        modo = gasto.modo_modelo(cuenta) if cuenta else "haiku"
        baratos = [m for m in self.modelos if "haiku" in m] or [HAIKU]
        listos = [m for m in self.modelos if "sonnet" in m] or [SONNET]
        pasos = sum(len(m.get("tool_calls") or []) for m in mensajes or [] if isinstance(m, dict))
        if modo == "sonnet":
            return listos[:1]
        if modo == "auto" and (fuerte or pasos >= PASOS_LARGO):
            return listos[:1] + baratos[:1]
        return baratos[:1]

    def cuerpo(self, modelo, mensajes, herramientas, tope):
        system, nativos = mensajes_nativos(mensajes)
        cuerpo = {"model": modelo, "max_tokens": max(int(tope), 1), "messages": nativos, "stream": True,
                  "output_config": {"effort": ESFUERZO.get(modelo, "low")}}
        if system:
            cuerpo["system"] = system
        tools = herramientas_nativas(herramientas)
        if tools:
            cuerpo["tools"] = tools
        return cuerpo

    async def chat(self, modelo, mensajes, herramientas, llave=None, tope=700):
        """Eventos: ("texto", trozo) · ("llamada", {id, nombre, args, extra}) · ("uso", entra, sale, detalle) ·
        ("fin", stop | tool_calls | length)."""
        espera = self.espera_reserva if self.hay_reserva and self.espera_reserva else self.espera_primer
        codigo, cab, lector, escritor = await _abrir(self.url + "/messages",
                                                    self.cuerpo(modelo, mensajes, herramientas, tope),
                                                    cabeceras(llave), espera, False)
        try:
            if codigo == 429:
                raise CuotaAgotada(espera_de_cuota(cab, await _cuerpo_de_error(lector)))
            if codigo in (401, 403):
                raise LlaveMala(f"código {codigo}")
            if codigo != 200:
                dijo = await _cuerpo_de_error(lector)
                fallo = FalloProveedor(f"código {codigo}: {' '.join(dijo.split())[:300]}")
                fallo.codigo = codigo   # 529 «overloaded» y 5xx: saturada; 400: este pedido (otro modelo, si hay)
                raise fallo
            if "application/json" in cab.get("content-type", ""):   # sin streaming: todo de una vez
                cuerpo = "".join([l async for l in _lineas(lector, cab, self.espera_trozo)])
                async for ev in self._de_mensaje(cuerpo, modelo, tope):
                    yield ev
                return
            async for ev in self._de_stream(_lineas(lector, cab, self.espera_trozo), modelo, tope):
                yield ev
        finally:
            escritor.close()

    async def _de_stream(self, lineas, modelo, tope):
        bloques, uso, fin, dicho = {}, {}, None, False
        async for linea in _iterar(lineas):
            if not linea.startswith("data:"):
                continue
            try:
                j = json.loads(linea[5:].strip())
            except ValueError as e:
                raise RespuestaMala("no es JSON") from e
            if not isinstance(j, dict):
                raise RespuestaMala("no es un objeto")
            tipo = j.get("type")
            if tipo == "error":
                error = j.get("error") if isinstance(j.get("error"), dict) else {}
                fallo = FalloProveedor(f"error en el stream: {error.get('type', '')}")
                fallo.codigo = 529 if error.get("type") in ("overloaded_error", "api_error") else 400
                if error.get("type") == "rate_limit_error":
                    raise CuotaAgotada(60.0)
                raise fallo
            if tipo == "message_start":
                uso.update(((j.get("message") or {}).get("usage")) or {})
            elif tipo == "content_block_start":
                b = dict(j.get("content_block") or {})
                if b.get("type") == "tool_use":
                    b["parcial"] = ""
                bloques[j.get("index", len(bloques))] = b
            elif tipo == "content_block_delta":
                b = bloques.setdefault(j.get("index", 0), {"type": "text", "text": ""})
                d = j.get("delta") or {}
                if d.get("type") == "text_delta" and d.get("text"):
                    dicho = True
                    yield ("texto", d["text"])
                elif d.get("type") == "input_json_delta":
                    b["parcial"] = b.get("parcial", "") + str(d.get("partial_json") or "")
                elif d.get("type") == "thinking_delta":
                    b["thinking"] = b.get("thinking", "") + str(d.get("thinking") or "")
                elif d.get("type") == "signature_delta":
                    b["signature"] = b.get("signature", "") + str(d.get("signature") or "")
            elif tipo == "message_delta":
                fin = (j.get("delta") or {}).get("stop_reason") or fin
                uso.update(j.get("usage") or {})
            elif tipo == "message_stop":
                break
        if fin is None:
            raise RespuestaMala("se cortó sin terminar")
        orden = [bloques[k] for k in sorted(bloques, key=lambda x: (not isinstance(x, int), x))]
        for ev in self._final(orden, uso, fin, dicho, modelo, tope):
            yield ev

    async def _de_mensaje(self, crudo, modelo, tope):
        try:
            j = json.loads(crudo)
        except ValueError as e:
            raise RespuestaMala("no es JSON") from e
        if not isinstance(j, dict) or not isinstance(j.get("content"), list):
            raise RespuestaMala("no es un mensaje")
        dicho = False
        orden = []
        for b in j["content"]:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and b.get("text"):
                dicho = True
                yield ("texto", b["text"])
            if b.get("type") == "tool_use":
                b = {**b, "parcial": json.dumps(b.get("input") or {}, ensure_ascii=False)}
            orden.append(b)
        for ev in self._final(orden, j.get("usage") or {}, j.get("stop_reason") or "end_turn", dicho, modelo, tope):
            yield ev

    def _final(self, orden, uso, fin, dicho, modelo, tope):
        pensar = [{k: v for k, v in b.items() if k != "parcial"} for b in orden
                  if b.get("type") in ("thinking", "redacted_thinking")]
        llamadas = [b for b in orden if b.get("type") == "tool_use"]
        yield ("uso", int(uso.get("input_tokens") or 0), int(uso.get("output_tokens") or 0),
               {"lee": int(uso.get("cache_read_input_tokens") or 0),
                "escribe": int(uso.get("cache_creation_input_tokens") or 0)})
        if fin == "refusal" and not dicho and not llamadas:
            fallo = FalloProveedor("Claude no quiso contestar (refusal)")
            fallo.codigo = 400
            raise fallo
        if fin == "max_tokens" and tope > 1:
            registro.warning("%s/%s se quedó sin tokens (max_tokens, tope %s)", self.nombre, modelo, tope)
            if not dicho and not llamadas:
                fallo = RespuestaMala("sin tokens para contestar (max_tokens)")
                fallo.otro_modelo = True
                raise fallo
        for b in llamadas:
            llamada = {"id": str(b.get("id") or ""), "nombre": str(b.get("name") or ""),
                       "args": b.get("parcial") or json.dumps(b.get("input") or {}, ensure_ascii=False) or "{}"}
            if pensar:   # vuelve en el paso siguiente (extra_content), como la firma de Gemini
                llamada["extra"] = {"anthropic": {"pensar": pensar, "modelo": modelo}}
            yield ("llamada", llamada)
        yield ("fin", {"tool_use": "tool_calls", "max_tokens": "length", "end_turn": "stop",
                       "stop_sequence": "stop", "pause_turn": "stop", "refusal": "stop"}.get(fin, "stop"))


__all__ = ["ProveedorClaude", "es_anthropic", "mensajes_nativos", "herramientas_nativas"]
