/*
 * Markai OS · la esfera viva (el agente). Sin dependencias.
 *
 *   <script src="markai-esfera.js"></script>
 *   <markai-esfera estado="riposo" style="--d:160px"></markai-esfera>
 *
 * Atributos
 *   estado   riposo | ascolta | pensa | parla | permesso | fatto | errore
 *   fondo    scuro (por defecto, anillos Cielo) | chiaro (anillos Blu)
 *   lite     modo ligero: sin WebGL, 30 fps, menos anillos (equipos básicos)
 *   manual   no corre sola: la mueve quien la usa con el.seek(segundos) (vídeo, capturas)
 *   dettaglio  densidad del líquido (1 por defecto; 2–3 en esferas de fondo de pantalla)
 *   res      multiplica la resolución del lienzo si se va a escalar con transform
 *
 * Propiedades
 *   el.estado = 'pensa'      cambia de estado con transición suave
 *   el.level  = 0..1 | null  nivel de voz real (micro o TTS); null = envolvente simulada
 *   el.agudo  = 0..1         tono de la voz: más agudo = ondas más rápidas y más luz
 *   el.verso  = 1 | -1       -1: el líquido gira hacia atrás (deshacer)
 *   el.seek(t)               solo con «manual»: avanza el reloj hasta t (en orden)
 *
 * MarkaiEsfera.montaLogo(svg, esfera)  pone la esfera EXACTAMENTE en el punto de la i del logo
 *   (el <circle> del SVG): mismo centro y diámetro exterior del anillo. Esconde el anillo.
 *
 * El líquido es el shader de la esfera de la web (Esfera.tsx), con dos usos más: tinte cálido de error y destello.
 */
(() => {
  const VERT = 'attribute vec2 p;varying vec2 v;void main(){v=p;gl_Position=vec4(p,0.,1.);}';
  const FRAG = `precision mediump float;
varying vec2 v;uniform float t;uniform float a;uniform float w;uniform float g;uniform float e;uniform float k;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,m=.55;for(int i=0;i<3;i++){s+=m*n(p);p=mat2(1.6,1.2,-1.2,1.6)*p;m*=.45;}return s;}
void main(){
  float r=length(v);
  if(r>1.)discard;
  float z=sqrt(1.-r*r);
  vec2 s=v/(.6+.4*z);
  float ang=t*.22;mat2 R=mat2(cos(ang),-sin(ang),sin(ang),cos(ang));
  vec2 q=R*s*.85*k;
  vec2 ww=vec2(fbm(q+vec2(0.,t*.25)),fbm(q+vec2(5.2,-t*.21)));
  float f=fbm(q+(1.8+a)*ww+vec2(t*.08,-t*.06));
  float band=sin(f*9.+t*.6+ww.x*4.)*.5+.5;
  vec3 navy=vec3(.03,.08,.24),blu=vec3(.18,.42,.84),cie=vec3(.5,.69,.91),wh=vec3(.93,.96,1.);
  vec3 c=mix(navy,blu,smoothstep(.25,.6,f));
  c=mix(c,cie,smoothstep(.55,.95,band)*smoothstep(.3,.7,f));
  c=mix(c,wh,pow(smoothstep(.7,1.,band*f*1.35),2.)*.9);
  c*=.45+.55*z;
  c+=cie*pow(r,5.)*.7;
  c+=wh*smoothstep(.5,0.,length(v-vec2(-.32,.42)))*.22;
  c+=blu*smoothstep(.9,0.,length(v-vec2(.1,-.55)))*.25*(1.+a);
  float l=dot(c,vec3(.3,.55,.15));
  c=mix(c,l*vec3(1.35,1.12,.86),w*.8);
  c+=wh*g*.45*(1.-r*.6);
  float edge=1.-smoothstep(1.-e,1.,r);
  gl_FragColor=vec4(c*edge,edge);
}`;

  // Cada estado: velocidad del líquido, remolino, escala, respiración, tinte cálido
  const ST = {
    riposo: { sp: 1, st: 0, sc: 1, br: 0.03, wm: 0 },
    ascolta: { sp: 1.5, st: 0.5, sc: 1.1, br: 0.012, wm: 0 },
    pensa: { sp: 3.2, st: 0.7, sc: 0.96, br: 0.01, wm: 0 },
    parla: { sp: 2, st: 1.4, sc: 1.04, br: 0.008, wm: 0 },
    fatto: { sp: 1.4, st: 0.2, sc: 1, br: 0.02, wm: 0 },
    errore: { sp: 0.45, st: 0.1, sc: 0.95, br: 0, wm: 1 },
    permesso: { sp: 0.6, st: 0, sc: 1, br: 0.015, wm: 0 },
  };
  const CIELO = '#7FB0E8', BLU = '#2D6BD6', SABBIA = '#D8C3A0';
  const NS = 'http://www.w3.org/2000/svg';
  const cl = (x) => Math.max(0, Math.min(1, x));
  const settle = (p) => 1 - Math.pow(1 - cl(p), 4); // llega rápido, frena largo
  const mk = (tag, at, par) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); par && par.appendChild(e); return e; };

  const CSS = `:host{display:inline-block;position:relative;width:var(--d,120px);aspect-ratio:1;contain:layout style;}
.k{position:absolute;inset:0;will-change:transform;}
.halo{position:absolute;inset:-45%;border-radius:50%;background:radial-gradient(closest-side,rgba(45,107,214,.42),rgba(45,107,214,.12) 55%,rgba(45,107,214,0));will-change:opacity,transform;}
:host([fondo=chiaro]) .halo{background:radial-gradient(closest-side,rgba(45,107,214,.22),rgba(45,107,214,0));}
svg{position:absolute;left:-80%;top:-80%;width:260%;height:260%;overflow:visible;pointer-events:none;}
.core{position:absolute;inset:0;border-radius:50%;}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block;}
.lite{position:absolute;inset:0;border-radius:50%;overflow:hidden;
 background:radial-gradient(circle at 34% 29%,#EEF4FF 0,#9CC2EE 14%,#2D6BD6 52%,#0B1E4A 92%);
 box-shadow:inset 0 0 0 1px rgba(127,176,232,.55);}
.lite i{position:absolute;inset:-30%;border-radius:50%;
 background:radial-gradient(circle at 70% 70%,rgba(127,176,232,.75),rgba(127,176,232,0) 38%),radial-gradient(circle at 25% 75%,rgba(8,20,60,.55),rgba(8,20,60,0) 40%);will-change:transform;}
.lite b{position:absolute;inset:0;border-radius:50%;background:rgba(216,195,160,0);mix-blend-mode:color;}`;

  class MarkaiEsfera extends HTMLElement {
    static get observedAttributes() { return ['estado', 'lite', 'manual', 'fondo']; }
    constructor() {
      super();
      this.T = 0; this.time = Math.random() * 40; this.t0 = 0; this._st = 'riposo';
      this.v = { ...ST.riposo, oIn: 0, oSat: 0, oOut: 0, oOk: 0, oErr: 0, env: 0 };
      this.level = null; this.agudo = 0; this.verso = 1; this._D = 0; this._raf = 0; this._seen = true;
      const r = this.attachShadow({ mode: 'open' });
      r.innerHTML = `<style>${CSS}</style><div class="k"><div class="halo"></div></div>`;
      this.k = r.querySelector('.k'); this.halo = r.querySelector('.halo');
    }
    get estado() { return this._st; }
    set estado(s) { if (ST[s] && s !== this._st) { this._st = s; this.t0 = this.T; } }
    attributeChangedCallback(n, o, val) {
      if (n === 'estado') this.estado = val;
      else if (this.isConnected && n !== 'fondo') this._build();
      else if (n === 'fondo' && this.isConnected) this._paint();
    }
    connectedCallback() {
      this.estado = this.getAttribute('estado') || 'riposo';
      this._build();
      this._io = new IntersectionObserver(([en]) => (this._seen = en.isIntersecting));
      this._io.observe(this);
    }
    disconnectedCallback() { this._teardown(); this._io && this._io.disconnect(); }

    get lite() { return this.hasAttribute('lite') || matchMedia('(prefers-reduced-motion: reduce)').matches; }

    _build() {
      this._teardown();
      const k = this.k;
      [...k.querySelectorAll('svg,.core')].forEach((e) => e.remove());
      const lite = this.lite;
      // detrás: ondas, ticks de escucha, órbitas, arco de error, satélites del fondo
      const B = (this.svgB = mk('svg', { viewBox: '-130 -130 260 260' }, k));
      this.core = document.createElement('div'); this.core.className = 'core'; k.appendChild(this.core);
      const F = (this.svgF = mk('svg', { viewBox: '-130 -130 260 260' }, k));
      const nT = lite ? 24 : 60;
      this.ticks = mk('g', {}, B);
      this.tk = Array.from({ length: nT }, (_, i) => mk('line', { x1: 0, y1: -58, x2: 0, y2: -64, 'stroke-width': lite ? 2.2 : 1.6, 'stroke-linecap': 'round', transform: `rotate(${(i * 360) / nT})` }, this.ticks));
      this.win = Array.from({ length: lite ? 1 : 3 }, () => mk('circle', { r: 60, fill: 'none', 'stroke-width': 1.4 }, B));
      this.wout = Array.from({ length: lite ? 1 : 3 }, () => mk('circle', { r: 52, fill: 'none', 'stroke-width': 1.8 }, B));
      this.ring = mk('circle', { r: 52, fill: 'none', 'stroke-width': 2.2 }, B);
      this.err = mk('circle', { r: 62, fill: 'none', 'stroke-width': 2.4, 'stroke-dasharray': '120 42 70 34 90 33', stroke: SABBIA }, B);
      // satélites: tres esferas pequeñas en órbitas inclinadas; pasan por detrás y por delante del núcleo
      const defs = mk('defs', {}, B), defsF = mk('defs', {}, F);
      const grad = (d, id) => { const g = mk('radialGradient', { id, cx: '35%', cy: '30%', r: '75%' }, d);
        [[0, '#EEF4FF'], [0.3, CIELO], [0.7, BLU], [1, '#0B1E4A']].forEach(([o, c]) => mk('stop', { offset: o, 'stop-color': c }, g)); };
      const uid = 'm' + Math.random().toString(36).slice(2, 7);
      grad(defs, uid + 'b'); grad(defsF, uid + 'f');
      this.orb = [[0.36, -20, 1], [0.27, 38, 0.72], [0.2, 100, 0.5]].map(([ry, rot, sp], i) => ({
        ry, rot, sp, ph: i * 2.1,
        path: mk('ellipse', { rx: 84 + i * 12, ry: (84 + i * 12) * ry, transform: `rotate(${rot})`, fill: 'none', 'stroke-width': 0.8 }, B),
        b: mk('circle', { r: 6.5 - i, fill: `url(#${uid}b)` }, B),
        f: mk('circle', { r: 6.5 - i, fill: `url(#${uid}f)` }, F),
      }));
      if (lite) this.orb.length = 1;
      this.ok = mk('path', { d: 'M-17 1 L-5 13 L19 -13', fill: 'none', stroke: '#fff', 'stroke-width': 7, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'stroke-dasharray': 60, 'stroke-dashoffset': 60 }, F);
      // núcleo: WebGL o versión ligera
      this.gl = null;
      if (!lite) {
        const c = document.createElement('canvas');
        const gl = c.getContext('webgl', { premultipliedAlpha: true, antialias: true, alpha: true, preserveDrawingBuffer: this.hasAttribute('manual') });
        if (gl) {
          const sh = (ty, src) => { const s = gl.createShader(ty); gl.shaderSource(s, src); gl.compileShader(s); return s; };
          const pr = gl.createProgram();
          gl.attachShader(pr, sh(gl.VERTEX_SHADER, VERT)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(pr);
          if (gl.getProgramParameter(pr, gl.LINK_STATUS)) {
            gl.useProgram(pr);
            gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
            gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
            const loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
            this.u = ['t', 'a', 'w', 'g', 'e', 'k'].reduce((o, n) => ((o[n] = gl.getUniformLocation(pr, n)), o), {});
            this.gl = gl; this.cv = c; this.core.appendChild(c);
          }
        }
      }
      if (!this.gl) { this.core.innerHTML = '<div class="lite"><i></i><b></b></div>'; this.liteI = this.core.querySelector('i'); this.liteB = this.core.querySelector('b'); }
      this._D = 0;
      this._paint();
      if (!this.hasAttribute('manual')) this._loop();
    }
    _teardown() { cancelAnimationFrame(this._raf); this.gl && this.gl.getExtension('WEBGL_lose_context') && this.gl.getExtension('WEBGL_lose_context').loseContext(); this.gl = null; }

    _loop() {
      let last = performance.now(), acc = 0;
      const step = (now) => {
        this._raf = requestAnimationFrame(step);
        const dt = Math.min((now - last) / 1000, 0.05); last = now;
        if (!this._seen || document.hidden) return;
        if (this.lite) { acc += dt; if (acc < 1 / 31) return; this._advance(acc); acc = 0; } // ligero: 30 fps
        else this._advance(dt);
        this._paint();
      };
      this._raf = requestAnimationFrame(step);
    }
    seek(t) { // reloj controlado (vídeo): pasos de 1/60 s para que el resultado sea idéntico en cada render
      while (this.T < t - 1e-6) this._advance(Math.min(1 / 60, t - this.T));
      this._paint();
    }
    _advance(dt) {
      this.T += dt;
      const s = ST[this._st], v = this.v, k = Math.min(dt * 5, 1), kf = Math.min(dt * 9, 1);
      for (const n of ['sp', 'st', 'sc', 'br', 'wm']) v[n] += (s[n] - v[n]) * k;
      const on = (st) => (this._st === st ? 1 : 0);
      v.oIn += (on('ascolta') - v.oIn) * kf; v.oSat += (on('pensa') - v.oSat) * k;
      v.oOut += (on('parla') - v.oOut) * kf; v.oErr += (on('errore') - v.oErr) * kf; v.oOk += (on('fatto') - v.oOk) * kf;
      // voz: sílabas (~4/s) agrupadas en palabras; o el nivel real si llega
      const T = this.T;
      const syl = Math.pow(Math.abs(Math.sin(T * Math.PI * 4.1)), 1.6), word = cl(Math.sin(T * 2.3) * 0.6 + Math.sin(T * 0.9 + 1) * 0.5 + 0.55);
      const target = this.level == null ? syl * word : cl(this.level);
      v.env += (target - v.env) * Math.min(dt * 18, 1);
      this.time += dt * v.sp * this.verso; // verso = -1: el líquido corre hacia atrás (deshacer)
    }
    _paint() {
      const D = this.clientWidth;
      if (!D) return;
      const v = this.v, T = this.T, u = T - this.t0, lite = this.lite;
      const acc = this.getAttribute('fondo') === 'chiaro' ? BLU : CIELO;
      if (this.gl && D !== this._D) {
        const dpr = Math.min(window.devicePixelRatio || 1, 2) * (+this.getAttribute('res') || 1);
        this.cv.width = this.cv.height = Math.min(4096, Math.round(D * dpr));
        this.gl.viewport(0, 0, this.cv.width, this.cv.height);
        this.gl.uniform1f(this.u.e, Math.max(0.004, Math.min(0.035, 3 / this.cv.width)));
        this.gl.uniform1f(this.u.k, +this.getAttribute('dettaglio') || 1);
      }
      this._D = D;
      // trazos con tope en píxeles: en una esfera de fondo (horizonte) los anillos no engordan con ella
      const px = D / 100, sw = (u, max) => Math.min(u, max / px).toFixed(3);
      if (this._px !== px) {
        this._px = px;
        this.tk.forEach((l) => l.setAttribute('stroke-width', sw(this.lite ? 2.2 : 1.6, 2.5)));
        this.win.forEach((c) => c.setAttribute('stroke-width', sw(1.4, 2.5)));
        this.wout.forEach((c) => c.setAttribute('stroke-width', sw(1.8, 3)));
        this.ring.setAttribute('stroke-width', sw(2.2, 3.5)); this.err.setAttribute('stroke-width', sw(2.4, 3.5));
        this.orb.forEach((o) => o.path.setAttribute('stroke-width', sw(0.8, 1.5)));
      }
      const tl = Math.min(1, 40 / (18 * px)); // largo de los ticks: como mucho ~40 px
      const rr = (u, max) => 50 + Math.min(u - 50, max / px); // distancia al borde con tope en píxeles
      // escala: respiración + estado + gesto propio de «fatto» (traga y suelta) y «errore» (sacudida)
      let sc = v.sc * (1 + v.br * Math.sin((T * Math.PI * 2) / 3.2));
      if (this._st === 'parla') sc *= 1 + 0.035 * v.env;
      if (this._st === 'fatto') sc *= u < 0.18 ? 1 - 0.12 * settle(u / 0.18) : 0.88 + 0.12 * settle((u - 0.18) / 0.7) + 0.1 * Math.sin(cl((u - 0.18) / 0.7) * Math.PI);
      const shake = this._st === 'errore' ? Math.sin(u * 38) * Math.exp(-u * 4.5) * 0.07 * D : 0;
      this.k.style.transform = `translateX(${shake.toFixed(2)}px) scale(${sc.toFixed(4)})`;
      this.halo.style.opacity = (0.55 + 0.25 * Math.sin(T * 2) * v.br * 10 + 0.45 * v.oOut * v.env + 0.3 * v.oIn - 0.3 * v.wm).toFixed(3);
      // escucha: ticks que vibran con la voz que entra + ondas que llegan a la esfera
      this.ticks.style.opacity = v.oIn.toFixed(3);
      if (v.oIn > 0.01) this.tk.forEach((l, i) => { const a = 0.35 + 0.65 * Math.abs(Math.sin(i * 1.7 + T * 7) * Math.sin(i * 0.31 + T * 3.1)); const r0 = rr(58, 22); l.setAttribute('y1', (-r0).toFixed(2)); l.setAttribute('y2', (-r0 - (6 + 12 * a * (0.4 + v.env)) * tl).toFixed(2)); l.setAttribute('stroke', acc); });
      this.win.forEach((c, i) => { const p = (T * 0.8 + i / this.win.length) % 1; c.setAttribute('r', (rr(112, 260) - (rr(112, 260) - 54) * settle(p)).toFixed(2)); c.setAttribute('stroke', acc); c.style.opacity = (v.oIn * Math.sin(p * Math.PI) * 0.7).toFixed(3); });
      // habla: ondas que salen al ritmo de la voz
      this.wout.forEach((c, i) => { const p = (T * (1.1 + 0.9 * this.agudo) + i / this.wout.length) % 1; c.setAttribute('r', (52 + (rr(122, 300) - 52) * settle(p)).toFixed(2)); c.setAttribute('stroke', acc); c.style.opacity = (v.oOut * (1 - p) * (0.35 + 0.65 * v.env)).toFixed(3); });
      // hecho: un anillo que se abre una vez y el ✓ se dibuja
      const rp = cl((u - 0.2) / 1.1);
      this.ring.setAttribute('r', (52 + (rr(112, 260) - 52) * settle(rp)).toFixed(2)); this.ring.setAttribute('stroke', acc);
      this.ring.style.opacity = (this._st === 'fatto' ? (1 - rp) * 0.9 : 0).toFixed(3);
      if (this._st === 'permesso') { this.ring.setAttribute('r', rr(60, 16).toFixed(2)); this.ring.style.opacity = (0.45 + 0.35 * Math.sin(T * 2.4)).toFixed(3); } // pregunta: anillo quieto que late
      this.ok.setAttribute('stroke-dashoffset', (60 * (1 - settle((u - 0.28) / 0.45))).toFixed(1));
      this.ok.style.opacity = v.oOk.toFixed(3);
      // error: anillo cálido roto que gira despacio
      this.err.style.opacity = (v.oErr * 0.9).toFixed(3);
      this.err.setAttribute('transform', `rotate(${(T * 25) % 360})`);
      // piensa: satélites en órbita, con profundidad (detrás pequeños y tenues, delante nítidos)
      this.orb.forEach((o, i) => {
        o.path.setAttribute('stroke', acc); o.path.style.opacity = (v.oSat * 0.28).toFixed(3);
        const a = T * (2.2 * o.sp) + o.ph, rx = 84 + i * 12, ry = rx * o.ry, rr = (o.rot * Math.PI) / 180;
        const x0 = Math.cos(a) * rx * (0.7 + 0.3 * v.oSat), y0 = Math.sin(a) * ry * (0.7 + 0.3 * v.oSat);
        const x = x0 * Math.cos(rr) - y0 * Math.sin(rr), y = x0 * Math.sin(rr) + y0 * Math.cos(rr), z = Math.sin(a);
        const s = (0.75 + 0.35 * z) * v.oSat;
        for (const [c, vis] of [[o.b, z < 0], [o.f, z >= 0]]) {
          c.setAttribute('transform', `translate(${x.toFixed(2)} ${y.toFixed(2)}) scale(${s.toFixed(3)})`);
          c.style.opacity = vis ? (v.oSat * (z < 0 ? 0.55 : 1)).toFixed(3) : '0';
        }
      });
      // líquido
      const flash = (this._st === 'fatto' ? Math.exp(-u * 3) * cl(u * 6) : 0) + (this._st === 'parla' ? 0.3 * this.agudo * v.env : 0);
      if (this.gl) {
        const gl = this.gl;
        gl.uniform1f(this.u.t, this.time); gl.uniform1f(this.u.a, v.st + (this._st === 'parla' ? 0.6 * v.env : 0));
        gl.uniform1f(this.u.w, v.wm); gl.uniform1f(this.u.g, flash);
        gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      } else if (this.liteI) {
        this.liteI.style.transform = `rotate(${((this.time * 40) % 360).toFixed(1)}deg)`;
        this.liteB.style.background = `rgba(216,195,160,${(v.wm * 0.7).toFixed(2)})`;
      }
    }

    // Esfera en el punto de la i: centro = centro del anillo; diámetro = diámetro exterior del anillo (r + trazo/2)
    static montaLogo(svg, esfera) {
      const c = svg.querySelector('circle[data-esfera]') || svg.querySelector('circle');
      const par = esfera.parentElement;
      if (getComputedStyle(par).position === 'static') par.style.position = 'relative';
      esfera.style.position = 'absolute';
      const fit = () => {
        const m = svg.getScreenCTM(); if (!m) return;
        const cx = +c.getAttribute('cx'), cy = +c.getAttribute('cy');
        const ro = +c.getAttribute('r') + (+c.getAttribute('stroke-width') || 0) / 2;
        const pr = par.getBoundingClientRect();
        const x = m.a * cx + m.c * cy + m.e - pr.left, y = m.b * cx + m.d * cy + m.f - pr.top, d = 2 * ro * m.a;
        Object.assign(esfera.style, { left: `${x - d / 2}px`, top: `${y - d / 2}px`, width: `${d}px` });
        esfera.style.setProperty('--d', `${d}px`);
      };
      c.style.visibility = 'hidden';
      fit();
      const ro = new ResizeObserver(fit); ro.observe(svg); addEventListener('resize', fit);
      return fit;
    }
  }
  customElements.define('markai-esfera', MarkaiEsfera);
  window.MarkaiEsfera = MarkaiEsfera;
})();
