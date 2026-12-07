// Markai OS · genera las imágenes del arranque (Plymouth) a partir del MISMO shader de la esfera
// (v3/cara/qml/esfera.frag, copiado aquí a mano en JavaScript: Plymouth no tiene gráfica, dibuja con el procesador).
//
//   node sistema/debian/tema/plymouth/hacer-cuadros.mjs        (desde la raíz del repo; solo Node, nada que instalar)
//
// Qué sale (y lo que lee markai.script, que tiene las mismas cuentas arriba):
//   kit/so/plymouth/esfera-256/esfera-000…091.png      esfera de 256 px (pantallas de 1000 px de alto o más)
//   kit/so/plymouth/esfera-192/esfera192-000…091.png   esfera de 192 px (pantallas más bajas)
//     · 000–031: el «amanecer» (1,6 s a 20 por segundo, una sola vez): un punto de luz que se abre en la esfera.
//     · 032–091: el reposo vivo (3 s a 20 por segundo, en bucle sin costura): el líquido fluye muy lento.
//   kit/so/plymouth/esfera-256/resplandor-256.png, esfera-192/resplandor192.png
//     · el resplandor amplio de detrás (2,8 veces la esfera), UNA imagen quieta: es lo que da presencia sin
//       ocupar la pantalla. Opaca sobre negro (el fondo del arranque), con un poco de grano para que no haga bandas.
//   sddm/markai/resplandor.png: el mismo resplandor (256) para que la entrada lo recoja sin corte.
//
// Cada cuadro de la esfera es 1,19 veces la esfera (lleva el resplandor cercano, que se funde con el amplio).
// Memoria en el arranque: 92 × 304² × 4 B ≈ 34 MB (256) o 92 × 228² × 4 B ≈ 19 MB (192); antes, 25 MB.
import { writeFileSync, mkdirSync, readdirSync, unlinkSync } from "node:fs";
import { deflateSync } from "node:zlib";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = dirname(fileURLToPath(import.meta.url));
const TEMA = join(AQUI, "..");
const FPS = 20, INTRO = 32, BUCLE = 60, MEZCLA = 20;  // MEZCLA: cuadros del bucle que funden el final con el principio
const RITMO = 1.5, VEL = 0.15 * RITMO;                // velocidad del líquido en reposo (la de MarkaiEsfera.qml)

// ── el shader, en JS (mismas cuentas que esfera.frag) ──
const fract = x => x - Math.floor(x);
const mix = (a, b, t) => a + (b - a) * t;
const sst = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const hs = (x, y) => fract(Math.sin(x * 127.1 + y * 311.7) * 43758.5453);
function n(x, y) {
  const ix = Math.floor(x), iy = Math.floor(y);
  let fx = x - ix, fy = y - iy;
  fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
  return mix(mix(hs(ix, iy), hs(ix + 1, iy), fx), mix(hs(ix, iy + 1), hs(ix + 1, iy + 1), fx), fy);
}
function fbm(x, y) {
  let s = 0, m = 0.55;
  for (let i = 0; i < 3; i++) { s += m * n(x, y); const nx = 1.6 * x - 1.2 * y, ny = 1.2 * x + 1.6 * y; x = nx; y = ny; m *= 0.45; }
  return s;
}
const NAVY = [0.03, 0.08, 0.24], BLU = [0.18, 0.42, 0.84], CIE = [0.5, 0.69, 0.91], WH = [0.93, 0.96, 1];
const mix3 = (a, b, t) => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];

// color premultiplicado [r,g,b,a] de un punto p (en radios de la esfera) con los uniformes u
function esfera(px, py, u) {
  const r = Math.hypot(px, py);
  const fuera = sst(1 - 2 * u.e, 1, r), caida = 1 - sst(1, u.fz, r);
  const ha = u.h * 0.16 * fuera * caida * caida;
  const tono = mix3(BLU, CIE, 0.35);
  let luz = [tono[0] * ha, tono[1] * ha, tono[2] * ha], al = Math.min(1, ha);
  let c = [0, 0, 0], edge = 0;
  if (r < 1) {
    const z = Math.sqrt(1 - r * r), sd = 0.6 + 0.4 * z, sx = px / sd, sy = py / sd;
    const t = u.t, ang = t * 0.22, ca = Math.cos(ang), sa = Math.sin(ang);
    const qx = (ca * sx + sa * sy) * 0.85, qy = (-sa * sx + ca * sy) * 0.85;
    const wx = fbm(qx, qy + t * 0.25), wy = fbm(qx + 5.2, qy - t * 0.21);
    const f = fbm(qx + (1.8 + u.a) * wx + t * 0.08, qy + (1.8 + u.a) * wy - t * 0.06);
    const band = Math.sin(f * 9 + t * 0.6 + wx * 4) * 0.5 + 0.5;
    c = mix3(NAVY, BLU, sst(0.25, 0.6, f));
    c = mix3(c, CIE, sst(0.55, 0.95, band) * sst(0.3, 0.7, f));
    c = mix3(c, WH, Math.pow(sst(0.7, 1, band * f * 1.35), 2) * 0.9);
    const sh = 0.45 + 0.55 * z, r5 = Math.pow(r, 5) * 0.7;
    const l1 = sst(0.5, 0, Math.hypot(px + 0.32, py - 0.42)) * 0.22;
    const l2 = sst(0.9, 0, Math.hypot(px - 0.1, py + 0.55)) * 0.25 * (1 + Math.min(u.a, 1.5));
    for (let i = 0; i < 3; i++) {
      c[i] = (c[i] * sh + CIE[i] * r5 + WH[i] * l1 + BLU[i] * l2) * u.b;
      c[i] += WH[i] * u.g * 0.45 * (1 - r * 0.6);
    }
    edge = 1 - sst(1 - u.e, 1, r);
  }
  return [c[0] * edge + luz[0], c[1] * edge + luz[1], c[2] * edge + luz[2], edge + al * (1 - edge)];
}

// ── PNG mínimo (RGBA de 8 bits, filtro por fila elegido entre ninguno/izquierda/arriba) ──
const CRC = new Uint32Array(256).map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
function crc32(buf) { let c = 0xffffffff; for (const b of buf) c = CRC[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }
function trozo(tipo, datos) {
  const t = Buffer.from(tipo, "ascii"), l = Buffer.alloc(4), cr = Buffer.alloc(4);
  l.writeUInt32BE(datos.length); cr.writeUInt32BE(crc32(Buffer.concat([t, datos])));
  return Buffer.concat([l, t, datos, cr]);
}
function png(ruta, w, h, rgba) {
  const fila = w * 4, crudo = Buffer.alloc((fila + 1) * h);
  for (let y = 0; y < h; y++) {
    let mejor = null, suma = Infinity;
    for (const fil of [0, 1, 2]) {
      const f = Buffer.alloc(fila + 1); f[0] = fil; let s = 0;
      for (let i = 0; i < fila; i++) {
        const x = rgba[y * fila + i], izq = i >= 4 ? rgba[y * fila + i - 4] : 0, arr = y > 0 ? rgba[(y - 1) * fila + i] : 0;
        const v = (x - (fil === 1 ? izq : fil === 2 ? arr : 0)) & 255;
        f[i + 1] = v; s += v < 128 ? v : 256 - v;
      }
      if (s < suma) { suma = s; mejor = f; }
    }
    mejor.copy(crudo, y * (fila + 1));
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 6;
  writeFileSync(ruta, Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), trozo("IHDR", ihdr),
    trozo("IDAT", deflateSync(crudo, { level: 9 })), trozo("IEND", Buffer.alloc(0))]));
}
// premultiplicado (0–1) → RGBA de 8 bits sin premultiplicar (lo que espera un PNG)
function aBytes(img, S) {
  const out = new Uint8Array(S * S * 4);
  for (let i = 0; i < S * S; i++) {
    const a = Math.min(1, img[i * 4 + 3]);
    for (let c = 0; c < 3; c++) out[i * 4 + c] = a > 0.0005 ? Math.round(Math.min(1, img[i * 4 + c] / a) * 255) : 0;
    out[i * 4 + 3] = Math.round(a * 255);
  }
  return out;
}

const salida = (s, o) => 1 - Math.pow(1 - Math.min(1, Math.max(0, s)), o);

// un cuadro: la esfera de radio «escala» (1 = completa) en un lienzo de S px donde la esfera completa mide D px
function cuadro(S, D, t, escala, extra) {
  const img = new Float32Array(S * S * 4), R = D / 2, fz = S / D;
  const sc = Math.max(1e-3, escala);
  const u = { t, a: 0.2, b: 0.97, h: 0.9 * sc, g: extra.g || 0, e: Math.max(0.004, 2.4 / (D * sc)), fz: fz / sc };
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const px = (x + 0.5 - S / 2) / R, py = (S / 2 - y - 0.5) / R;
    let c = sc > 0.002 ? esfera(px / sc, py / sc, u) : [0, 0, 0, 0];
    const op = extra.opacidad ?? 1;
    c = c.map(v => v * op);
    if (extra.punto > 0) {   // el punto de luz del amanecer (blanco azulado, con su brillo alrededor)
      const d = Math.hypot(px, py), sig = extra.sigma;
      const k = extra.punto * (Math.exp(-(d * d) / (sig * sig)) + 0.25 * Math.exp(-(d * d) / (9 * sig * sig)));
      const pc = mix3(CIE, WH, 0.6);
      for (let i = 0; i < 3; i++) c[i] += pc[i] * k;
      c[3] = c[3] + Math.min(1, k) * (1 - c[3]);
    }
    img.set(c, (y * S + x) * 4);
  }
  return img;
}

function juego(D, S, G, carpeta, prefijo, nombreLuz) {
  const dir = join(TEMA, "kit/so/plymouth", carpeta);
  mkdirSync(dir, { recursive: true });
  for (const f of readdirSync(dir)) if (f.endsWith(".png")) unlinkSync(join(dir, f));   // fuera los de antes
  const T0 = 7, TT = (BUCLE / FPS) * VEL;   // el bucle recorre TT de tiempo del líquido
  const nombre = i => join(dir, `${prefijo}${String(i).padStart(3, "0")}.png`);
  // amanecer: 0–0,6 s el punto se enciende; 0,6–1,6 s se abre en la esfera (curva OutQuart) y el destello se apaga.
  // Acaba en el mismo instante del líquido con que empieza el bucle (T0 + TT): sin salto.
  for (let j = 0; j < INTRO; j++) {
    const s = j / FPS, abre = salida((s - 0.6) / 1.0, 4);
    const t = T0 + TT - (INTRO - 1 - j) / FPS * VEL;
    const punto = sst(0, 0.6, s) * (1 - sst(0.75, 1.45, s)) * 0.9;
    const img = cuadro(S, D, t, s < 0.6 ? 0 : 0.06 + 0.94 * abre,
      { g: 0.6 * Math.pow(1 - abre, 2), opacidad: sst(0, 0.35, abre), punto, sigma: 0.05 + 0.08 * sst(0, 0.9, s) });
    png(nombre(j), S, S, aBytes(img, S));
  }
  // reposo en bucle: el cuadro i fluye con normalidad; los primeros MEZCLA se funden con «un bucle más allá», así el
  // último enlaza con el primero sin costura (out(0) = A(T0+TT), out(último→) = A(T0+TT))
  for (let i = 0; i < BUCLE; i++) {
    const t = T0 + (i / FPS) * VEL;
    let img = cuadro(S, D, t, 1, {});
    if (i < MEZCLA) {
      const otro = cuadro(S, D, t + TT, 1, {}), w = sst(0, 1, i / MEZCLA);
      for (let k = 0; k < img.length; k++) img[k] = mix(otro[k], img[k], w);
    }
    png(nombre(INTRO + i), S, S, aBytes(img, S));
  }
  // resplandor amplio: opaco sobre negro; cae a negro exacto en el borde (no se ve el cuadrado)
  const luz = new Uint8Array(G * G * 4);
  for (let y = 0; y < G; y++) for (let x = 0; x < G; x++) {
    const rr = Math.hypot(x + 0.5 - G / 2, y + 0.5 - G / 2) / (G / 2);
    const k = 0.36 * Math.pow(1 - sst(0, 1, rr), 1.8);   // máx. ≈ 0,3 de brillo junto a la esfera
    const tono = mix3([0.10, 0.22, 0.55], BLU, Math.exp(-rr * rr * 6));
    const grano = (hs(x * 0.37, y * 0.71) - 0.5) / 255 * 1.5 * (k > 0.002 ? 1 : 0);
    const i = (y * G + x) * 4;
    for (let c = 0; c < 3; c++) luz[i + c] = Math.max(0, Math.min(255, Math.round((tono[c] * k + grano) * 255)));
    luz[i + 3] = 255;
  }
  png(join(dir, nombreLuz), G, G, luz);
  return luz;
}

const t0 = Date.now();
juego(192, 228, 540, "esfera-192", "esfera192-", "resplandor192.png");
juego(256, 304, 720, "esfera-256", "esfera-", "resplandor-256.png");
// la entrada (SDDM) recoge el mismo resplandor
const { copyFileSync } = await import("node:fs");
copyFileSync(join(TEMA, "kit/so/plymouth/esfera-256/resplandor-256.png"), join(TEMA, "sddm/markai/resplandor.png"));
console.log(`listo en ${((Date.now() - t0) / 1000).toFixed(1)} s: ${INTRO} cuadros de amanecer + ${BUCLE} de bucle, a ${FPS}/s`);
