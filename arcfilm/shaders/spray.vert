#version 330
in vec4 seed;
in vec3 props;
out float opacity;
out float size;
uniform float time;
void main(){
    float t=time-seed.z;
    float x=seed.x+seed.w*t;
    float y=seed.y-t*props.x+690.*t*t;
    gl_Position=vec4(2.*vec2(x,y)/vec2(1366.,768.)-1.,0.,1.);
    opacity=smoothstep(0.,.03,t)*(1.-smoothstep(.92,1.19,t*690./props.x))*props.z;
    gl_PointSize=size=props.y;
}
