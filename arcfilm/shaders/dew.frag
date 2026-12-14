#version 330
out vec4 frag;
uniform int shot;
uniform float phase;
uniform float t;
uniform sampler2D plate;
uniform vec4 drops[6];
uniform vec2 trace[26];
const vec2 res=vec2(1366.,768.);
vec3 at(vec2 p){return texture(plate,p/res).rgb;}
float sq(float a){return a*a;}
float gauss(vec2 a){return exp(-dot(a,a));}
float bump(float x){return exp(-x*x);}
vec3 lit(vec2 p){
    vec3 c=at(p);
    // Travelling softbox over the pinpoints already present in the plate.
    float light=sin(phase*4.3-.0052*p.x+.008*p.y);
    float gloss=smoothstep(.42,.94,c.g);
    float strength=smoothstep(383.,425.,p.y)*light;
    return c*(1.+strength*.024)+vec3(1.,.92,.83)*gloss*strength*.093;
}

vec3 rivulet(vec3 col,vec2 p){
    if(abs(p.x-700.)>235.||p.y<450.||p.y>drops[0].y)return col;
    float d=1000.,side=0.,u=0.;
    for(int i=0;i<25;i++){
        vec2 a=p-trace[i], v=trace[i+1]-trace[i];
        float f=clamp(dot(a,v)/max(.000001,dot(v,v)),0.,1.);
        vec2 w=a-v*f;
        if(length(w)<d){
            d=length(w);side=sign(dot(w,vec2(v.y,-v.x)));u=(float(i)+f)/25.;
        }
    }
    float w=4.+12.*u+1.2*sin(p.y*.21)+2.6*sin(p.y*.085);
    float dist=d/w;
    if(dist>1.5)return col;
    float weight=(.44+.42*u)*smoothstep(0.,.13,u);
    float a=(1.-smoothstep(.76,1.12,dist))*weight;
    vec3 wet=lit(p-vec2(2.6*side,-.6)*dist);
    wet*=.913;
    wet+=vec3(.32,.32,.30)*bump((dist-.84)*8.)*(.46-.39*side)*(.5+.5*sin(p.x*.12+p.y*.09));
    return mix(col,wet,a);
}

// A slanted contact plane clips the water surface. Trace the incident ray
// through the bead to either that plane or a second water/air interface.
vec3 bead(vec3 col,vec2 p,vec4 drop,vec2 vel,float seed){
    float r=drop.z;
    vec2 c=drop.xy;
    if(any(greaterThan(abs(p-c),vec2(r*1.85))))return col;
    vec2 fwd=normalize(vel+vec2(.0001,3.3));
    vec2 side=vec2(fwd.y,-fwd.x);
    float velocity=length(vel);
    float wobble=sin(t*21.+seed);
    float pull=clamp(velocity/r*.83,0.,.46);
    vec2 a=(p-c)/r;
    float stretch=1.+pull*.51+.029*wobble;
    float y=dot(a,fwd)/stretch;
    float x=dot(a,side)*sqrt(stretch);
    // Narrow the receding side, keeping the advancing meniscus round.
    x*=1.-(.036+pull*.33)*y;
    x+=y*y*(.027*sin(14.*t+seed)+.065*fwd.x);
    vec2 q=x*side+y*fwd;
    q*=1.+.012*sin(q.x*6.+3.*q.y+seed+5.*t)*cos(4.*q.y-6.*t);
    float nz=drop.w;
    vec3 plane=normalize(vec3(.13*(c.x-683.)/340.-.06*fwd.x,-sqrt(1.-nz*nz),nz));
    float sink=shot==1?.105:.215;
    float dist=length(q);
    float z=sqrt(max(.000001,1.-dist*dist));
    vec3 hit=vec3(q,z);
    float contact=dot(plane,hit)-sink;
    vec2 root=plane.xy*sink;
    vec2 proj=q-root;
    vec2 slope=normalize(plane.xy);
    float baseR=sqrt(1.-sink*sink);
    vec2 projDir=proj+slope*dot(proj,slope)*(1./nz-1.);
    float sd=length(projDir)-baseR;
    float shadow=gauss((projDir-vec2(.23,.25))*1.27);
    float dark=bump((sd+.02)*9.);
    col*=1.-.33*shadow-.185*dark;
    col+=vec3(1.,.80,.62)*.095*gauss((projDir-vec2(.60,.72))*vec2(2.,3.4));
    float aa=1.24/r;
    float edge=smoothstep(-aa,aa,min(1.-dist,contact*nz));
    if(edge<=0.)return col;
    vec3 n=normalize(vec3(q+side*(x*pull*.38)+fwd*y*(1./stretch-1.),z));
    vec3 I=vec3(0.,0.,-1.);
    vec3 ray=refract(I,n,1./1.333);
    float path=contact/max(.001,-dot(ray,plane));
    float exitD=-2.*dot(hit,ray);
    vec3 exitHit=hit+exitD*ray;
    float viewSky=smoothstep(-.07,.055,path-exitD);
    vec3 body=lit(p+ray.xy*min(path,exitD)*r);
    vec3 behind=lit(c+exitHit.xy*r*.75+vec2(0.,.5*r));
    vec3 env=(shot==1?vec3(.02,.135,.145):vec3(.34,.025,.04));
    body=mix(body,behind*.72+env*.24,viewSky);
    // Soft caustic with a bright core on the opposite side of the key.
    vec2 hot=projDir-vec2(.29,.76);
    float focus=gauss(vec2(hot.x*1.72,hot.y*3.15));
    float rim=gauss(vec2(hot.x*1.4,(hot.y+.27*hot.x*hot.x)*8.));
    float grain=dot(at(c+r*q*1.38)-at(c+r*q*1.42),vec3(.40,.85,.35));
    float caust=(focus*.53+rim*.26)*clamp(1.+grain*1.47,.46,1.75);
    vec3 warm=vec3(1.,.93,.83);
    body=body*(.85+.42*focus)+warm*caust*(shot==1?.89:.48);
    float fr=.021+.979*pow(1.-n.z,5.);
    vec3 R=reflect(I,n);
    vec3 reflection=mix(vec3(.84,.89,.95),env,smoothstep(-.92,-.26,R.y));
    reflection=mix(reflection,lit(c)*.95,smoothstep(.35,.87,R.y));
    vec3 liquid=mix(body,reflection,fr);
    // Left rectangular key and two broad reflection cards.
    vec2 light=n.xy-vec2(-.575+.075*sin(phase*4.+seed)-.104*fwd.x,-.61+.035*cos(t*10.));
    vec2 keyRot=vec2(.72*light.x-.695*light.y,.695*light.x+.72*light.y);
    float spec=gauss(keyRot*vec2(5.65,23.))*1.27+gauss(keyRot*vec2(3.4,7.6))*.22;
    spec+=gauss((keyRot-vec2(.23,.016))*vec2(13.,24.))*.47;
    spec+=gauss((n.xy-vec2(.89,.14))*vec2(30.,6.5))*.40;
    spec+=gauss((n.xy-vec2(.57,-.50))*vec2(4.4,6.8))*.125;
    liquid+=spec*warm;
    liquid+=vec3(.18,.17,.17)*bump((dist-.962)*39.)*(.68-.31*n.y);
    liquid+=warm*bump((sd+.048)*26.)*.32*smoothstep(-.15,.68,q.y+.24*q.x);
    return mix(col,liquid,edge);
}

void main(){
    vec2 p=gl_FragCoord.xy;
    vec3 col=lit(p);
    if(p.y>390.){
        col=rivulet(col,p);
        // A few pinhead-sized beads stay on the trail after the contact line passes.
        vec2 centre=drops[0].xy;
        vec3 a=shot==1?vec3(677.,483.,4.8):vec3(761.,489.,6.2);
        vec3 b=shot==1?vec3(657.,534.,6.6):vec3(781.,552.,4.2);
        vec3 d=shot==1?vec3(670.,587.,3.5):vec3(792.,601.,3.6);
        vec3 e=shot==1?vec3(646.,640.,4.6):vec3(800.,612.,6.1);
        if(centre.y>a.y+6.)col=bead(col,p,vec4(a,.61),vec2(0.),.3);
        if(centre.y>b.y+6.)col=bead(col,p,vec4(b,.73),vec2(0.),1.1);
        if(centre.y>d.y+6.)col=bead(col,p,vec4(d,.78),vec2(0.),1.7);
        if(centre.y>e.y+6.)col=bead(col,p,vec4(e,.79),vec2(0.),1.9);
        for(int i=0;i<6;i+=2)col=bead(col,p,drops[i],drops[i+1].xy,float(i)*1.36);
    }
    frag=vec4(col,1.);
}
