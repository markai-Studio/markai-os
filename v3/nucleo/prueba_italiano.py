# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_italiano · el camino rápido en italiano: cada orden conocida llega a una regla de verdad y las respuestas
fijas salen en italiano (mismo método que prueba_ingles.py)."""
import datetime
import re
import unittest

import italiano
import rapido
import rutas

AHORA = datetime.datetime(2026, 12, 14, 10, 0)

# italiano → lo que tiene que hacer el camino rápido (herramienta, acción y, si importa, los datos)
CASOS = {
    "Markai, metti il tema scuro": ("sistema", "tema", {"que": "oscuro"}),
    "passa alla modalità chiara": ("sistema", "tema", {"que": "claro"}),
    "alza il volume": ("sistema", "volumen", {"modo": "subir"}),
    "abbassa il volume": ("sistema", "volumen", {"modo": "bajar"}),
    "muto": ("sistema", "volumen", {"modo": "silenciar"}),
    "metti il volume al 40%": ("sistema", "volumen", None),
    "alza la luminosità": ("sistema", "brillo", {"modo": "subir"}),
    "abbassa la luminosità": ("sistema", "brillo", {"modo": "bajar"}),
    "apri la calcolatrice": ("apps", "abrir", None),
    "apri i miei documenti": ("archivos", "abrir", None),
    "apri youtube": ("web", "abrir", None),
    "chiudi firefox": ("apps", "cerrar", None),
    "installa vlc": ("paquetes", "instalar", {"nombre": "vlc"}),
    "per favore installa OBS Studio": ("paquetes", "instalar", None),
    "disinstalla vlc": ("paquetes", "quitar", {"nombre": "vlc"}),
    "metti un timer di 5 minuti": ("sistema", "temporizador", {"segundos": "300"}),
    "timer da dieci minuti": ("sistema", "temporizador", {"segundos": "600"}),
    "metti una sveglia alle 7": ("sistema", "recordatorio", None),
    "svegliami alle 6:30": ("sistema", "recordatorio", None),
    "ricordami di prendere la medicina tra 1 minuto": ("sistema", "recordatorio", None),
    "ricordami alle 7 di sera di chiamare mamma": ("sistema", "recordatorio", None),
    "aggiungi pane e latte alla lista della spesa": ("secretaria", "lista_agregar", {"lista": "mercado"}),
    "cosa c'è nella lista della spesa": ("secretaria", "lista_ver", {"lista": "mercado"}),
    "che tempo fa a Roma": ("web", "clima", None),
    "fai uno screenshot": ("sistema", "captura", {}),
    "blocca lo schermo": ("sistema", "bloquear", {}),
    "spegni il wifi": ("red", "apagar", {}),
    "accendi il bluetooth": ("equipo", "bluetooth", {"que": "encender"}),
    "spegni il computer": ("sistema", "apagar", {}),
    "riavvia il computer": ("sistema", "reiniciar", {}),
    "quanto spazio mi resta": ("sistema", "estado", {"que": "disco"}),
    "svuota il cestino": ("archivos", "vaciar_papelera", {}),
}


class OrdenesEnItaliano(unittest.TestCase):
    def test_cada_orden_llega_a_su_regla(self):
        for it, (herramienta, accion, datos) in CASOS.items():
            with self.subTest(it):
                es = italiano.a_espanol(it)
                self.assertIsNotNone(es, it)
                r = rapido.buscar(es, AHORA)
                self.assertIsNotNone(r, f"{it} → {es}")
                self.assertEqual(r[:3], ("hacer", herramienta, accion), f"{it} → {es} → {r}")
                if datos:
                    for k, v in datos.items():
                        self.assertEqual(r[3].get(k), v, f"{it} → {es} → {r}")

    def test_hora_fecha_parar_deshacer(self):
        self.assertEqual(rapido.buscar(italiano.a_espanol("che ore sono"), AHORA)[0], "decir")
        self.assertEqual(rapido.buscar(italiano.a_espanol("che giorno è oggi"), AHORA)[0], "decir")
        for parar in ("stop", "basta", "fermati", "smettila", "annulla", "Markai, basta"):
            self.assertEqual(rapido.buscar(italiano.a_espanol(parar)), ("parar",), parar)
        for deshacer in ("annulla l'ultima", "torna indietro", "non era quello che volevo"):
            self.assertEqual(rapido.buscar(italiano.a_espanol(deshacer)), ("deshacer",), deshacer)

    def test_lo_desconocido_va_a_la_ia(self):
        for it in ("scrivimi una poesia sul mare", "qual è la capitale della Spagna", "cancella la cartella Vecchie foto",
                   "ciao", ""):
            self.assertIsNone(italiano.a_espanol(it), it)

    def test_los_datos_no_se_pierden(self):
        self.assertEqual(italiano.a_espanol("ricordami di prendere la medicina tra 10 minuti"),
                         "recuérdame prendere la medicina en 10 minutos")
        r = rapido.buscar(italiano.a_espanol("aggiungi uova alla lista della spesa"), AHORA)
        self.assertIn("uova", r[3]["cosas"])
        self.assertEqual(italiano.a_espanol("alle 7 di sera ricordami di chiamare mamma"), None)
        self.assertEqual(italiano.a_espanol("ricordami alle 7 di sera di chiamare mamma"),
                         "recuérdame a las 19 chiamare mamma")


class RespuestasEnItaliano(unittest.TestCase):
    def test_respuestas(self):
        casos = {
            "Listo, tema oscuro.": "Fatto, tema scuro.",
            "Ya tienes el tema claro.": "Hai già il tema chiaro.",
            "Volumen al 40 %.": "Volume al 40%.",
            "Brillo subido.": "Luminosità alzata.",
            "Listo, ya tienes Calculadora en pantalla.": "Fatto, ho aperto la calcolatrice.",
            "Listo, te aviso en 5 minutos.": "Fatto, ti avviso tra 5 minuti.",
            "Listo: mañana a las 07:00 te recuerdo «Alarma».": "Fatto: domani alle 07:00 ti ricordo «Alarma».",
            "Son las 15:22.": "Sono le 15:22.",
            "Son las 1:05.": "È l'una e 05.",
            "Hoy es lunes, 14 de diciembre de 2026.": "Oggi è lunedì 14 dicembre 2026.",
            "Pantalla bloqueada.": "Schermo bloccato.",
        }
        for es, it in casos.items():
            self.assertEqual(italiano.a_italiano(es), it)

    def test_lo_que_ya_esta_en_italiano_no_cambia(self):
        for t in ("Fatto.", "Ciao, sono Markai OS.", "", None):
            self.assertEqual(italiano.a_italiano(t), t)

    def test_lo_que_falta_sale_igual_y_se_apunta(self):
        with self.assertLogs("markai.italiano", "INFO"):
            self.assertEqual(italiano.a_italiano("Dime cuál prefieres de las tres."), "Dime cuál prefieres de las tres.")


# (español, italiano esperado) por familia de respuesta; None = solo se exige que no quede español
FAMILIAS = [
    ("Listo, ya tienes la calculadora en pantalla.", "Fatto, ho aperto la calcolatrice."),
    ("No encuentro ningún programa que se llame «Zorro».", "Non trovo nessun programma che si chiami «Zorro»."),
    ("No he podido abrir Firefox.", "Non sono riuscita ad aprire Firefox."),
    ("No veo abierta la ventana de Firefox.", "Non vedo aperta nessuna finestra di Firefox."),
    ("No veo abierta la ventana de la calculadora.", "Non vedo aperta nessuna finestra della calcolatrice."),
    ("Listo, cerré Firefox.", "Fatto, ho chiuso Firefox."),
    ("No veo programas abiertos.", "Non vedo programmi aperti."),
    ("Tienes abiertos: Firefox, Calculadora.", "Hai aperti: Firefox, Calculadora."),
    ("Ahí tienes Informe.pdf.", "Ecco Informe.pdf."),
    ("Te abrí la papelera. Tiene 3 cosas.", "Ti ho aperto il cestino. Ci sono 3 cose."),
    ("Te abrí la papelera. Tiene 1 cosa.", "Ti ho aperto il cestino. C'è 1 cosa."),
    ("La papelera ya está vacía.", "Il cestino è già vuoto."),
    ("Papelera vacía: borré para siempre 4 cosas.", "Cestino svuotato: ho cancellato per sempre 4 cose."),
    ("Listo: pasé 2 archivos de Descargas a la papelera. Puedes recuperarlos.",
     "Fatto: ho spostato 2 file da Descargas nel cestino. Puoi recuperarli."),
    ("No encuentro «nota.txt» en tu carpeta personal. En tu carpeta personal hay: a.txt, b.txt.",
     "Non trovo «nota.txt» nella tua cartella personale. Nella tua cartella personale ci sono: a.txt, b.txt."),
    ("Te quedan 120 GB libres en el disco.", "Ti restano 120 GB liberi sul disco."),
    ("Te queda el 80 % de batería y se está cargando.", "Ti resta il 80% di batteria e si sta caricando."),
    ("Dime si lo subo, lo bajo o a cuánto lo pongo.", "Dimmi se lo alzo, lo abbasso o a quanto lo metto."),
    ("Apagando el equipo. Hasta luego.", "Spengo il computer. A dopo."),
    ("Reiniciando el equipo. Vuelvo enseguida.", "Riavvio il computer. Torno subito."),
    ("No he podido bloquear la pantalla.", "Non sono riuscita a bloccare lo schermo."),
    ("No he podido hacer la captura.", "Non sono riuscita a fare lo screenshot."),
    ("Dime cuánto tiempo: por ejemplo, 5 minutos.", "Dimmi quanto tempo: per esempio, 5 minuti."),
    ("No tienes ningún temporizador puesto.", "Non hai nessun timer impostato."),
    ("Faltan 2 min (el temporizador de 5 min).", "Mancano 2 min (il timer da 5 min)."),
    ("Quitado el temporizador de 5 min. Si fue sin querer, dime «deshaz».",
     "Tolto il timer da 5 min. Se è stato un errore, dimmi «annulla l'ultima»."),
    ("Listo: cada día a las 8:00 te recuerdo «pastilla». Para quitarlo, dime «ya no me recuerdes pastilla».",
     "Fatto: ogni giorno alle 8:00 ti ricordo «pastilla». Per toglierlo, dimmi «non ricordarmi più pastilla»."),
    ("Dime qué te recuerdo.", "Dimmi cosa ti ricordo."),
    ("No tienes recordatorios pendientes.", "Non hai promemoria impostati."),
    ("Quitado: «pastilla» (cada día a las 8:00). Si fue sin querer, dime «deshaz».",
     "Tolto: «pastilla» (ogni giorno alle 8:00). Se è stato un errore, dimmi «annulla l'ultima»."),
    ("Agregado a la lista mercado: pan, leche. Ahora tiene 2.", "Aggiunto alla lista mercado: pan, leche. Ora ne ha 2."),
    ("En la lista mercado hay 1 cosa.", "Nella lista mercado c'è 1 cosa."),
    ("En la lista mercado hay 3 cosas.", "Nella lista mercado ci sono 3 cose."),
    ("No tienes ninguna lista todavía. Dime, por ejemplo, «agrega leche a la lista del mercado».",
     "Non hai ancora nessuna lista. Dimmi, per esempio, «aggiungi il latte alla lista della spesa»."),
    ("En Cali: 24 °C, con lluvia suave (se siente como 28 °C). Hoy entre 18 y 28 °C; lluvia: 30 %.",
     "A Cali: 24 °C, con pioggia leggera (percepiti 28 °C). Oggi tra 18 e 28 °C; pioggia: 30%."),
    ("En Cali: 24 °C, despejado. Hoy entre 18 y 28 °C.", "A Cali: 24 °C, sereno. Oggi tra 18 e 28 °C."),
    ("Mañana en Cali: entre 9 y 18 °C, nublado. Probabilidad de lluvia: 60 %.",
     "Domani a Cali: tra 9 e 18 °C, nuvoloso. Probabilità di pioggia: 60%."),
    ("No encuentro la ciudad «Xyz». Dímela de otra forma, por ejemplo «Cali, Colombia».", None),
    ("Son las 3:05.", "Sono le 3:05."),
    ("Estás conectado al wifi «Casa».", "Sei collegato al wifi «Casa»."),
    ("Estás conectado por cable, pero sin internet.", "Sei collegato via cavo, ma senza internet."),
    ("Wifi apagado.", "Wifi spento."),
    ("Bluetooth apagado.", "Bluetooth spento."),
    ("No veo redes wifi cerca.", "Non vedo reti wifi vicine."),
    ("Instalado vlc.", "Installato vlc."),
    ("vlc ya estaba instalado.", "vlc era già installato."),
    ("«vlc» no está instalado.", "«vlc» non è installato."),
    ("Ahora no tengo internet, así que no puedo ponerte «Shakira». Revisa el wifi (arriba a la derecha) y pídemelo otra vez.",
     None),
    ("La pantalla está bloqueada. Desbloquéala y lo hago.", "Lo schermo è bloccato. Sbloccalo e lo faccio."),
    ("Eso lo hace el administrador del equipo.", "Questo lo fa l'amministratore del computer."),
]
SIN_IA = [t for t, _ in FAMILIAS]


class FamiliasNuevas(unittest.TestCase):
    def test_familias(self):
        for es, it in FAMILIAS:
            with self.subTest(es):
                if it:
                    self.assertEqual(italiano.a_italiano(es), it)

    def test_nada_queda_en_espanol(self):
        for es in SIN_IA:
            with self.subTest(es):
                r = italiano.a_italiano(es)
                self.assertIsNone(italiano._ESPANOL.search(re.sub(r"«[^»]*»|\S+\.(?:txt|pdf)|\bCalculadora\b", "", r)), r)

    def test_varias_frases_seguidas(self):
        self.assertEqual(italiano.a_italiano("Pantalla bloqueada. Listo."), "Schermo bloccato. Fatto.")

    def test_hora_fecha_reales(self):
        self.assertEqual(italiano.a_italiano(rutas._hora(None, AHORA)[1]), "Sono le 10:00.")


if __name__ == "__main__":
    unittest.main()
