#version 330
out vec4 color;
uniform sampler2D plate;
uniform sampler2D noiseMap;
uniform float time;
uniform bool shore;
const vec2 dims=vec2(1366.,768.);
float sat(float x){return clamp(x,0.,1.);}
float n(vec2 x){return texture(noiseMap,(x+.5)/512.).x;}
vec3 img(vec2 x){return texture(plate,x/dims).rgb;}
float fb(vec2 p){
    return .49*n(p)+.27*n(p*2.11)+.14*n(p*4.28)+.07*n(p*8.8)+.04*n(p*17.3);
}
// Thin-film rims, highlights and neighbouring cells.
vec3 bubbles(vec2 p){
    vec2 u=fract(p);
    float d=4.,r=0.;vec2 v=vec2(0.);
    for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
        vec2 a=vec2(i,j);
        vec3 s=texture(noiseMap,(floor(p)+a+.5)/512.).rgb;
        vec2 q=u-a-.18-.64*s.xy;
        float dr=length(q)/(.14+.28*s.z);
        if(dr<d){d=dr;v=q;r=s.z;}
    }
    float rim=1.-smoothstep(.0,.30,abs(d-.91));
    return vec3(rim,1.-smoothstep(.91,1.09,d),rim*sat(-2.1*v.x-2.5*v.y));
}
float front(vec2 p,float t){
    float x=p.x;
    float h=744.-365.*t+130.*t*t;
    float lift=100.*exp(-pow(abs((x-777.)/133.),4.))*smoothstep(0.,.42,t);
    return p.y-h-lift-19.*sin(.009*x+.9*t)-13.*cos(.017*x-t)-51.*(fb(vec2(.024*x,8.8+.008*p.y+1.4*t))-.5);
}
vec3 wash(vec2 p,float t){
    float d=front(p,t);
    vec3 base=img(p);
    if(d< -10.)return base;
    vec2 q=p+vec2(-55.*t,308.*t-128.*t*t);
    float h=smoothstep(0.,45.,d);
    vec2 slope=vec2(sin(.052*q.x+.103*q.y+3.*t),sin(.024*q.x-.23*q.y+2.*t))+
      1.8*(texture(noiseMap,q*vec2(.043,.12)/512.).xy-.5);
    vec3 wet=img(p+(2.+2.*h)*slope)*vec3(.55,.78,.84);
    wet=mix(wet,vec3(.12,.58,.6),.12+.21*h);
    wet+=vec3(.45,.76,.91)*(.045+.085*slope.y*slope.y);
    float agitation=fb(q*.028+vec2(3.*t,-.6*t));
    vec3 b=bubbles(q/vec2(10.,7.)+slope*.085);
    vec3 c=bubbles(q/vec2(4.6,3.7)+vec2(t*.7,.0));
    float streak=smoothstep(.23,.67,agitation+.35*exp(-abs(d-7.)*.045)-.0026*d);
    float foam=streak*sat(1.-.67*b.y-.17*c.y+.62*b.x+.32*c.x);
    float lace=exp(-abs(d-3.+1.6*slope.x)*.47);
    vec3 water=mix(wet,vec3(.97,.99,1.),sat(foam+.67*lace));
    water+=b.z*.6+c.z*.46+vec3(.42)*smoothstep(1.1,1.41,slope.y);
    return mix(base*(1.-.37*exp(-.19*abs(d+2.))),water,smoothstep(-1.,2.,d));
}
vec3 crest(vec2 p,float t){
    float h=388.+110.*pow(abs((p.x-683.)/683.),2.);
    float d=p.y-h;
    if(d< -30.)return img(p);
    float w=smoothstep(-26.,5.,d);
    vec2 q=vec2(p.x-78.*t,p.y-130.*t);
    float crosswave=sin(.029*p.x-8.*t)+.46*cos(.059*p.x+12.*t);
    vec2 slope=vec2(sin(.024*q.y+.037*q.x),cos(.098*q.y-.019*q.x));
    vec2 sl=texture(noiseMap,q*vec2(.031,.078)/512.).xy-.5;
    float deep=smoothstep(35.,162.,d);
    vec3 base=img(p+vec2(-68.*t*w*smoothstep(0.,125.,p.x),0.)+w*(mix(vec2(0.,crosswave*4.),vec2(5.*slope.x,-108.*t+3.*slope.y),deep)+sl*3.5));
    float shimmer=fb(q*vec2(.023,.109));
    float grain=n(q*.28);
    float foamDepth=38.+56.*(shimmer-.5)+55.*t+10.*crosswave;
    float edge=smoothstep(-11.,5.,d+17.*(shimmer-.5)+4.*crosswave);
    float field=edge*(1.-smoothstep(.36*foamDepth,foamDepth,d));
    vec3 b=bubbles(q/vec2(12.,8.)+.33*sl);
    vec3 c=bubbles(q/vec2(4.4,3.5)+.17*slope);
    float froth=sat(field*(.25+.65*b.x-.2*b.y+.54*c.x+.52*(grain-.5)));
    vec3 outc=mix(base,vec3(.89,.97,1.),froth);
    outc+=w*(b.z*.47+c.z*.32)*field;
    float spec=pow(sat(.5+.26*slope.y+.6*sl.x+.24*(shimmer-.4)),10.);
    outc+=w*(.63*spec*vec3(1.,.97,.78)+.15*(shimmer-.51));
    return outc;
}
void main(){
    vec2 p=gl_FragCoord.xy;
    color=vec4(shore ? wash(p,time) : crest(p,time),1.);
}
