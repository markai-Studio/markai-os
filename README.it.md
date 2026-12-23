<p align="center">
  <img src="docs/demo.gif" alt="Markai OS: parli al PC e lo fa" width="320">
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="sistema/debian/tema/kit/logo/markai-os-oscuro.svg">
    <img src="sistema/debian/tema/kit/logo/markai-os-claro.svg" alt="Markai OS" width="360">
  </picture>
</h1>

<p align="center">
  <b>Parli al tuo PC e ti dà retta.</b><br>
  Un sistema operativo agentico, libero e gratuito, basato su Kubuntu, con un agente nativo che ti parla, ti ascolta e fa le cose al posto tuo.
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.es.md">Español</a> · <b>Italiano</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licenza-GPL--3.0-blue" alt="Licenza GPL-3.0"></a>
  <img src="https://img.shields.io/badge/versione-beta-orange" alt="Beta">
  <img src="https://img.shields.io/badge/basato%20su-Kubuntu-0079C1" alt="Basato su Kubuntu">
  <a href="https://github.com/markai-Studio/markai-os/stargazers"><img src="https://img.shields.io/github/stars/markai-Studio/markai-os?style=social" alt="Stelle su GitHub"></a>
</p>

<p align="center">
  <a href="https://markaistudio.com/it/markai-os"><b>⬇ Scarica Markai OS</b></a> ·
  Beta · italiano, spagnolo e inglese · GPL-3.0
</p>

---

## Perché

Un agente di IA che può mettere le mani sul tuo computer può anche sbagliare, o farsi ingannare da quello che legge. Per questo in Markai OS i freni stanno nel sistema, non nell'IA: niente di delicato senza il tuo «sì».

## Cosa fa

- **Ti parla e ti capisce.** Gli parli e ti risponde a voce. Anche senza internet.
- **Più cose con una frase sola.** «Metti una sveglia alle 7 e segna il pane nella lista»: fa tutto in un colpo.
- **Impara le tue abitudini.** «Fammi un riassunto ogni mattina alle 7» oppure «modalità lavoro», e lo fa da solo.
- **Per le cose importanti ti chiede il «sì».** Questi freni sono scritti nel codice del sistema, non nell'IA, quindi lei non può aggirarli.

## Sicuro per progetto

L'IA si limita a proporre; ogni azione passa da `decidir()` in [`v3/nucleo/frenos.py`](v3/nucleo/frenos.py) prima di toccare qualsiasi cosa. Livelli, scritti nel codice:
- **Libero:** le cose di tutti i giorni e quelle reversibili (ciò che cancelli finisce nel cestino).
- **Con il tuo «sì»:** le cose importanti, come installare un programma («Procedo?»).
- **Solo con il pulsante o un codice:** le cose più delicate.
- **Mai:** cancellare l'intera cartella, toccare i file delle chiavi, gestire password o pagamenti. Neanche con il tuo «sì».
- **Il terminale:** non apre mai una finestra di terminale. Esegue un comando alla volta, mostrato per intero, solo con il tuo «sì»; le cose delicate o da amministratore, con un codice che cambia ogni volta. I file, solo dentro la tua cartella personale e la chiavetta USB.

Quello che legge fuori (una pagina web, un'email) non vale mai come ordine.

## Con o senza internet

Le cose di tutti i giorni le risolve sul tuo computer, senza nessun servizio online.
Con internet va meglio: durante l'installazione colleghi il tuo account **gratuito** di **Groq** o **Gemini**, e risponde molto più in fretta
e capisce di più (quello che chiedi a quell'IA passa dal suo servizio). In più ti avvisa quando c'è un aggiornamento.

## Scaricalo

**https://markaistudio.com/it/markai-os** → «Scarica Markai OS».

La ISO pesa **4,8 GB** (su GitHub non ci sta). Nella stessa pagina trovi anche il checksum SHA256 per verificarla.

⭐ Se ti piace, lascia una stella qui in alto: è così che anche altri lo trovano.

## Requisiti

- Un PC a 64 bit (Intel o AMD) con **UEFI**. Sui computer con il vecchio BIOS non si avvia.
- Una chiavetta **USB da 8 GB** o più.

L'abbiamo provato su un portatile di oltre 12 anni con UEFI; su un computer più recente va più veloce.

## Installazione

1. **Scarica** la ISO dal sito.
2. **Scrivila sulla chiavetta** con [balenaEtcher](https://etcher.balena.io/) (Windows, Mac, Linux) o [Rufus](https://rufus.ie/) (Windows).
   Tutto quello che c'è sulla chiavetta verrà cancellato.
3. **Avvia dalla chiavetta**: con la USB inserita, accendi il PC e premi il tasto del menu di avvio
   (di solito F12, F11 o Esc). Scegli la chiavetta e segui i passaggi a schermo.

Puoi provarlo dalla chiavetta prima di installarlo, e installarlo accanto a Windows.

**Se lo installi accanto a Windows:** prima, da Windows, disattiva l'«Avvio rapido» e la crittografia del dispositivo (BitLocker). Per avviare dalla chiavetta, premi Esc all'accensione e scegli la voce che inizia con «UEFI:».

## Il codice

| Cartella | Cosa contiene |
|---|---|
| [`v3/`](v3) | L'agente: motore, braccio (le azioni), barra, dock, voce e udito |
| [`sistema/`](sistema) | Quello che trasforma Kubuntu in Markai OS: tema, installer, ISO e aggiornamenti firmati |
| [`agente/`](agente) | I freni e i test della prima versione dell'agente |

## Bug, idee e contributi

- Hai trovato un bug o hai un'idea? Apri una *issue* qui o scrivici a **info@markaistudio.com**.
- I contributi (*pull request*) sono benvenuti. È una beta: nessuna garanzia.

## Licenze

- **Codice:** GPL-3.0-or-later ([`LICENSE`](LICENSE)).
- **Grafica** (sfondi, tema, icone, voce registrata…): CC BY-SA 4.0 ([`LICENSE-ARTE`](LICENSE-ARTE)).
- **Materiale di terzi** (modelli, font, programmi di terzi): ognuno con la sua licenza ([`CREDITOS.md`](CREDITOS.md)).
- Il nome «Markai», «Markai OS» e il logo sono marchi di Markai Studio ([`MARCA.md`](MARCA.md)).

**Se ti piace, lascia una ⭐.** Ci aiuta a farlo conoscere a più persone.

---

<p align="center">Markai Studio · <a href="https://markaistudio.com/it">markaistudio.com</a></p>

---

<p align="center"><b>⭐ Se ti piace, lascia una stella: è così che anche altri lo trovano.</b></p>
