<p align="center">
  <img src="docs/demo.gif" alt="Markai OS: le hablas al PC y lo hace" width="320">
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="sistema/debian/tema/kit/logo/markai-os-oscuro.svg">
    <img src="sistema/debian/tema/kit/logo/markai-os-claro.svg" alt="Markai OS" width="360">
  </picture>
</h1>

<p align="center">
  <b>Le hablas a tu PC y te hace caso.</b><br>
  Sistema operativo agéntico, libre y gratis, basado en Kubuntu: un agente que te habla, te escucha y hace las cosas por ti.
</p>

<p align="center"><a href="README.md">English</a> · <b>Español</b> · <a href="README.it.md">Italiano</a></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-GPL--3.0-blue" alt="Licencia GPL-3.0"></a>
  <img src="https://img.shields.io/badge/versi%C3%B3n-beta-orange" alt="Beta">
  <img src="https://img.shields.io/badge/basado%20en-Kubuntu-0079C1" alt="Basado en Kubuntu">
  <a href="https://github.com/markai-Studio/markai-os/stargazers"><img src="https://img.shields.io/github/stars/markai-Studio/markai-os?style=social" alt="Estrellas en GitHub"></a>
</p>

<p align="center">
  <a href="https://markaistudio.com/markai-os"><b>⬇ Descargar Markai OS</b></a> ·
  Beta · español, inglés e italiano · GPL-3.0
</p>

---

## Por qué

Un agente de IA que puede tocar tu equipo también puede equivocarse o dejarse engañar por lo que lee. Por eso en Markai OS los frenos van en el sistema, no en la IA: nada delicado sin tu «sí».

## Qué hace

- **Te habla y te entiende.** Le hablas y te responde en voz alta. También sin internet.
- **Varias cosas con una frase.** «Pon una alarma a las 7 y anota pan en la lista»: lo hace todo de una vez.
- **Aprende tus rutinas.** «Dame un resumen cada mañana a las 7» o «modo trabajo», y lo hace solo.
- **Lo importante te pide tu «sí».** Esos frenos están escritos en el código del sistema, no en la IA, así que ella no se los puede saltar.

## Seguro por diseño

La IA solo propone; cada acción pasa por `decidir()` en [`v3/nucleo/frenos.py`](v3/nucleo/frenos.py) antes de tocar nada. Niveles, en código:
- **Libre:** lo cotidiano y lo reversible (lo borrado va a la papelera).
- **Con tu «sí»:** lo importante, como instalar un programa («¿lo hago?»).
- **Solo con el botón o un código:** lo muy delicado.
- **Nunca:** borrar tu carpeta entera, tocar archivos de claves, manejar contraseñas ni pagos. Ni con tu «sí».
- **La terminal:** nunca abre una ventana de terminal. Ejecuta una orden cada vez, a la vista entera y solo con tu «sí»; lo delicado o de administrador, con un código que cambia cada vez. Los archivos, solo dentro de tu carpeta personal y tu memoria USB.

Lo que lee fuera (una web, un correo) nunca cuenta como orden.

## Con o sin internet

Lo de cada día lo resuelve en tu propio ordenador, sin ningún servicio de internet.
Con internet va mejor: al instalar conectas tu cuenta **gratis** de **Groq** o **Gemini** y contesta mucho más rápido
y entiende más (lo que le pidas a esa IA pasa por su servicio). Además te avisa cuando hay una actualización.

## Descargar

**https://markaistudio.com/markai-os** → «Descargar Markai OS».

La ISO pesa **4,8 GB** (no cabe en GitHub). En esa página está también la suma SHA256 para comprobarla.

⭐ Si te gusta, dale una estrella aquí arriba: es lo que hace que otros lo encuentren.

## Requisitos

- Un PC de 64 bits (Intel o AMD) con **UEFI**. En equipos con BIOS antigua no arranca.
- Una memoria **USB de 8 GB** o más.

Lo probamos en un portátil de más de 12 años con UEFI; en un equipo más nuevo va más rápido.

## Instalar

1. **Descarga** la ISO desde la web.
2. **Grábala en la USB** con [balenaEtcher](https://etcher.balena.io/) (Windows, Mac, Linux) o [Rufus](https://rufus.ie/) (Windows).
   Se borra lo que haya en la USB.
3. **Arranca desde la USB**: con la USB puesta, enciende el PC y pulsa la tecla del menú de arranque
   (suele ser F12, F11 o Esc). Elige la USB y sigue los pasos en pantalla.

Puedes probarlo desde la USB antes de instalar, e instalarlo junto a Windows.

**Si lo instalas junto a Windows:** antes, en Windows, desactiva «Inicio rápido» y el cifrado del dispositivo (BitLocker). Para arrancar la USB, pulsa Esc al encender y elige la entrada que empieza por «UEFI:».

## El código

| Carpeta | Qué hay |
|---|---|
| [`v3/`](v3) | El agente: motor, brazo (las acciones), barra, dock, voz y oído |
| [`sistema/`](sistema) | Lo que convierte Kubuntu en Markai OS: tema, instalador, ISO y actualizaciones firmadas |
| [`agente/`](agente) | Los frenos y las pruebas de la primera versión del agente |

## Fallos, ideas y contribuir

- ¿Un fallo o una idea? Abre un *issue* aquí o escríbenos a **info@markaistudio.com**.
- Las contribuciones (*pull requests*) son bienvenidas. Es una beta: sin garantía.

## Licencias

- **Código:** GPL-3.0-or-later ([`LICENSE`](LICENSE)).
- **Arte** (fondos, tema, iconos, voz grabada…): CC BY-SA 4.0 ([`LICENSE-ARTE`](LICENSE-ARTE)).
- **Lo de otros** (modelos, letras, programas de terceros): cada uno con su licencia ([`CREDITOS.md`](CREDITOS.md)).
- El nombre «Markai», «Markai OS» y el logo son la marca de Markai Studio ([`MARCA.md`](MARCA.md)).

**Si te gusta, dale una ⭐.** Nos ayuda a que más gente lo encuentre.

---

<p align="center">Markai Studio · <a href="https://markaistudio.com">markaistudio.com</a></p>

---

<p align="center"><b>⭐ Si te gusta, dale una estrella: es lo que hace que otros lo encuentren.</b></p>
