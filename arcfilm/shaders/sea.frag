#version 330
uniform sampler2D sky, boat, waves;
uniform sampler3D pal;
uniform float time;
out vec4 color;
const vec2 res = vec2(1366.,768.);
const vec3 bronze = vec3(1.,.54,.11);
const vec2 pivot = vec2(688.,653.);
float sq(float x){return x*x;}
float G(float x){return exp(-x*x);}
vec4 hull(vec2 q){
    if(abs(q.x-688.)>157. || abs(q.y-615.)>64.)return vec4(0.);
    if(q.y<586. && q.x>770.){
        float d=(q.x-770.)/18.;
        q.y+=d*(1.9*sin(d*7.-time*10.)+.85*sin(13.*d-time*15.));
        q.x+=d*1.45*sin(time*7.7);
    }
    return textureLod(boat,(q-vec2(530.,550.))/vec2(315.,130.),0.);
}

vec3 water(vec2 p){
    // Project through a narrow field of view onto the sea. Dispersive waves
    // and shorter crossing wind waves independently alter the reflecting normal.
    float z=.74+(p.y-388.)*.00144;
    vec2 world=vec2((p.x-683.)/20., (p.y-620.)*.206)/z;
    vec3 swell=textureLod(waves,world/43.,0.).rgb;
    vec3 crossSea=textureLod(waves,
        (mat2(.953,.303,-.303,.953)*world*.71+vec2(4.3,7.1))/43.,0.).rgb;
    vec2 advection=vec2(swell.y*.062,crossSea.x*.138+swell.z*.047);
    vec3 shortWave=textureLod(waves,
        (mat2(.84,.54,-.54,.84)*(world+advection)*2.31+vec2(16.,time*.41))/43.,0.).rgb;
    vec3 slope=textureLod(waves,(world+advection*.63)/43.,0.).rgb;
    vec3 sea=slope+.33*shortWave+.38*crossSea;
    float facing=.98*sea.z+.17*sea.y+.25*sea.x;
    float rank=.5+.5*tanh(facing*(.82+.035*facing*facing));
    float sunbeam=G((p.x-275.)/146.);
    vec3 col=textureLod(pal,vec3((rank*127.+.5)/128.,
            (.5+34.*p.x/res.x)/35.,(.5+11.*(p.y-389.)/379.)/12.),0.).rgb;
    // Grazing sunset on wave faces and speckles at the brightest crests.
    float spark=G((facing-1.52)*3.8)*G(shortWave.y*.82);
    col+=sunbeam*spark*vec3(.27,.33,.20);
    col+=sunbeam*G((facing-2.05)*6.)*G(shortWave.x*2.3)*vec3(.44,.47,.39);
    col*=1.+.063*clamp(swell.x,-2.,2.);

    if(abs(p.x-688.)<250. && p.y>525.){
        float roll=.0175*sin(2.49*time+.16)+.008*sin(4.17*time-.69);
        vec2 ship=vec2(14.*(time-2.)+.53*sin(2.49*time),
                  2.34*sin(3.01*time+.59)+.74*sin(4.77*time-.25));
        vec2 q=mat2(cos(roll),-sin(roll),sin(roll),cos(roll))*(p-pivot-ship)+pivot;
        float waterline=653.3+.014*(q.x-688.)+.62*sea.x;
        float below=q.y-waterline;
        float glow=1.+.08*cos(5.*time)+.05*sin(8.97*time);
        if(below>-5.){
            float d=max(0.,below);
            float wd=1.+.102*d;
            vec2 r=vec2(q.x+.56*wd*sea.y,653.-d+wd*1.77*sea.z);
            float shade=G(d*.042)*(1.-smoothstep(92.,119.,abs(q.x-687.)));
            col*=1.-.51*shade;
            vec4 reflected=hull(r);
            vec3 reflectedColor=reflected.rgb*vec3(.71,.57,.50);
            float opacity=.88*exp(-d*.023)*smoothstep(-2.,0.,below);
            col=col*(1.-opacity*reflected.a)+reflectedColor*opacity;
            float line=G((q.x-677.+sea.y*wd*.89)/(2.8+.10*d));
            float lamp=line*exp(-d*.012)*smoothstep(-1.,2.,below)*glow;
            col+=bronze*lamp*(.16+1.24*smoothstep(.1,1.24,sea.z));
            // The bow and stern displace a shallow V and a broken trailing wake.
            float wake=G((below-(794.-q.x)*.077+1.1*sea.x)/1.1)*G((q.x-779.)/22.);
            wake+=G((below-(579.-q.x)*.096+1.45*sea.x)/1.5)*G((q.x-561.)/39.);
            col+=vec3(.23,.20,.14)*wake*clamp(.6+sea.z,0.,1.);
        }
        float wet=smoothstep(1.6,3.5,below);
        vec4 body=hull(q)*(1.-wet);
        col=col*(1.-body.a)+body.rgb;
        col+=bronze*glow*.235*exp(-.023*dot(q-vec2(677.,598.),q-vec2(677.,598.)));
    }
    return col;
}

void main(){
    vec2 p=gl_FragCoord.xy;
    float curve=387.84+93.2*sq((p.x-683.)/683.);
    if(p.y<curve-1.){
        color=vec4(textureLod(sky,p/res,0.).rgb,1.);
        return;
    }
    vec3 a=water(p+vec2(-.31,-.17));
    vec3 b=water(p+vec2(.17,-.31));
    vec3 c=water(p+vec2(-.17,.31));
    vec3 d=water(p+vec2(.31,.17));
    vec3 horizon=textureLod(sky,vec2(p.x,curve-3.)/res,0.).rgb;
    color=vec4(mix(horizon,(a+b+c+d)*.25,smoothstep(-.77,.77,p.y-curve)),1.);
}
