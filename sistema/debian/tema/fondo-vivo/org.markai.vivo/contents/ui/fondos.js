// Los nueve fondos de Markai OS: nombre del archivo → nombre que se ve y carpeta de su imagen fija.
.pragma library
var LISTA = [
    ["contraluz", "Contraluz", "Markai"], ["obsidiana", "Obsidiana", "Markai-Obsidiana"],
    ["trazo", "Trazo", "Markai-Trazo"], ["alba", "Alba", "Markai-Alba"], ["campo", "Campo", "Markai-Campo"],
    ["duna", "Duna", "Markai-Duna"], ["eclipse", "Eclipse", "Markai-Eclipse"],
    ["monolito", "Monolito", "Markai-Monolito"], ["pulso", "Pulso", "Markai-Pulso"]
]

function video(id) { return "file:///usr/share/markai/fondos-vivos/markai-os_" + id + "_vivo_1920x1080.mp4" }

function fija(id) {
    for (var i = 0; i < LISTA.length; i++)
        if (LISTA[i][0] === id) return "file:///usr/share/wallpapers/" + LISTA[i][2] + "/contents/images/1920x1080.jpg"
    return "file:///usr/share/wallpapers/Markai/contents/images/1920x1080.jpg"
}
