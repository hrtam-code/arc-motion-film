#version 330
in float opacity;
in float size;
out vec4 col;
void main(){
    vec2 q=2.*gl_PointCoord-1.;
    float d=length(q);
    float glint=exp(-10.*dot(q-vec2(-.34,.36),q-vec2(-.34,.36)));
    float shade=.36+.53*pow(min(1.,d),3.)+.35*glint;
    col=vec4(mix(vec3(.61,.83,.91),vec3(1.),shade),opacity*(1.-smoothstep(.58,1.,d))*min(1.,shade+.2));
}
