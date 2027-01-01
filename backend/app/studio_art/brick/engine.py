"""Renderizador do estilo boneco 3D: cada quadro é a média de várias samples (sol, céu, lente, tempo e pixel variam),
o que dá sombra suave, luz de céu, desfoque de lente, desfoque de movimento e bordas lisas de uma vez."""

import math
import os

import moderngl
import numpy as np
from PIL import Image

RUIDO = """
float h1(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float ns(vec3 x){ vec3 i=floor(x), f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h1(i),h1(i+vec3(1,0,0)),f.x),mix(h1(i+vec3(0,1,0)),h1(i+vec3(1,1,0)),f.x),f.y),
            mix(mix(h1(i+vec3(0,0,1)),h1(i+vec3(1,0,1)),f.x),mix(h1(i+vec3(0,1,1)),h1(i+vec3(1,1,1)),f.x),f.y),f.z); }
float fbm(vec3 p){ float a=.5,s=0.; for(int i=0;i<4;i++){ s+=a*ns(p); p=p*2.03+7.1; a*=.5; } return s; }
uniform vec3 u_sun_dir, u_sun_col, u_zen, u_hor; uniform float u_night, u_time, u_cloud, u_star;
vec3 ceu(vec3 d, bool nuvem){
  float y=max(d.y,0.); vec3 c=mix(u_hor,u_zen,pow(y,.55));
  float s=max(dot(d,u_sun_dir),0.); c+=u_sun_col*(.10*pow(s,8.)+.25*pow(s,64.));
  if(nuvem && d.y>.01){ vec3 q=vec3(d.xz/(d.y+.22)*1.5,u_time*.02); float f=smoothstep(.80-.5*u_cloud,1.08-.5*u_cloud,fbm(q+vec3(3.,1.,0.)))*step(.01,u_cloud);
    vec3 cl=mix(mix(vec3(1.,.95,.92),u_hor*1.25,.35),u_hor*.9,u_night); c=mix(c,cl,f*.8*smoothstep(.01,.2,d.y));
    if(u_star>.5){ vec3 g=floor(d*170.); float e=h1(g); vec3 o=fract(d*170.)-.5; c+=step(.9965,e)*smoothstep(.45,.1,length(o))*(1.-f)*1.6;
      float m=dot(d,u_sun_dir); c+=smoothstep(.9988,.9991,m)*vec3(2.4,2.3,2.); } }
  return d.y<0. ? mix(u_hor*.8,u_hor*.45,min(1.,-d.y*3.)) : c; }
"""
VS = """
#version 330
uniform mat4 u_vp,u_sun_m,u_sky_m; uniform float u_mix,u_t; uniform vec3 u_bias;
in vec3 in_pos,in_nrm,in_col; in vec4 a0,a1,a2,b0,b1,b2,i_col;
out vec3 v_w,v_n,v_c,v_l,v_m; out vec4 v_s,v_k; flat out int v_mat; flat out float v_id;
void main(){
  vec4 r0=mix(a0,b0,u_mix), r1=mix(a1,b1,u_mix), r2=mix(a2,b2,u_mix);
  vec3 c0=vec3(r0.x,r1.x,r2.x), c1=vec3(r0.y,r1.y,r2.y), c2=vec3(r0.z,r1.z,r2.z);
  vec4 p=vec4(in_pos,1.); vec3 w=vec3(dot(r0,p),dot(r1,p),dot(r2,p));
  int m=int(i_col.w+.5);
  if(m==8||m==21){ float k=(m==21)?.10*(.5-in_pos.y):.05; w+=k*vec3(sin(u_t*2.3+w.x*1.7+w.y),0.,cos(u_t*1.9+w.z*1.3)); }
  v_w=w; v_n=normalize(mat3(cross(c1,c2),cross(c2,c0),cross(c0,c1))*in_nrm*(dot(c0,cross(c1,c2))<0.?-1.:1.));
  v_c=(m==18)?in_col:i_col.rgb*in_col; v_m=in_pos; v_l=in_pos*vec3(length(c0),length(c1),length(c2)); v_mat=m;
  v_id=fract(sin(dot(vec3(r0.w,r1.w,r2.w),vec3(12.98,78.23,37.7)))*4375.5);
  vec4 q=vec4(w+v_n*u_bias.x,1.); v_s=u_sun_m*q; v_k=u_sky_m*vec4(w+v_n*u_bias.y,1.);
  gl_Position=u_vp*vec4(w,1.);
}"""
FS = (
    """
#version 330
"""
    + RUIDO
    + """
uniform vec3 u_eye,u_sky_dir; uniform sampler2DShadow u_sh,u_skm; uniform sampler2D u_tex; uniform vec4 u_lp[14]; uniform vec3 u_lc[14]; uniform int u_nl; uniform float u_fog;
in vec3 v_w,v_n,v_c,v_l,v_m; in vec4 v_s,v_k; flat in int v_mat; flat in float v_id; out vec4 o;
vec3 topo(vec3 N,float h,float k){ vec3 px=dFdx(v_w),py=dFdy(v_w); vec3 a=cross(py,N),b=cross(N,px); float d=dot(px,a);
  float hx=clamp(dFdx(h),-.3,.3),hy=clamp(dFdy(h),-.3,.3); vec3 g=sign(d)*(hx*a+hy*b); return normalize(max(abs(d),1e-9)*N-k*g); }
float sombra(sampler2DShadow s, vec4 p){ vec3 q=p.xyz/p.w*.5+.5; if(any(lessThan(q,vec3(0.)))||any(greaterThan(q,vec3(1.)))) return 1.;
  vec2 e=.8/vec2(textureSize(s,0)); return .25*(texture(s,q+vec3(e.x,e.y,0))+texture(s,q+vec3(-e.x,e.y,0))+texture(s,q+vec3(e.x,-e.y,0))+texture(s,q+vec3(-e,0))); }
void main(){
  vec3 V=normalize(u_eye-v_w), N=normalize(v_n); if(dot(N,V)<0.) N=-N;
  float dist=length(u_eye-v_w), lod=clamp(14./dist,0.,1.); vec3 A=v_c, E=vec3(0.); float R=.55, metal=0., sss=0., ao=1.; int m=v_mat;
  if(m==0){ R=.42; }
  else if(m==1||m==14||m==15||m==16){
    if(m==14){ vec2 g=step(.5,fract(v_l.xy*7.)); A=mix(A,A*.12,.5*g.x+.4*g.y); }
    if(m==15) A=mix(A,vec3(.86,.82,.74),step(.5,fract(v_l.y*7.)));
    if(m==16){ vec2 g=v_l.xy*8.; g.x+=.5*mod(floor(g.y),2.); A=mix(A,vec3(.9,.86,.75),smoothstep(.30,.26,length(fract(g)-.5))); }
    float f=fbm(v_l*5.+v_id*9.); float t=sin(v_l.x*420.)*sin(v_l.y*420.)+.6*sin(v_l.z*420.);
    N=topo(N,f*.045,1.); N=topo(N,t*.00022*lod*lod,1.); A*=.80+.4*f; A*=1.+.09*t*lod*lod; R=.88; E+=A*.10*pow(1.-max(dot(N,V),0.),3.); }
  else if(m==2){ float f=fbm(v_l*9.+v_id*5.); A*=.92+.16*f; N=topo(N,f*.006,1.); R=.46; sss=.35; }
  else if(m==3){ vec2 p=(abs(v_n.y)>.5?v_w.xz:vec2(v_w.x+v_w.z,v_w.y))*.95+.22*vec2(ns(v_w*1.6),ns(v_w*1.6+9.)); vec2 i=floor(p),f=fract(p); float d1=9.,d2=9.; vec2 id=vec2(0.);
    for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){ vec2 g=vec2(x,y); vec3 s=vec3(i+g,0.); vec2 q=g+vec2(h1(s+.3),h1(s+7.7))*.82-f; float d=length(q);
      if(d<d1){d2=d1;d1=d;id=i+g;} else if(d<d2) d2=d; }
    float b=smoothstep(.02,.15,d2-d1), v=h1(vec3(id,2.)), f2=fbm(v_w*3.5);
    A*=mix(.34,.72+.45*v,b)*(.78+.45*f2); A=mix(A,A*vec3(1.08,.95,.8),v); N=topo(N,b*.05+f2*.03,1.); R=.78-.22*f2; ao=mix(.55,1.,b); }
  else if(m==4){ float g=fbm(v_l*vec3(14.,1.6,14.)+v_id*20.); A*=.55+.85*g; N=topo(N,g*.025,1.); R=.7; }
  else if(m==5){ float f=fbm(v_w*2.3); A*=(.62+.75*f); N=topo(N,fbm(v_w*7.)*.03,1.); R=.8; }
  else if(m==6){ float f=fbm(v_w*.9), g=fbm(v_w*8.); A*=.74+.42*f+.12*g; N=topo(N,g*.018,1.); R=.86; }
  else if(m==7){ float f=fbm(v_w*vec3(.16,.035,.16)), g=fbm(v_w*vec3(.8,.25,.8)); A*=.35+.8*f+.45*g; N=topo(N,f*2.2+g*.5,1.); R=.9;
    float verde=smoothstep(.62,.85,v_n.y+.25*g); A=mix(A,vec3(.055,.13,.03)*(.6+g),verde); }
  else if(m==8){ A*=.6+.8*v_id; float f=ns(v_l*22.); A*=.85+.3*f; R=.6; sss=.7; }
  else if(m==9){ E=A*7.; A*=.2; }
  else if(m==10){ float eixo=smoothstep(.035,.0,abs(v_m.x)); float barba=sin((v_m.y*1.0-abs(v_m.x)*1.5)*95.); float f=fbm(v_m*vec3(9.,4.,9.)+v_id*30.);
    A*=(.66+.62*f)*(.80+.45*v_id); A*=1.+.12*barba*min(1.,30./dist); A=mix(A,A*1.7+.02,eixo*.6); R=.5; sss=.25;
    E+=A*vec3(.7,.55,.4)*.35*pow(1.-max(dot(N,V),0.),2.5); }
  else if(m==11){ float f=ns(vec3(v_l.x*85.,v_l.y*5.,v_l.z*85.)+v_id*9.); A*=.55+.95*f; N=topo(N,f*.008,1.); R=.52; }
  else if(m==12){ R=.24+.12*ns(v_l*30.); metal=1.; }
  else if(m==13){ R=.10; }
  else if(m==17){ if(u_night>.35&&v_id>.28){ E=vec3(1.9,.95,.28)*(.55+.9*v_id); A*=.1; } else { A=vec3(.03,.045,.06); R=.12; } }
  else if(m==18){ A=pow(texture(u_tex,v_c.rg).rgb,vec3(2.2)); float g=fbm(v_l*vec3(3.,26.,3.)); A*=.75+.45*g; N=topo(N,g*.01,1.); R=.7; }
  else if(m==19){ float f=fbm(v_w*.55), g=fbm(v_w*4.); A=mix(A,A*vec3(1.9,1.25,1.5)+vec3(.04,.02,0.),smoothstep(.35,.7,f))*(.55+.9*g); N=topo(N,g*.12,1.); R=.95; }
  else if(m==20){ if(u_night>.5){ E=vec3(5.5,3.,1.05); A*=.1; } else { A=vec3(.85,.78,.6); R=.2; } }
  else if(m==21){ R=.8; sss=.6; }
  else if(m==22){ // íris do galo: fibras
    float a=atan(v_m.y,v_m.x), r=length(v_m.xy)*2.; float f=ns(vec3(a*13.,r*2.5,1.))*.6+ns(vec3(a*34.,r*4.,4.))*.5; A*=(.35+1.15*f)*mix(1.5,.35,smoothstep(.55,1.,r)); E=A*.25*(1.+2.*u_night); R=.1; }
  else if(m==23){ float f=fbm(v_l*1.7+v_id*9.), g=fbm(v_l*7.); A*=.45+.75*f+.35*g; N=topo(N,f*.12+g*.035,1.); R=.85; }
  else if(m==24){ float f=fbm(v_l*1.3+v_id*7.), g=fbm(v_l*9.); A=mix(A,vec3(.9,.97,1.),.35*f)*(.75+.4*g); N=topo(N,f*.10,1.); R=.14; sss=.8; E+=A*(.10+.35*pow(1.-max(dot(N,V),0.),2.)); }
  else if(m==25||m==26){ vec3 q=v_l*(m==25?vec3(5.5,6.5,5.5):vec3(26.,3.5,26.));
    if(m==25){ vec2 s=vec2(abs(v_n.x)>abs(v_n.z)?q.z:q.x,q.y); s.x+=.5*mod(floor(s.y),2.); vec2 c=fract(s)-vec2(.5,.95); float d=length(c*vec2(1.,.85)); float k=h1(vec3(floor(s),3.)); A*=(.55+.6*smoothstep(.75,.2,d))*(.75+.5*k); N=topo(N,-d*.06,1.); R=.34; }
    else { float f=ns(q+v_id*9.), g=fbm(v_l*3.); A*=.45+.75*f+.35*g; N=topo(N,f*.03+g*.05,1.); R=.85; E+=A*.22*pow(1.-max(dot(N,V),0.),2.5); } }
  else if(m==27){ float f=fbm(v_w*.55+vec3(0.,0.,u_time*.05)), g=fbm(v_w*2.3); float k=smoothstep(.07,.0,abs(f-.46))+.5*smoothstep(.05,.0,abs(g-.5)); E=vec3(5.5,1.35,.12)*k; A=mix(A*.18,A*.4,g); N=topo(N,f*.4+g*.1,1.); R=.8; }
  else if(m==28){ vec2 q=vec2(abs(v_n.x)>abs(v_n.z)?v_w.z:v_w.x,v_w.y)*vec2(1.9,3.9); q.x+=.5*mod(floor(q.y),2.); vec2 f=fract(q); float b=smoothstep(.0,.07,min(f.x,1.-f.x))*smoothstep(.0,.14,min(f.y,1.-f.y)); float k=h1(vec3(floor(q),5.)); A=mix(vec3(.34,.30,.26),A*(.6+.7*k),b)*(.8+.35*fbm(v_w*5.)); N=topo(N,b*.03,1.); R=.85; }
  else if(m==29||m==30||m==34){ float f=fbm(v_w*.5), g=fbm(v_w*vec3(5.,5.,5.)); float o1=m==29?.5+.5*sin((v_w.x*.7+v_w.z*.35+f*5.)*5.):f; A*=(.72+.35*f)*(.86+.28*g); N=topo(N,o1*(m==29?.035:.16)+g*.03,1.); R=m==30?.55:.92; sss=m==30?.6:0.;
    if(m==30){ A=mix(A,vec3(.93,.96,1.),.4); E+=vec3(1.4)*step(.988,h1(floor(v_w*34.)))*lod*step(.6,max(dot(N,u_sun_dir),0.)); }
    if(m==34){ vec2 p=v_w.xz*.42; vec2 i=floor(p),q=fract(p); float h=0.; for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){ vec3 c=vec3(i+vec2(x,y),1.); vec2 o2=vec2(x,y)+vec2(h1(c),h1(c+4.))*.8-q; float r=.12+.34*h1(c+9.), d=length(o2)/r; h+=(smoothstep(1.25,1.,d)-1.4*smoothstep(1.,.55,d))*r; } N=topo(N,h*.45,1.); A*=.85+.35*clamp(h+.5,0.,1.); } }
  else if(m==31){ float f=fbm(v_w*.7), g=fbm(v_w*5.); A*=(.55+.6*f)*(.75+.5*g); N=topo(N,f*.10+g*.07,1.); R=.93-.35*smoothstep(.6,.75,f); }
  else if(m==32){ float f=fbm(vec3(v_w.xz*.7,u_time*.35)), g=fbm(vec3(v_w.xz*2.1+4.,u_time*.6)); N=topo(N,f*.20+g*.07,1.); A*=.45+.5*f; E+=vec3(.9)*smoothstep(.70,.78,g+f*.25)*.35*(1.-.75*u_night); R=.08; }
  else if(m==33){ vec2 q=v_w.xz*.55; vec2 f=fract(q); float b=smoothstep(.0,.025,min(min(f.x,1.-f.x),min(f.y,1.-f.y))); float k=h1(vec3(floor(q),2.)); vec2 r=abs(f-.5)-.42; float pr=smoothstep(.03,.02,length(r)); A*=mix(.25,.75+.35*k,b)*(.85+.3*fbm(v_w*3.)); N=topo(N,b*.03+pr*.02,1.); R=.38+.15*k; metal=.35; }
  else if(m==35){ float t=v_w.x*1.9; float k=h1(vec3(floor(t),1.,2.)); float z=v_w.z*.22+k*7.; float b=smoothstep(.0,.05,min(fract(t),1.-fract(t)))*smoothstep(.0,.008,min(fract(z),1.-fract(z))); float g=fbm(vec3(v_w.x*9.,k*9.,v_w.z*.8)); A*=mix(.25,(.6+.75*g)*(.8+.4*h1(vec3(floor(t),floor(z),3.))),b); N=topo(N,b*.02+g*.015,1.); R=.55; }
  else if(m==36){ float g=fbm(v_w*9.), f=fbm(v_w*.6); A*=(.7+.35*f)*(.7+.6*g); N=topo(N,g*.03,1.); R=.85-.4*smoothstep(.6,.72,f); }
  else if(m==37){ float f=fbm(v_l*6.+v_id*5.), g=ns(v_l*70.); A*=.84+.28*f; N=topo(N,(g*.0016+f*.006)*lod,1.); R=.30+.14*f; sss=.38; }
  else if(m==38){ float f=fbm(v_l*5.+v_id*5.), g=ns(v_l*32.); A*=(.78+.26*f)*(.84+.24*g); N=topo(N,g*.007*lod+f*.006,1.); R=.40+.12*g; sss=.30; }
  float nv=max(dot(N,V),1e-3); vec3 F0=mix(vec3(.04),A,metal);
  // luz do céu: uma direção por amostra, com sombra própria
  float vis=sombra(u_skm,v_k); float cs=max(dot(N,u_sky_dir),0.); vec3 Lk=mix(u_hor,u_zen,.45)*1.15;
  vec3 dif=Lk*(2.*vis*cs); dif+=u_hor*vec3(.95,.8,.62)*(.30*(.6-.4*N.y))*(.35+.65*vis)+Lk*.10; dif*=ao;
  vec3 Lo=dif*A*(1.-metal);
  // sol / lua
  vec3 L=u_sun_dir; float nl=dot(N,L); float sh=sombra(u_sh,v_s); float w=sss*.5; float d=max((nl+w)/(1.+w),0.)*mix(1.,step(-.2,nl),1.-sss);
  vec3 tom=mix(vec3(1.),vec3(1.25,.75,.55),sss*clamp(1.-nl*1.5,0.,1.)*float(m==2));
  Lo+=u_sun_col*d*sh*A*tom*(1.-metal);
  vec3 H=normalize(L+V); float nh=max(dot(N,H),0.),a2=R*R*R*R; float D=a2/(3.1416*pow(nh*nh*(a2-1.)+1.,2.)); float k=(R+1.)*(R+1.)/8.;
  float G=1./((nv*(1.-k)+k)*(max(nl,0.)*(1.-k)+k)); vec3 F=F0+(1.-F0)*pow(1.-max(dot(H,V),0.),5.);
  Lo+=u_sun_col*min(D*G*.25,8.)*F*max(nl,0.)*sh;
  for(int i=0;i<u_nl;i++){ vec3 q=u_lp[i].xyz-v_w; float r2=dot(q,q); vec3 l=q/sqrt(r2); float at=u_lp[i].w/(1.+r2*.35)*smoothstep(u_lp[i].w*80.,u_lp[i].w*10.,r2);
    float n1=max((dot(N,l)+.25)/1.25,0.); vec3 h=normalize(l+V); float s=pow(max(dot(N,h),0.),mix(90.,8.,R))*(1.-R)*.8; Lo+=u_lc[i]*at*(A*n1*(1.-metal)+s*mix(vec3(1.),A,metal)); }
  vec3 rf=reflect(-V,N); vec3 Fr=F0+(max(vec3(1.-R),F0)-F0)*pow(1.-nv,5.); float amb=metal>.5?1.:(1.-R)*(1.-R);
  Lo+=ceu(rf,false)*Fr*amb*(.35+.65*vis)*1.1; if(m==13||m==22) Lo+=vec3(.5)*Fr*step(.5,rf.y);
  Lo+=E; float fg=1.-exp(-max(dist-18.,0.)*u_fog); vec3 cf=ceu(normalize(vec3(-V.x,.06,-V.z)),false); Lo=mix(Lo,cf,fg);
  o=vec4(min(Lo,vec3(14.)),1.);
}"""
)
TELA = "#version 330\nin vec2 p; out vec2 uv; void main(){ uv=p*.5+.5; gl_Position=vec4(p,.99999,1.); }"
CEU = (
    "#version 330\n"
    + RUIDO
    + "uniform mat4 u_inv; in vec2 uv; out vec4 o; void main(){ vec4 a=u_inv*vec4(uv*2.-1.,1.,1.); o=vec4(ceu(normalize(a.xyz),true),1.); }"
)
COPIA = "#version 330\nuniform sampler2D t; uniform float k; in vec2 uv; out vec4 o; void main(){ o=texture(t,uv)*k; }"
BORRA = """#version 330
uniform sampler2D t; uniform vec2 d; uniform float lim; in vec2 uv; out vec4 o;
void main(){ vec3 s=vec3(0.); float w=0.; for(int i=-12;i<=12;i++){ float g=exp(-float(i*i)/50.); vec3 c=texture(t,uv+d*float(i)).rgb; if(lim>0.) c=max(c-lim,0.); s+=c*g; w+=g; } o=vec4(s/w,1.); }"""
FINAL = (
    "#version 330\n"
    + """
uniform sampler2D t,b1,b2; uniform float exposicao,tempo,flash; in vec2 uv; out vec4 o;
vec3 aces(vec3 x){ return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.); }
void main(){ vec3 c=texture(t,uv).rgb+texture(b1,uv).rgb*.20+texture(b2,uv).rgb*.16; vec2 q=uv-.5; c*=exposicao*(1.-.75*dot(q,q));
  c=aces(c*.82); float l=dot(c,vec3(.2126,.7152,.0722)); c=mix(vec3(l),c,.96); c=pow(max(c,0.),vec3(1./2.2)); c=mix(c,smoothstep(0.,1.,c),.22);
  c+=(fract(sin(dot(uv*vec2(913.,1531.)+tempo,vec2(12.98,78.2)))*43758.5)-.5)*.014; o=vec4(mix(c,vec3(1.),flash),1.); }"""
)


def look_at(eye, alvo, up=(0, 1.0, 0)):
    f = np.asarray(alvo, float) - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    M = np.eye(4)
    M[0, :3], M[1, :3], M[2, :3] = r, u, -f
    M[:3, 3] = -M[:3, :3] @ eye
    return M


b = lambda M: np.asarray(M).T.astype("f4").tobytes()


def halton(i, base):
    f, r = 1.0, 0.0
    while i:
        f /= base
        r += f * (i % base)
        i //= base
    return r


# materiais que a descrição pode usar → número no shader
MATERIALS = {
    "plastico": 0,
    "tecido": 1,
    "pele": 2,
    "calcada": 3,
    "madeira": 4,
    "telha": 5,
    "reboco": 6,
    "montanha": 7,
    "folha": 8,
    "luz": 9,
    "pena": 10,
    "cabelo": 11,
    "metal": 12,
    "brilho": 13,
    "xadrez": 14,
    "listras": 15,
    "bolinhas": 16,
    "vidro": 17,
    "placa": 18,
    "grama": 19,
    "lampada": 20,
    "bandeira": 21,
    "iris": 22,
    "pedra": 23,
    "gelo": 24,
    "escama": 25,
    "pelo": 26,
    "lava": 27,
    "tijolo": 28,
    "areia": 29,
    "neve": 30,
    "terra": 31,
    "agua": 32,
    "chapa": 33,
    "lua": 34,
    "tabuas": 35,
    "asfalto": 36,
    "fruta": 37,
    "casca": 38,
}


class GraphicsError(RuntimeError):
    """Sem placa de vídeo com OpenGL 3.3."""


class Engine:
    def __init__(self, w, h, texture=None, samples=16):
        self.w, self.h, self.n = w, h, samples
        os.environ.setdefault("SHIM_MCCOMPAT", "0x800000001")  # notebook com duas placas: usa a NVIDIA
        try:
            c = self.c = moderngl.create_standalone_context(require=330)
        except Exception as exc:
            raise GraphicsError(str(exc)) from exc
        self.prog = c.program(vertex_shader=VS, fragment_shader=FS)
        self.dep = c.program(vertex_shader=VS, fragment_shader="#version 330\nvoid main(){}")
        self.pceu, self.pcopia, self.pborra, self.pfinal = (
            c.program(vertex_shader=TELA, fragment_shader=f) for f in (CEU, COPIA, BORRA, FINAL)
        )
        q = c.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
        self.q = {
            p: c.vertex_array(p, [(q, "2f", "p")]) for p in (self.pceu, self.pcopia, self.pborra, self.pfinal)
        }

        def alvo(w, h, d=False):
            t = c.texture((w, h), 4, dtype="f4" if d else "f2")
            t.filter = moderngl.LINEAR, moderngl.LINEAR
            t.repeat_x = t.repeat_y = False
            return t

        self.hdr = alvo(w, h)
        self.fh = c.framebuffer([self.hdr], c.depth_renderbuffer((w, h)))
        self.acc = alvo(w, h, True)
        self.fa = c.framebuffer([self.acc])
        self.bl = []
        for k in (4, 16):
            a, d = alvo(w // k, h // k), alvo(w // k, h // k)
            self.bl.append((a, c.framebuffer([a]), d, c.framebuffer([d]), k))
        self.fo = c.framebuffer([c.renderbuffer((w, h), 4)])
        self.sm = []
        for r in (3072, 1536):
            t = c.depth_texture((r, r))
            t.compare_func = "<="
            t.repeat_x = t.repeat_y = False
            self.sm.append((t, c.framebuffer(depth_attachment=t)))
        img = texture or Image.new("RGB", (4, 4), "white")
        self.tex = c.texture(img.size, 3, img.convert("RGB").tobytes())
        self.tex.build_mipmaps()
        self.tex.anisotropy = 8.0
        self.vb = {}
        self.gr = {}

    def _vao(self, malha, dados):
        if id(malha) not in self.vb:
            self.vb[id(malha)] = (self.c.buffer(malha.tobytes()), malha)
        ib = self.c.buffer(dados.tobytes(), dynamic=True)
        vs = []
        for p in (self.prog, self.dep):
            v = [(n, f) for n, f in (("in_pos", "3f"), ("in_nrm", "3f"), ("in_col", "3f"))]
            f1 = " ".join(f if n in p else "12x" for n, f in v)
            n1 = [n for n, _ in v if n in p]
            i = ["a0", "a1", "a2", "b0", "b1", "b2", "i_col"]
            f2 = " ".join("4f" if n in p else "16x" for n in i) + "/i"
            vs.append(
                self.c.vertex_array(
                    p, [(self.vb[id(malha)][0], f1, *n1), (ib, f2, *[n for n in i if n in p])]
                )
            )
        return vs, ib, len(dados)

    def load(self, nome, lote, filtro=None):
        """Prepara um conjunto de peças; devolve o que é preciso para animá-lo depois."""
        g = {}
        for k, (m, *_r) in enumerate(lote.p):
            if filtro is None or filtro[k]:
                g.setdefault(id(m), []).append(k)
        self.drop(nome)
        if not g:
            self.gr[nome] = [[], None, None, None]
            return
        ordem = [k for v in g.values() for k in v]
        M = np.array([lote.p[k][1] for k in ordem])
        osso = np.array([lote.p[k][4] for k in ordem])
        c = np.array([(*lote.p[k][2], lote.p[k][3]) for k in ordem], "f4")
        d = np.zeros((len(ordem), 28), "f4")
        d[:, 24:] = c
        d[:, :12] = d[:, 12:24] = M[:, :3].reshape(-1, 12)
        vs, i = [], 0
        for v in g.values():
            vs.append((self._vao(lote.p[v[0]][0], d[i : i + len(v)]), i, i + len(v)))
            i += len(v)
        self.gr[nome] = [vs, M, osso, d]

    def drop(self, nome):
        for (v, ib, _n), _a, _z in self.gr.pop(nome, [[]])[0]:
            for x in (*v, ib):
                x.release()

    def animate(self, nome, B0, B1):
        vs, M, osso, d = self.gr[nome]
        d[:, :12] = np.einsum("nij,njk->nik", B0[osso][:, :3], M).reshape(-1, 12)
        d[:, 12:24] = np.einsum("nij,njk->nik", B1[osso][:, :3], M).reshape(-1, 12)
        for (v, ib, n), a, z in vs:
            ib.write(d[a:z].tobytes())

    def frame(self, t, cam, clima, nomes, luzes=(), flash=0.0, sombras=None):
        """cam: olho0/olho1, alvo0/alvo1 (início e fim do obturador), fov, foco, lente, alcance."""
        c = self.c
        sol = np.array(clima["sol"], float)
        sol /= np.linalg.norm(sol)
        vaos = [v for n in nomes for v, _a, _b in self.gr[n][0]]
        vsom = vaos if sombras is None else [v for n in sombras for v, _a, _b in self.gr[n][0]]
        for p in (self.prog, self.pceu):
            for n, v in (
                ("u_sun_col", clima["cor"]),
                ("u_zen", clima["zen"]),
                ("u_hor", clima["hor"]),
                ("u_night", clima["noite"]),
                ("u_time", t),
                ("u_sun_dir", tuple(sol)),
                ("u_cloud", clima["nuvens"]),
                ("u_star", clima["estrelas"]),
            ):
                if n in p:
                    p[n].value = v
        P = self.prog
        P["u_fog"].value = clima["fog"]
        L = list(luzes)[:14]
        P["u_nl"].value = len(L)
        P["u_lp"].value = [tuple(l[0]) + (l[2],) for l in L] + [(0, 0, 0, 0)] * (14 - len(L))
        P["u_lc"].value = [tuple(l[1]) for l in L] + [(0, 0, 0)] * (14 - len(L))
        P["u_sh"].value, P["u_skm"].value, P["u_tex"].value = 0, 1, 2
        self.fa.clear()
        al = cam["alcance"]
        k = 1 / math.tan(math.radians(cam["fov"]) / 2)
        perto, longe = 0.15, 900.0
        x = np.cross(sol, (0, 1.0, 0))
        x /= np.linalg.norm(x)
        y = np.cross(sol, x)
        for i in range(self.n):
            s = (i + 0.5) / self.n
            h = [halton(i + 1, q) for q in (2, 3, 5, 7, 11, 13)]
            eye = cam["olho0"] * (1 - s) + cam["olho1"] * s
            at = cam["alvo0"] * (1 - s) + cam["alvo1"] * s
            centro = at.copy()
            centro += (eye - at) * min(0.5, al * 0.3 / (np.linalg.norm(eye - at) + 1e-6))
            r, a = math.sqrt(h[2]) * 0.022, h[3] * 6.283
            ds = sol + (x * math.cos(a) + y * math.sin(a)) * r
            cz = math.sqrt(1 - 0.90 * h[4])
            a = h[5] * 6.283
            sz = math.sqrt(1 - cz * cz)
            dk = np.array([sz * math.cos(a), max(cz, 0.24), sz * math.sin(a)])
            dk /= np.linalg.norm(dk)
            ms = []
            for d, res in ((ds / np.linalg.norm(ds), 3072), (dk, 1536)):
                prof = al * 3
                O = np.diag([1 / al, 1 / al, -1 / prof, 1.0])
                ms.append(
                    O
                    @ look_at(centro + d * 1e-3, centro, (0, 1.0, 0.001) if abs(d[1]) < 0.99 else (0, 0, 1.0))
                )
            V = look_at(eye, at)
            a = h[1] * 6.283
            rl = math.sqrt(h[0]) * cam["lente"]
            dx, dy, f = rl * math.cos(a), rl * math.sin(a), cam["foco"]
            V[0, 3] -= dx
            V[1, 3] -= dy
            V = V.copy()
            V[0] -= dx / f * V[2]
            V[1] -= dy / f * V[2]
            Pj = np.zeros((4, 4))
            Pj[0, 0] = k * self.h / self.w
            Pj[1, 1] = k
            Pj[2, 2] = (longe + perto) / (perto - longe)
            Pj[2, 3] = 2 * longe * perto / (perto - longe)
            Pj[3, 2] = -1
            Pj[0, 2] = (h[2] - 0.5) * 2 / self.w
            Pj[1, 2] = (h[3] - 0.5) * 2 / self.h
            VP = Pj @ V
            c.enable(moderngl.DEPTH_TEST)
            c.disable(moderngl.BLEND)
            self.dep["u_mix"].value = s
            self.dep["u_t"].value = t
            for (tx, fb), M in zip(self.sm, ms):
                fb.use()
                fb.clear(depth=1.0)
                self.dep["u_vp"].write(b(M))
                for v, _i, n in vsom:
                    v[1].render(instances=n)
            self.fh.use()
            self.fh.clear(depth=1.0)
            for n, v in (("u_vp", VP), ("u_sun_m", ms[0]), ("u_sky_m", ms[1])):
                P[n].write(b(v))
            P["u_mix"].value = s
            P["u_t"].value = t
            P["u_eye"].value = tuple(eye)
            P["u_sky_dir"].value = tuple(dk)
            P["u_bias"].value = (al * 0.0016, al * 0.0034, 0.0)
            self.sm[0][0].use(0)
            self.sm[1][0].use(1)
            self.tex.use(2)
            for v, _i, n in vaos:
                v[0].render(instances=n)
            R = V.copy()
            R[:3, 3] = 0
            self.pceu["u_inv"].write(b(np.linalg.inv(Pj @ R)))
            c.depth_func = "<="
            self.q[self.pceu].render(moderngl.TRIANGLE_STRIP)
            c.depth_func = "<"
            c.disable(moderngl.DEPTH_TEST)
            c.enable(moderngl.BLEND)
            c.blend_func = moderngl.ONE, moderngl.ONE
            self.fa.use()
            self.hdr.use(0)
            self.pcopia["t"].value = 0
            self.pcopia["k"].value = 1 / self.n
            self.q[self.pcopia].render(moderngl.TRIANGLE_STRIP)
        c.disable(moderngl.BLEND)
        src = self.acc
        for a, fa, d, fd, kk in self.bl:
            for tx, fb, dr, lim in (
                (src, fd, (1.4 / a.width, 0), 1.6 if kk == 4 else 0.0),
                (d, fa, (0, 1.4 / a.height), 0.0),
            ):
                fb.use()
                tx.use(0)
                self.pborra["t"].value = 0
                self.pborra["d"].value = dr
                self.pborra["lim"].value = lim
                self.q[self.pborra].render(moderngl.TRIANGLE_STRIP)
            src = a
        self.fo.use()
        self.acc.use(0)
        self.bl[0][0].use(1)
        self.bl[1][0].use(2)
        F = self.pfinal
        F["t"].value, F["b1"].value, F["b2"].value = 0, 1, 2
        F["exposicao"].value = clima["expo"]
        F["tempo"].value = t % 7
        F["flash"].value = flash
        self.q[F].render(moderngl.TRIANGLE_STRIP)
        return np.frombuffer(self.fo.read(components=3, alignment=1), "u1").reshape(self.h, self.w, 3)[::-1]


def bounds(lote):
    """Centro e raio aproximados de cada peça, para desenhar só o que aparece."""
    R = {}
    C = np.zeros((len(lote.p), 3))
    r = np.zeros(len(lote.p))
    for k, (m, M, *_x) in enumerate(lote.p):
        if id(m) not in R:
            a, z = m[:, :3].min(0), m[:, :3].max(0)
            R[id(m)] = ((a + z) / 2, np.linalg.norm(z - a) / 2)
        c, q = R[id(m)]
        C[k] = M[:3, :3] @ c + M[:3, 3]
        r[k] = q * np.linalg.norm(M[:3, :3], axis=0).max()
    return C, r


def visible(C, r, cams, prop):
    ok = np.zeros(len(r), bool)
    for c in cams:
        V = look_at(c["olho0"], c["alvo0"])
        P = C @ V[:3, :3].T + V[:3, 3]
        ty = math.tan(math.radians(c["fov"]) / 2) * 1.06
        tx = ty * prop
        z = -P[:, 2]
        d = (z > -r) & (np.abs(P[:, 0]) < tx * z + r * 1.5 + 0.4) & (np.abs(P[:, 1]) < ty * z + r * 1.5 + 0.4)
        ok |= d & (r / np.maximum(z, 0.5) > 0.0006)
    return ok


def casting(C, r, cams):
    ok = np.zeros(len(r), bool)
    for c in cams:
        ok |= np.linalg.norm(C - c["alvo0"], axis=1) - r < c["alcance"] * 2.6
    return ok & (r > cams[0]["alcance"] * 0.003)
