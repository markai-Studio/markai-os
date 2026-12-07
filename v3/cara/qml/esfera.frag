// Markai OS · la esfera de Markai para Qt 6 ShaderEffect (GLSL 440). UN solo pase: el líquido, el resplandor de
// alrededor, las ondas y la luz del borde. Sin desenfoques ni texturas.
// Compilar: qsb --glsl "100 es,120,150" -o esfera.frag.qsb esfera.frag   (lo hace v3/cara/construir.sh)
//
// El plano mide 2·fz radios de la esfera: la esfera ocupa el centro (r < 1) y alrededor solo hay luz (r de 1 a fz).
// Fuera de la esfera no se calcula ruido: allí cada píxel cuesta unas pocas exp(), así que agrandar el plano
// para el resplandor sale barato. Dentro, el líquido de siempre (3 fbm de 3 octavas).
//
// Uniformes (todos los mueve MarkaiEsfera.qml con su reloj; ninguno lleva temporizador propio):
//   t   tiempo del líquido (avanza más rápido o más lento según el estado y la voz)
//   a   remolino del líquido (pensar y hablar lo suben)
//   w   tinte cálido de error, 0–1          g   destello del interior (hecho; hablando con voz aguda), 0–1
//   e   suavizado del borde, en radios      k   densidad del detalle según el tamaño
//   fz  alcance del plano, en radios (1,9 = como el halo de antes)
//   b   brillo del líquido (≈ 0,9–1,2)      h   fuerza del resplandor de alrededor (≈ 0,7–1,2)
//   o   nivel del micrófono, 0–1            ow  peso del estado «escuchando», 0–1 (las ondas entran)
//   fo  fase de las ondas de escucha (solo avanza con voz: ∫ oído dt)
//   v   nivel de la voz del agente, 0–1     vw  peso del estado «hablando», 0–1 (ondas de aire que salen)
//   fv  fase de las ondas que salen (∫ voz dt)
//   ar  peso de «trabajando», 0–1           fa  ángulo de la luz que recorre el borde (radianes)
//   pm  peso de «permiso», 0–1 (brillo quieto en el borde)
//   cl  1 sobre fondo claro (resplandor más flojo)
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix; float qt_Opacity;
    float t; float a; float w; float g; float e; float k;
    float fz; float b; float h; float o; float ow; float fo; float v; float vw; float fv; float ar; float fa; float pm; float cl;
};
float hs(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
return mix(mix(hs(i),hs(i+vec2(1,0)),f.x),mix(hs(i+vec2(0,1)),hs(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,m=.55;for(int i=0;i<3;i++){s+=m*n(p);p=mat2(1.6,1.2,-1.2,1.6)*p;m*=.45;}return s;}
// una onda transparente: campana suave (sin borde duro) centrada en el radio c
float banda(float r,float c,float ancho){float x=(r-c)/ancho;return exp(-x*x);}

void main(){
  vec2 p=vec2(qt_TexCoord0.x*2.-1.,1.-qt_TexCoord0.y*2.)*fz;
  float r=length(p);
  vec3 navy=vec3(.03,.08,.24),blu=vec3(.18,.42,.84),cie=vec3(.5,.69,.91),wh=vec3(.93,.96,1.),arena=vec3(.85,.76,.63);

  // ── la luz de alrededor (premultiplicada; se suma encima) ──
  float fuera=smoothstep(1.-2.*e,1.,r);              // 0 dentro de la esfera
  float caida=1.-smoothstep(1.,fz,r);                  // 1 junto al borde, 0 al final del plano
  float ha=h*mix(.16,.09,cl)*fuera*caida*caida;       // resplandor: cae suave, sin anillo
  vec3 luz=mix(mix(blu,cie,.35),arena,w*.7)*ha;
  float al=ha;
  // escuchando: tres ondas de aire que llegan desde fuera; nacen y mueren con opacidad 0 (sin saltos) y su fuerza
  // es la del micrófono. Callado: casi invisibles y quietas.
  if(ow>.001){
    float s=0.;
    for(int i=0;i<3;i++){
      float q=fract(fo+float(i)/3.);
      s+=banda(r,1.5-.47*q,.08+.06*(1.-q))*sin(3.14159*q);
    }
    float x=ow*(.03+.18*o)*s*fuera;
    luz+=mix(cie,wh,.35)*x; al+=x;
  }
  // hablando: dos ondas que salen y se deshacen (más anchas y más tenues al alejarse)
  if(vw>.001){
    float s=0.;
    for(int i=0;i<2;i++){
      float q=fract(fv+float(i)*.5);
      s+=banda(r,1.02+.6*q,.05+.12*q)*(1.-q)*(1.-q)*smoothstep(0.,.15,q);
    }
    float x=vw*(.015+.14*v)*s*fuera;
    luz+=cie*x; al+=x;
  }
  // trabajando: una luz tenue que recorre el borde (cabeza nítida, cola larga que se apaga)
  if(ar>.001 && r>.8){
    float d=mod(atan(p.y,p.x)-fa+3.14159,6.28318)-3.14159;
    float cola=smoothstep(-1.4,0.,d)*(1.-smoothstep(0.,.12,d));
    float x=ar*.22*cola*banda(r,1.01,.05);
    luz+=mix(cie,wh,.5)*x; al+=x;
  }
  // permiso: un brillo quieto y suave en el borde (la pregunta espera)
  if(pm>.001){
    float x=pm*.2*banda(r,1.05,.09)*fuera;
    luz+=cie*x; al+=x;
  }
  al=min(al,1.);

  // ── la esfera (solo aquí se paga el ruido) ──
  vec3 c=vec3(0.);float edge=0.;
  if(r<1.){
    float z=sqrt(1.-r*r);
    vec2 s=p/(.6+.4*z);
    float ang=t*.22;mat2 R=mat2(cos(ang),-sin(ang),sin(ang),cos(ang));
    vec2 q=R*s*.85*k;
    vec2 ww=vec2(fbm(q+vec2(0.,t*.25)),fbm(q+vec2(5.2,-t*.21)));
    float f=fbm(q+(1.8+a)*ww+vec2(t*.08,-t*.06));
    float band=sin(f*9.+t*.6+ww.x*4.)*.5+.5;
    c=mix(navy,blu,smoothstep(.25,.6,f));
    c=mix(c,cie,smoothstep(.55,.95,band)*smoothstep(.3,.7,f));
    c=mix(c,wh,pow(smoothstep(.7,1.,band*f*1.35),2.)*.9);
    c*=.45+.55*z;
    c+=cie*pow(r,5.)*.7;
    c+=wh*(1.-smoothstep(0.,.5,length(p-vec2(-.32,.42))))*.22;
    c+=blu*(1.-smoothstep(0.,.9,length(p-vec2(.1,-.55))))*.25*(1.+min(a,1.5));
    c*=b;
    c+=cie*v*vw*.10*(1.-r*r);                          // la voz enciende el centro
    float l=dot(c,vec3(.3,.55,.15));
    c=mix(c,l*vec3(1.35,1.12,.86),w*.8);
    c+=wh*g*.45*(1.-r*.6);
    edge=1.-smoothstep(1.-e,1.,r);
  }
  fragColor=vec4(c*edge+luz,edge+al*(1.-edge))*qt_Opacity;
}
