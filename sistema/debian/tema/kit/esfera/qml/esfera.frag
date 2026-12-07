// Markai OS · líquido de la esfera para Qt 6 ShaderEffect (GLSL 440). Mismo shader que markai-esfera.js.
// Compilar: qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o esfera.frag.qsb esfera.frag
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float t; float a; float w; float g; float e; float k; };
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,m=.55;for(int i=0;i<3;i++){s+=m*n(p);p=mat2(1.6,1.2,-1.2,1.6)*p;m*=.45;}return s;}
void main(){
  vec2 v=vec2(qt_TexCoord0.x*2.-1.,1.-qt_TexCoord0.y*2.);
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
  fragColor=vec4(c*edge,edge)*qt_Opacity;
}