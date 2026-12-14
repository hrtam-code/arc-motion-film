#version 330
in vec2 uv;
out vec4 color;
uniform sampler2D plate;
uniform int effect;
uniform float dir;
const int SURFACE=0, LEAVES=1, MIST=2, RIDGE=3, LAKE=4, METAL=5, LANTERN=6,
          NOD=7, DRUM=8, STEAM=9, CRAB=10, SCALES=11, SWAY=12, CONDENSATION=13,
          ZEST=14, SEA=15;
uniform float t;
uniform float phase;
const float aspect=1366./768.;
const vec2 center=vec2(.5,.505);
float hash(vec2 v) {
  vec3 q=fract(vec3(v.xyx)*.1031);
  q+=dot(q,q.yzx+33.33);
  return fract((q.x+q.y)*q.z);
}
float noise(vec2 v){
  vec2 b=floor(v),d=fract(v);
  d=d*d*(3.-2.*d);
  return mix(mix(hash(b),hash(b+vec2(1,0)),d.x),mix(hash(b+vec2(0,1)),hash(b+1.),d.x),d.y);
}
float fog(vec2 v){
  return noise(v)*.55+noise(v*2.17+vec2(2.6,5.2))*.27+noise(v*4.39)*.13+noise(v*9.)*.05;
}
float bell(float x){return exp(-x*x);}
mat2 turn(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
float luma(vec3 c){return dot(c,vec3(.213,.715,.072));}
// A spherical cap under an orthographic camera. Only its front hemisphere is sampled.
vec2 revolve(vec2 p,float angle) {
  const float r=2.90;
  vec2 v=(p-center)*vec2(aspect,1.)-vec2(0.,r);
  float z2=r*r-dot(v,v);
  if(z2<=0.)return p;
  vec2 xr=turn(angle)*vec2(v.x,sqrt(z2));
  return p+vec2((xr.x-v.x)/aspect,0.)*smoothstep(0.,.20,z2);
}
vec3 condensation(vec3 base,vec2 p,vec2 at,float r){
  vec2 q=(p-at)*vec2(aspect,1.)/r;
  float d=dot(q,q);
  if(d>1.6)return base;
  float edge=smoothstep(.78,1.06,d);
  float h=sqrt(max(0.,1.-d));
  vec3 refr=texture(plate,p-q*vec2(1./aspect,1.)*r*(.53+1.05*h)).rgb;
  vec3 glass=mix(refr*.82,vec3(.96,.99,1.),.46*pow(1.-h,2.2));
  glass+=.67*exp(-48.*dot(q+vec2(.33,.55),q+vec2(.33,.55)));
  glass+=vec3(.52,.36,.23)*bell((length(q)-.68)*8.)*max(q.y,0.);
  return mix(glass,base*(1.-.26*bell((length(q-vec2(.06,.10))-1.)*7.)),edge);
}
void main(){
  float u=phase, a=u-.5;
  float d=uv.y-.505-.14*pow(abs(uv.x*2.-1.),2.);
  float low=smoothstep(.012,.10,d);
  vec2 p=uv;
  bool hill=effect==MIST||effect==RIDGE||effect==LEAVES||effect==LAKE;
  bool leaves=effect==LEAVES;
  bool metal=effect==METAL||effect==DRUM||effect==SCALES;
  bool hot=effect==STEAM||effect==CRAB;
  float yaw=dir*a*(metal?.042:.035);
  float z=1.042+.024*dir*a;
  if(effect==SEA){
    // Keep the silhouette locked. Shift fine reflections faster than broad swells.
    float swell=sin(uv.x*19.+uv.y*25.-t*2.4)+.5*sin(uv.y*38.+t*4.);
    vec2 patchUV=uv*vec2(36.,240.)+vec2(-1.8*t,3.7*t);
    float ripples=noise(patchUV)+noise(patchUV*1.8-t*4.)-1.;
    float water=smoothstep(.0,.095,d);
    vec2 flow=vec2(.0016*swell,.0018*dot(vec2(1.,.8),vec2(ripples,swell)));
    vec3 base=texture(plate,uv+flow*water).rgb;
    color=vec4(base*(1.+water*(.088*ripples+.026*swell))+
               water*smoothstep(.67,.95,ripples)*vec3(.18,.16,.12),1.);
    return;
  }
  if(hill){
    // Two depth ranges: a near foreground track and a locked distant crest.
    float nearField=smoothstep(.52,1.,uv.y);
    p=center+(uv-center)/(1.036+.025*u);
    p.x+=dir*a*(.009+.028*nearField);
    if(leaves){
      float gust=sin(9.*uv.x-10.*t+1.6*noise(p*9.))+.42*sin(28.*uv.x-16.*t);
      float twig=noise(p*vec2(61.,43.)+t*vec2(-2.,.22))-.5;
      p+=vec2(.0038*gust+.003*twig,.0025*gust-.003*twig)*smoothstep(-.07,.03,d);
    }
  }else if(effect==NOD){
    float tilt=.034*sin(u*4.9-.8);
    vec2 pivot=vec2(.5,.74);
    p=pivot+(turn(tilt)*((uv-pivot)*vec2(aspect,1.)))/vec2(aspect,1.)/1.055;
    p.y-=.012+.014*sin(u*5.1-.8);
  }else{
    p=center+(p-center)/z;
    if(effect==DRUM){
      float ring=exp(-4.5*u)*sin(20.*u);
      p.y+=.012*ring;
      yaw*=.47;
    }
    if(effect==SWAY)p.y+=.009*sin(u*3.);
    p=revolve(p,yaw);
  }
  p=clamp(p,vec2(.001),vec2(.999));
  vec3 rgb=texture(plate,p).rgb;
  float lum=luma(rgb);
  float front=smoothstep(.48,.56,p.y);
  if(hill){
    if(effect==MIST||effect==RIDGE){
      vec2 st=vec2(uv.x*4.-t*1.14,uv.y*10.+t*.52);
      float alpha=(effect==MIST?.47:.33)*smoothstep(.40,.86,fog(st))*bell((uv.y-.86+.05*sin(uv.x*6.))/.11);
      rgb=mix(rgb,vec3(.98,.94,.9),alpha);
    }
    if(leaves){
      float gust=sin(8.*uv.x-8.4*t+1.8*noise(p*6.));
      rgb*=1.+low*(.063*gust+.054*(noise(p*40.+vec2(-2.1*t,0.))-.5));
    }
    if(effect==LAKE){
      float water=smoothstep(.02,.18,rgb.b-rgb.r)*smoothstep(.695,.79,p.y);
      vec2 st=vec2(uv.x*41.,uv.y*224.);
      float waves=noise(st+vec2(-1.4,3.5)*t)+noise(st*1.36-vec2(.5,4.)*t);
      rgb+=water*(vec3(.23,.27,.26)*smoothstep(1.35,1.76,waves)+.085*(waves-1.));
    }
  }else if(effect==LANTERN){
    float pulse=.08*sin(t*13.)+.034*sin(32.*t);
    float glow=bell((uv.x-.22-.55*u)/.25);
    rgb+=smoothstep(.19,.70,rgb.r)*vec3(1.,.43,.09)*(pulse+.20*glow);
  }else{
    // Grazing illumination on relief. Direction follows the yaw of the object.
    float hLight=bell((p.x-.45-dir*a*.65)/.20);
    float sheen=metal?.22:.077;
    rgb+=vec3(1.,.92,.77)*front*sheen*hLight*(.08+smoothstep(.16,.82,lum));
    if(effect==SCALES)rgb+=vec3(.12,.18,.24)*low*bell((p.x-.26-.50*u)/.17)*smoothstep(.3,.8,lum);
    if(effect==CONDENSATION||effect==ZEST||effect==CRAB){
      vec2 at=vec2(.58+.061*u+.005*sin(6.*u),.62+.20*u*u);
      rgb=condensation(rgb,p,at,effect==ZEST?.028:.020);
    }
    if(hot){
      vec2 st=vec2(uv.x*8.,uv.y*4.+t*2.25);
      st.x+=.44*sin(uv.y*11.+t*3.)+noise(st*.95);
      float steam=smoothstep(.39,.78,fog(st))*smoothstep(.41,.80,uv.y)*bell((uv.x-.46)/.38);
      rgb=mix(rgb,vec3(1.,.98,.92),steam*.36);
    }
  }
  color=vec4(clamp(rgb,0.,1.),1.);
}
