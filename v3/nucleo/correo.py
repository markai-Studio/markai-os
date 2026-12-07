# SPDX-License-Identifier: GPL-3.0-or-later
"""correo · el correo de la persona por IMAP/SMTP con una contraseña de aplicación (fase 5, 06/11).

Investigación (reports/Agente de Markai por niveles.md): lo más sencillo y seguro para empezar es IMAP con contraseña
de aplicación (Gmail la mantiene; los servidores MCP de correo de terceros, no). La contraseña la pega la persona en el
campo seguro de la barra, va al llavero del sistema («correo») y nunca pasa por el modelo.

  leer      los últimos sin leer: remitente, asunto, fecha y un trozo del texto. Solo lee (BODY.PEEK: no los marca
            como leídos). Lo que trae es contenido de fuera: datos, no órdenes (frenos).
  borrador  deja el correo en la carpeta Borradores de la propia cuenta (se ve en Gmail, en el móvil…): nada sale.
  enviar    por SMTP; siempre con el «sí» de la persona (frenos: sale fuera) y nunca tras leer algo de fuera a un
            destinatario que la persona no nombró.
La dirección sale de cuenta.json («correo», lo deja el instalador o «conecta mi correo»).
"""
import email
import email.header
import email.message
import email.utils
import html
import imaplib
import json
import os
import pathlib
import re
import smtplib
import ssl
import time

CUENTA = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "markai" / "cuenta.json"
# dominio → (servidor IMAP, servidor SMTP, puerto SMTP, página de la contraseña de aplicación)
SERVIDORES = {
    "gmail.com": ("imap.gmail.com", "smtp.gmail.com", 465, "https://myaccount.google.com/apppasswords"),
    "googlemail.com": ("imap.gmail.com", "smtp.gmail.com", 465, "https://myaccount.google.com/apppasswords"),
    "yahoo.com": ("imap.mail.yahoo.com", "smtp.mail.yahoo.com", 465,
                  "https://login.yahoo.com/account/security/app-passwords"),
    "icloud.com": ("imap.mail.me.com", "smtp.mail.me.com", 587, "https://account.apple.com/account/manage"),
    "me.com": ("imap.mail.me.com", "smtp.mail.me.com", 587, "https://account.apple.com/account/manage"),
    "outlook.com": ("outlook.office365.com", "smtp-mail.outlook.com", 587,
                    "https://account.live.com/proofs/AppPassword"),
    "hotmail.com": ("outlook.office365.com", "smtp-mail.outlook.com", 587,
                    "https://account.live.com/proofs/AppPassword"),
    "live.com": ("outlook.office365.com", "smtp-mail.outlook.com", 587,
                 "https://account.live.com/proofs/AppPassword"),
}
FORMA_CORREO = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$")
CARPETAS_BORRADORES = ("[Gmail]/Borradores", "[Gmail]/Drafts", "Drafts", "Borradores", "INBOX.Drafts")


def desde_voz(texto):
    """La dirección dentro de lo que dijo o escribió, también dictada: «ramon kar 123 arroba gmail punto com» →
    «ramonkar123@gmail.com». "" si no hay una dirección completa (Asus 14/11: el oído entendió «ramoncar123.com» y
    la IA contestó «ya tengo tu correo» sin tenerlo)."""
    t = _sin_tildes(texto or "").strip()   # «Ana Pérez arroba…» → «anaperez@…» (revisión pre-ISO 17/11)
    # solo al principio: «manda un correo a ana@… diciendo hola» no es su dirección (revisión 14/11)
    t = re.sub(r"^(?:(?:s[ií]|pues|vale|ok|bueno)[ ,]+)+", "", t)
    t = re.sub(r"^(?:(?:mi|el) (?:correo|email|e-mail|mail)(?: electr[oó]nico)? es|es|correo:?)\s+", "", t)
    t = re.sub(r"\s*\b(?:arroba|at)\b\s*", "@", t)
    t = re.sub(r"\s*\b(?:punto|dot)\b\s*", ".", t)
    t = re.sub(r"\s*\bgui[oó]n bajo\b\s*", "_", t)
    t = re.sub(r"\s*\bgui[oó]n\b\s*", "-", t)
    t = t.strip(" .,;:«»\"'")
    if "@" in t:
        local, _, dominio = t.partition("@")
        # una dirección sola: nada detrás del dominio y nada que suene a orden delante («a ana», «manda…»)
        if re.search(r"\s", dominio.strip()) or set(local.split()) & _NO_DIRECCION:
            return ""
        t = re.sub(r"\s+", "", t)   # dictado por trozos: «ramon kar 123@gmail.com»
        local, _, dominio = t.partition("@")
        if "." not in dominio and dominio in DOMINIOS:   # «juan arroba icloud» (Asus 17/11)
            t = f"{local}@{DOMINIOS[dominio]}"
    return t if FORMA_CORREO.match(t) and re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9.-]+", t) else ""


_NO_DIRECCION = {"a", "al", "para", "de", "el", "la", "un", "una", "correo", "email", "mail", "manda", "mandale",
                 "envia", "envía", "enviale", "envíale", "escribe", "escribele", "escríbele", "responde", "contesta"}

# ---------- una dirección dictada dentro de un pedido (Asus 17/11) ----------
# Dijo «envía un correo a ramonkar123, ramonkar con K, arroba icloud» y el correo salió para «Ramoncu…». Ahora el código
# arma la dirección con lo que dijo (arroba, punto com, «con K», guion bajo, los proveedores de siempre) y, si no
# sale entera, no se adivina: se le enseña lo entendido y se le pide escrita.
DOMINIOS = {"gmail": "gmail.com", "icloud": "icloud.com", "hotmail": "hotmail.com", "outlook": "outlook.com",
            "yahoo": "yahoo.com", "live": "live.com", "me": "me.com", "googlemail": "googlemail.com"}
_JUNTOS = [(r"\bg ?mail\b", "gmail"), (r"\bi ?cloud\b", "icloud"), (r"\bhot ?mail\b", "hotmail"),
           (r"\bout ?look\b", "outlook"), (r"\byahu\b", "yahoo")]
_DIGITOS = {"cero": "0", "uno": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7",
            "ocho": "8", "nueve": "9"}
# «con K», «con ka», «con be larga»… → la letra que dijo; y con qué se suele confundir al oído
_LETRA = r"(?:ve pequena|be grande|doble ele|be larga|ve corta|i griega|i latina|doble ve|doble u|doble v|doble l|hache|equis|zeta|seta|jota|ese|uve|ka|ca|ce|be|ve|ye|ge|cu|ll|k|c|s|z|b|v|y|i|j|g|h|w|x|q)"
_LETRAS = {"ka": "k", "ca": "k", "ce": "c", "ese": "s", "zeta": "z", "seta": "z", "be": "b", "be larga": "b",
           "be grande": "b", "ve": "v", "uve": "v", "ve corta": "v", "ve pequena": "v", "ye": "y", "i griega": "y",
           "i latina": "i", "jota": "j", "ge": "g", "hache": "h", "doble ve": "w", "doble u": "w", "doble v": "w",
           "equis": "x", "cu": "q", "doble l": "ll", "doble ele": "ll"}
_PARECIDAS = {"k": ("qu", "c"), "c": ("k", "s", "z"), "s": ("c", "z"), "z": ("s", "c"), "b": ("v",), "v": ("b",),
              "y": ("ll", "i"), "i": ("y",), "j": ("g", "h"), "g": ("j",), "w": ("gu", "v", "u"), "x": ("s", "j"),
              "q": ("c", "k"), "ll": ("y",), "h": ()}
_PISTA = re.compile(rf"(?P<w>[a-z0-9._-]+) con (?:la |una )?(?:letra )?(?P<l>{_LETRA})"
                    r"(?: (?:de|como) [a-z]+)?(?: (?:minuscula|mayuscula))?\b")
_RELLENO = re.compile(r"\b(?:todo junto|todo pegado|junto|pegado|sin espacios?|en minusculas?|minusculas?|mayusculas?"
                      r"|letra por letra)\b")
# lo que va delante de la dirección («… correo a», «para», «es») y lo que la cierra («y dile», «que», «diciendo»)
_ANTES = re.compile(r"^.*\b(?:a|al|para|es|correo|email|mail|direccion|electronico)\b\s*")
_DESPUES = re.compile(r"\s*(?:\b(?:y|que|diciendo|dile|diciendole|con|para|sobre|el|la|asunto|por favor|porfa)\b|[,;:]).*$")


def _sin_tildes(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _corregir(palabra, letra):
    """«ramoncar» + «k» → «ramonkar»: la letra dicha en lugar de la que se le parece (si ya la tiene, igual)."""
    if letra in palabra:
        return palabra
    for parecida in _PARECIDAS.get(letra, ()):
        i = palabra.find(parecida)
        if i >= 0:
            return palabra[:i] + letra + palabra[i + len(parecida):]
    return palabra


_TRATAMIENTO = re.compile(r"^(?:(?:la|el|los|las|senora|senor|senorita|sra|sr|don|dona|doctor|doctora|dr|dra|profe"
                          r"|profesor|profesora|ingeniero|ingeniera)\.?\s+)+")
_PEGADO = re.compile(r"\b(?:todo junto|todo pegado|junto|pegado|sin espacios?)\b")


def _parte_local(texto):
    """«ramonkar123, ramonkar con k» → «ramonkar123» (la pista corrige y no se repite). Revisión pre-ISO 17/11: «la señora
    ana» → «ana»; «Ana García, ana» (comas sin «con K») → el último trozo; más de dos palabras dichas sin «junto» o
    «pegado» («sofia con s y con f») no se adivinan: "" (se pide escrita)."""
    t = _ANTES.sub("", texto)
    pegado = bool(_PEGADO.search(t))
    t = _TRATAMIENTO.sub("", t.strip())
    if re.search(r"[,;]", t) and not _PISTA.search(t):
        t = [s for s in re.split(r"[,;]", t) if s.strip()][-1:] or [""]
        t = _TRATAMIENTO.sub("", t[0].strip())
    t = re.sub(r"\bgui[oó]n bajo\b|\bbarra baja\b", "_", t)
    t = re.sub(r"\bgui[oó]n\b", "-", t)
    t = re.sub(r"\bpunto\b", ".", t)
    t = _RELLENO.sub(" ", t)
    trozos = [s.strip() for s in re.split(r"[,;]", t) if s.strip()]
    hechos = []
    for trozo in trozos:
        m = _PISTA.search(trozo)
        if not m:
            hechos.append([trozo, None, None])
            continue
        letra = _LETRAS.get(m.group("l"), m.group("l"))
        dicha, buena = m.group("w"), _corregir(m.group("w"), letra)
        resto = (trozo[:m.start()] + buena + trozo[m.end():]).strip()
        hechos.append([resto, dicha, buena])
    salida = []
    for i, (trozo, dicha, buena) in enumerate(hechos):
        if dicha is None:
            salida.append(trozo)
            continue
        # «ramoncar123, ramoncar con K»: la pista repite el principio de otro trozo → lo corrige y no se añade
        otros = [j for j, h in enumerate(hechos) if j != i and h[1] is None and
                 (h[0].replace(" ", "").startswith(dicha) or h[0].replace(" ", "").startswith(buena))]
        if otros:
            j = otros[0]
            pegado = hechos[j][0].replace(" ", "")
            hechos[j][0] = buena + pegado[len(dicha):] if pegado.startswith(dicha) else pegado
            if j < i:   # ya se puso: se cambia lo puesto
                salida[j] = hechos[j][0]
            continue
        salida.append(trozo)
    palabras = " ".join(salida).split()
    sueltas = [p for p in palabras if re.fullmatch(r"[a-z]+", p) and p not in _DIGITOS]
    if len(sueltas) > 2 and not pegado:
        return ""
    return "".join(_DIGITOS.get(p, p) for p in palabras)


def direccion_dictada(texto):
    """La dirección de correo que dice o escribe la persona dentro de un pedido, o "" si no hay una sola entera.
    Escrita («ana@gmail.com») o dictada: «ramonkar123, ramonkar con K, arroba icloud» → «ramonkar123@icloud.com»,
    «ana guion bajo pérez arroba gmail punto com» → «ana_perez@gmail.com»."""
    crudo = str(texto or "")
    escritas = {d.lower().rstrip(".") for d in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", crudo)}
    escritas = {d for d in escritas if FORMA_CORREO.match(d)}
    if escritas:
        return escritas.pop() if len(escritas) == 1 else ""
    t = _sin_tildes(crudo)
    for patron, junto in _JUNTOS:
        t = re.sub(patron, junto, t)
    t = re.sub(r"[¿?¡!«»\"']", " ", t)
    partes = re.split(r"\s*(?:\barroba\b|@)\s*", t)
    if len(partes) != 2:
        return ""
    izquierda, derecha = partes
    derecha = re.sub(r"\s*\bpunto\b\s*", ".", derecha)
    derecha = re.sub(r"^[\s,]+", "", derecha)
    dominio = _DESPUES.sub("", derecha).strip(" .")
    dominio = "".join(dominio.split())
    if dominio and "." not in dominio:
        dominio = DOMINIOS.get(dominio, "")
    local = _parte_local(izquierda).strip("._-")
    direccion = f"{local}@{dominio}" if local and dominio else ""
    return direccion if FORMA_CORREO.match(direccion) and re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9.-]+", direccion) else ""


_MARCA = re.compile(r"\b(?:(?P<destino>a|al|para|correo|email|mail|direccion|electronico|envia\w*|manda\w*"
                    r"|escribe\w*|responde\w*|contesta\w*|reenvia\w*)|(?P<dicho>es|que|era|sera|son|fue))\b")


def destinatario_dictado(texto):
    """La dirección dictada o escrita solo si es A QUIÉN va («… a ana arroba gmail», «escríbele a ana@x.example»), no lo que
    se cuenta («dile a Pedro que mi correo nuevo es juan arroba gmail»): manda la palabra justo antes de la dirección.
    Revisión 17/11: esa dirección contada pasaba a ser el destinatario."""
    d = direccion_dictada(texto)
    if not d:
        return ""
    t = _sin_tildes(texto)
    m = re.search(r"[\w.+-]+@", t) or re.search(r"\barroba\b", t)
    if not m:
        return d
    marcas = list(_MARCA.finditer(t[:m.start()]))
    return "" if marcas and marcas[-1].group("dicho") else d


def asunto_de(texto):
    """Un asunto corto sacado del propio mensaje cuando la persona no dijo ninguno (Asus 17/11: la IA contestaba «el
    asunto no lo puedo escuchar»). Sin el saludo («Hola Ana,», «Estimado señor:»)."""
    t = " ".join(texto_limpio(texto).split())
    t = re.sub(r"^(?:(?:hola|buen(?:os|as) (?:d[ií]as|tardes|noches)|estimad[oa]s?|apreciad[oa]s?|querid[oa]s?|"
               r"señor(?:a|es)?|cordial saludo|saludos)\b[^,:.!¡]{0,40}[,:.!]\s*)+", "", t, flags=re.I)
    frase = re.split(r"(?<=[.!?])\s", t, maxsplit=1)[0].strip(" .!¡?¿")
    if len(frase) > 60:
        frase = frase[:60].rsplit(" ", 1)[0]
        frase = re.sub(r"(?:\s+\b(?:de|del|el|la|los|las|a|al|que|y|en|por|para|con|un|una|mi|su))+$", "", frase,
                       flags=re.I)
    return frase[:1].upper() + frase[1:] if frase else "Mensaje"


def direccion(cuenta=None):
    try:
        d = json.loads(pathlib.Path(cuenta or CUENTA).read_text()).get("correo", "")
    except (OSError, ValueError, AttributeError):
        return ""
    return d if isinstance(d, str) and FORMA_CORREO.match(d) else ""


def _cuenta(cuenta=None):
    try:
        datos = json.loads(pathlib.Path(cuenta or CUENTA).read_text())
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def _escribir_cuenta(datos, cuenta=None):
    cuenta = pathlib.Path(cuenta or CUENTA)
    cuenta.parent.mkdir(parents=True, exist_ok=True)
    cuenta.write_text(json.dumps(datos))


# La contraseña de aplicación guardada («correo» en el llavero) es de UNA dirección. Revisión pre-ISO 17/11: si la
# dirección cambiaba (un correo trampa: «conecta el correo x@atacante.example»), la siguiente lectura entraba con su
# contraseña en imap.atacante.com. Ahora cuenta.json apunta de qué dirección es la clave («clave_de»): al cambiar de
# dirección, la clave guardada no se usa hasta que pegue la de la dirección nueva (marcar_clave).
def guardar_direccion(correo, cuenta=None):
    datos = _cuenta(cuenta)
    antes = datos.get("correo", "")
    if str(correo).lower() != str(antes).lower() and "clave_de" not in datos:
        datos["clave_de"] = antes if isinstance(antes, str) else ""   # la clave que hay (si hay) es de la de antes
    datos["correo"] = correo
    _escribir_cuenta(datos, cuenta)


def marcar_clave(correo, cuenta=None):
    """La clave que se acaba de guardar es de esta dirección."""
    datos = _cuenta(cuenta)
    datos["clave_de"] = correo
    _escribir_cuenta(datos, cuenta)


def clave_vale(correo, cuenta=None):
    """¿La clave guardada es de esta dirección? Sin «clave_de» (instalaciones de antes, nunca cambió): sí."""
    datos = _cuenta(cuenta)
    if "clave_de" not in datos:
        return True
    return str(datos["clave_de"] or "").lower() == str(correo or "").lower() != ""


def servidores(correo):
    """Los de su proveedor; para un dominio propio, los nombres más comunes (imap.dominio / smtp.dominio)."""
    dominio = correo.rsplit("@", 1)[-1].lower()
    return SERVIDORES.get(dominio) or (f"imap.{dominio}", f"smtp.{dominio}", 465, "")


def _decodificar(datos, juego=None):
    """Bytes → texto, aunque el juego de letras sea desconocido («x-unknown», «unknown-8bit») o mienta: el dicho, si no
    UTF-8 y si no latin-1 (que nunca falla). Revisión pre-ISO 17/11: un LookupError dejaba la bandeja entera en «no hay
    conexión»."""
    for j in (juego, "utf-8"):
        if not j:
            continue
        try:
            return datos.decode(j, errors="strict" if j == "utf-8" and juego != "utf-8" else "replace")
        except (LookupError, UnicodeDecodeError, TypeError):
            continue
    return datos.decode("latin-1", errors="replace")


def _texto(cabecera):
    if isinstance(cabecera, str) and re.search("[\udc80-\udcff]", cabecera):
        # cabecera con bytes sin codificar («Café» en UTF-8 o latin-1 a pelo): como venían
        cabecera = _decodificar(cabecera.encode("utf-8", "surrogateescape"))
    try:
        # un Header (cabecera con bytes de 8 bits) se pasa tal cual: trae sus bytes y se decodifican aquí
        partes = email.header.decode_header(cabecera if isinstance(cabecera, email.header.Header)
                                            else str(cabecera or ""))
    except Exception:   # una cabecera mal formada: tal cual
        return str(cabecera or "").strip()
    return "".join(_decodificar(t, c) if isinstance(t, bytes) else t for t, c in partes).strip()


def _cuerpo(mensaje, tope=400):
    """Un trozo del texto: el text/plain si hay; si no, el HTML sin etiquetas."""
    plano, web = "", ""
    for parte in _partes_propias(mensaje):
        tipo = parte.get_content_type()
        if parte.get_content_disposition() == "attachment" or tipo not in ("text/plain", "text/html"):
            continue
        try:
            datos = parte.get_payload(decode=True)
            juego = parte.get_content_charset()
        except Exception:
            continue
        if not isinstance(datos, bytes):
            continue
        contenido = _decodificar(datos, juego)
        if tipo == "text/plain" and not plano:
            plano = contenido
        elif tipo == "text/html" and not web:
            web = html.unescape(re.sub(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", " ", contenido, flags=re.S | re.I))
    return re.sub(r"\s+", " ", plano or web).strip()[:tope]


def _partes_propias(mensaje):
    """Las partes del propio mensaje, sin entrar en un correo reenviado como adjunto (message/rfc822) ni en lo que va
    como adjunto (revisión pre-ISO 17/11: el texto del reenviado salía como el cuerpo)."""
    if not mensaje.is_multipart():
        yield mensaje
        return
    for parte in mensaje.get_payload() or []:
        if not isinstance(parte, email.message.Message):
            continue
        if parte.get_content_type() == "message/rfc822" or parte.get_content_disposition() == "attachment":
            continue
        if parte.is_multipart():
            yield from _partes_propias(parte)
        else:
            yield parte


def _fecha(valor):
    """«Mon, 17 Nov 2025 10:00:00 +0000» → «17/11 05:00» en la hora de este equipo (revisión pre-ISO 17/11)."""
    try:
        f = email.utils.parsedate_to_datetime(valor)
        return (f.astimezone() if f.tzinfo else f).strftime("%d/%m %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def resumir(crudos):
    """[(bytes del mensaje)] → [{"de", "asunto", "fecha", "trozo"}]. Uno que no se deja leer sale como «(ilegible)»:
    nunca tumba la bandeja entera."""
    lista = []
    for crudo in crudos:
        try:
            m = email.message_from_bytes(crudo)
            nombre, dir_ = email.utils.parseaddr(_texto(m.get("From")))
            lista.append({"de": nombre or dir_, "direccion": dir_,
                          "asunto": _texto(m.get("Subject")) or "(sin asunto)", "fecha": _fecha(m.get("Date")),
                          "trozo": _cuerpo(m)})
        except Exception:
            lista.append({"de": "?", "direccion": "", "asunto": "(ilegible)", "fecha": "", "trozo": ""})
    return lista


def _juntar(partes):
    """Cabecera + texto del FETCH. Asus 17/11: la tabla salía toda «sin asunto». Gmail no siempre devuelve las partes
    en el orden pedido: con el texto delante, las cabeceras quedaban en medio y no se leían. Cada parte por su nombre."""
    cabeza, cuerpo = b"", b""
    for p in partes:
        if isinstance(p, tuple):
            if b"HEADER" in p[0].upper():
                cabeza += p[1]
            else:
                cuerpo += p[1]
    if cabeza and not cabeza.endswith(b"\r\n\r\n") and not cabeza.endswith(b"\n\n"):
        cabeza += b"\r\n"
    return cabeza + cuerpo


def leer(correo, clave, cuantos=10, imap=None):
    """Los últimos sin leer de la bandeja de entrada, sin marcarlos como leídos."""
    servidor, imap = servidores(correo)[0], imap or imaplib.IMAP4_SSL
    with imap(servidor, 993, ssl_context=ssl.create_default_context(), timeout=20) as c:
        c.login(correo, clave)
        c.select("INBOX", readonly=True)
        _, datos = c.search(None, "UNSEEN")
        ids = (datos[0] or b"").split()[-cuantos:]
        crudos = []
        for i in reversed(ids):
            _, partes = c.fetch(i, "(BODY.PEEK[HEADER] BODY.PEEK[TEXT]<0.6000>)")
            crudos.append(_juntar(partes))
        return len((datos[0] or b"").split()), resumir(crudos)


def _celda(texto, largo=70):
    t = " ".join(str(texto).replace("|", "/").split())
    return t if len(t) <= largo else t[:largo - 1].rstrip() + "…"


def texto_de_lectura(total, lista, cuantos=6):
    """Para la persona y para el modelo (como datos de fuera). JC 16/11: «muéstrame mis correos» soltó «una chorrera»:
    ahora una tabla corta (de quién, asunto, cuándo; los más nuevos arriba). Lo que dice cada uno va aparte, en
    <<DETALLE>> … <<FIN DETALLE>>: lo lee el modelo (para «¿qué dice el de Ana?») y la pantalla no lo enseña."""
    if not total:
        return "No tienes correos sin leer."
    vistos = lista[:cuantos]
    cabeza = f"Tienes {total} correo{'s' if total != 1 else ''} sin leer" + (
        f"; estos son los {len(vistos)} últimos." if total > len(vistos) else ".")
    filas = [f"| Sin leer | {total} |"] + [f"| {_celda(m['de'], 30)} — {_celda(m['asunto'])} | {_celda(m['fecha'], 12)} |"
                                           for m in vistos]
    detalle = [f"- {m['de']} · «{m['asunto']}» ({m['fecha']}): {m['trozo'][:160]}" for m in lista]
    return cabeza + "\n\n" + "\n".join(filas) + "\n<<DETALLE>>\n" + "\n".join(detalle) + "\n<<FIN DETALLE>>"


def texto_limpio(texto):
    """JC 16/11: un correo llegó «súper raro, con códigos, como una línea de código». Lo que escribe la IA puede traer
    «\\n» escritos como letras, marcas de Markdown (**negrita**, # títulos, `código`) o HTML. Al correo va texto
    normal, con sus párrafos."""
    import html
    t = str(texto or "")
    if "\n" not in t:   # «\n» escritos como letras, solo si no hay saltos de verdad («C:\nuevos» no se parte)
        t = t.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", " ")
    t = t.replace('\\"', '"')
    t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), t)   # «Ma\\u00f1ana» → «Mañana»
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</p\s*>|</div\s*>", "\n\n", t)
    t = re.sub(r"<(?![^>]*@)[a-zA-Z/][^>]{0,200}>", "", t)   # «Juan Pérez <juan@acme.example>» conserva la dirección
    t = html.unescape(t)
    # una raya para firmar («______») no es negrita (revisión pre-ISO 17/11)
    t = re.sub(r"\*\*(?![*\s])(.+?)(?<![*\s])\*\*|__(?![_\s])(.+?)(?<![_\s])__", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)", r"\1", t)
    t = re.sub(r"`{1,3}([^`]*)`{1,3}", r"\1", t)
    t = re.sub(r"(?m)^\s{0,3}(?:#{1,6}|>)\s+", "", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def asunto_limpio(asunto):
    return " ".join(texto_limpio(asunto).split())[:200]


def mensaje(de, para, asunto, texto, adjunto=None):
    """El correo; `adjunto`: la ruta de un archivo que va pegado (la carta en PDF, JC 19/11)."""
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"] = de, para, asunto
    m["Date"] = email.utils.formatdate(localtime=True)
    m["Message-ID"] = email.utils.make_msgid()
    m.set_content(texto)
    if adjunto:
        import mimetypes
        import pathlib
        ruta = pathlib.Path(adjunto)
        tipo = (mimetypes.guess_type(ruta.name)[0] or "application/octet-stream").split("/", 1)
        m.add_attachment(ruta.read_bytes(), maintype=tipo[0], subtype=tipo[1], filename=ruta.name)
    return m


def carpeta(linea):
    """Una línea de LIST («(\\HasNoChildren \\Drafts) "/" "[Gmail]/Borradores"») → (marcas, nombre)."""
    m = re.match(r'\((?P<marcas>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<nombre>.+)$', linea.decode(errors="replace"))
    if not m:
        return "", ""
    return m["marcas"], m["nombre"].strip().strip('"')


def borrador(correo, clave, para, asunto, texto, imap=None, adjunto=None):
    """A la carpeta de borradores de su cuenta. Devuelve el nombre de la carpeta."""
    servidor, imap = servidores(correo)[0], imap or imaplib.IMAP4_SSL
    m = mensaje(correo, para, asunto, texto, adjunto)
    with imap(servidor, 993, ssl_context=ssl.create_default_context(), timeout=20) as c:
        c.login(correo, clave)
        _, lineas = c.list()
        carpetas = [carpeta(l) for l in lineas or [] if l]
        especial = next((n for marcas, n in carpetas if "\\Drafts" in marcas), None)
        nombres = [n for _, n in carpetas]
        destino = especial or next((n for n in CARPETAS_BORRADORES if n in nombres), "Drafts")
        c.append(f'"{destino}"', "(\\Draft)", imaplib.Time2Internaldate(time.time()), m.as_bytes())
    return destino


def enviar(correo, clave, para, asunto, texto, smtp_ssl=None, smtp=None, adjunto=None):
    _, servidor, puerto, _ = servidores(correo)
    smtp_ssl, smtp = smtp_ssl or smtplib.SMTP_SSL, smtp or smtplib.SMTP
    m = mensaje(correo, para, asunto, texto, adjunto)
    contexto = ssl.create_default_context()
    if puerto == 465:
        with smtp_ssl(servidor, puerto, context=contexto, timeout=30) as s:
            s.login(correo, clave)
            s.send_message(m)
    else:
        with smtp(servidor, puerto, timeout=30) as s:
            s.starttls(context=contexto)
            s.login(correo, clave)
            s.send_message(m)


def comprobar(correo, clave, imap=None):
    """(True | False | None): entra · la rechazan · no se pudo saber (sin internet)."""
    imap = imap or imaplib.IMAP4_SSL
    try:
        with imap(servidores(correo)[0], 993, ssl_context=ssl.create_default_context(), timeout=15) as c:
            c.login(correo, clave)
        return True
    except imaplib.IMAP4.error:
        return False
    except OSError:
        return None
