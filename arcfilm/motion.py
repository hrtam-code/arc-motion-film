"""In-memory 768p motion presets. No encoder, network or credentials required."""
from hashlib import sha256
from pathlib import Path
import sys
import warnings

import numpy as np
from PIL import Image

try:
    import moderngl as gl
except ImportError:
    gl = None

W, H = 1366, 768
SHADERS = Path(__file__).with_name("shaders")
# Same order as the effect constants in surface.frag.
_SURFACE = (
    "surface", "leaves", "mist", "ridge", "lake", "metal", "lantern", "nod",
    "drum", "steam", "crab", "scales", "sway", "condensation", "zest", "sea",
)
EFFECTS = frozenset(_SURFACE + ("dew", "juice", "shore", "surf"))
MAOMING_EFFECTS = """
    dew juice leaves surface surface condensation surface zest
    mist leaves ridge leaves metal lake lake metal lantern metal
    nod drum drum metal metal surface steam surface steam surface
    surface surface steam crab scales surface sway shore surf sea
""".split()

_VERTEX = """#version 330
out vec2 uv;
void main(){
    uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(uv*2.-1.,0.,1.);
}"""


def _shader(name):
    return (SHADERS / name).read_text(encoding="utf-8")


def _context():
    if gl is not None:
        for options in ([{}, {"backend": "egl"}] if sys.platform.startswith("linux") else [{}]):
            try:
                return gl.create_standalone_context(require=330, **options)
            except Exception:  # Native glcontext backends can raise plain Exception.
                continue
    warnings.warn("OpenGL 3.3 unavailable. Using a CPU push-in instead of the requested effect.",
                  RuntimeWarning, stacklevel=2)
    return None


def _push(image, count):
    for i in range(count):
        inset = .018 * i / max(1, count-1)
        box = (W*inset, H*inset, W*(1-inset), H*(1-inset))
        yield image.resize((W, H), Image.Resampling.BICUBIC, box)


def frames(image, shot, count, fps):
    """Yield exactly count RGB frames, with one isolated GL context per shot."""
    effect = shot.get("effect", "surface")
    if effect not in EFFECTS:
        raise ValueError(f"Unknown motion effect: {effect}")
    if image.size != (W, H) or count < 1 or fps <= 0:
        raise ValueError("Expected a 1366x768 plate, positive frame count and frame rate")
    if image.mode != "RGB":
        image = image.convert("RGB")
    ctx = _context()
    if ctx is None:
        yield from _push(image, count)
        return
    try:
        yield from _render(ctx, image, effect, shot["index"], count, fps)
    finally:
        ctx.release()


def _render(ctx, image, effect, index, count, fps):
    pixels = image.tobytes()
    shader = {"dew": "dew", "juice": "dew", "shore": "surf", "surf": "surf"}.get(effect, "surface")
    # The hand-traced rigging and hull fit only the original Tongzi Bay plate.
    # Use the generic sea shader for any other photo, including a new boat.
    if effect == "sea" and sha256(pixels).hexdigest() == _TONGZI:
        shader = "sea"
    p = ctx.program(vertex_shader=_VERTEX, fragment_shader=_shader(shader+".frag"))
    quad = ctx.vertex_array(p, [])
    target = ctx.simple_framebuffer((W, H), components=3)
    target.use()
    source = ctx.texture((W, H), 3, pixels)
    source.repeat_x = source.repeat_y = False
    source.use(0)
    p["sky" if shader == "sea" else "plate"] = 0

    if shader == "surface":
        p["effect"] = _SURFACE.index(effect)
        p["dir"] = 1. if index % 2 else -1.
    elif shader == "dew":
        track = 1 if effect == "dew" else 2
        p["shot"] = track
        curves = [_curve(radius, points) for radius, points in _TRACKS[track]]
    elif shader == "surf":
        p["shore"] = effect == "shore"
        p["noiseMap"] = 1
        noise, spray, points = _surf(ctx)
        noise.use(1)
    else:
        boat, palette, waves = _boat(ctx, image)
        ocean = _spectrum(fps)
        for i, (name, tex) in enumerate(zip(("boat", "pal", "waves"), (boat, palette, waves)), 1):
            p[name] = i
            tex.use(i)

    for k in range(count):
        phase = k / max(1, count-1)
        if shader == "dew":
            yield _dew(p, quad, target, curves, k, count, fps)
            continue
        if shader == "surface":
            p["phase"] = phase
            p["t"] = k / fps
        elif shader == "surf":
            # The shore and spray are a single breaking wave, retimed to fit.
            p["time"] = phase * (10 if effect == "shore" else 9) / 24
        else:
            waves.write(next(ocean))
            p["time"] = k / fps
        quad.render(vertices=3)
        if effect == "surf":
            ctx.enable(gl.BLEND)
            spray["time"] = phase * 9 / 24
            points.render(mode=gl.POINTS)
            ctx.disable(gl.BLEND)
        yield Image.frombytes("RGB", (W, H), target.read(components=3, alignment=1))


# Mark the valleys between the scarlet scales, then along translucent grooves.
# X/Y trace the projected centre, Z is the projected aspect of the contact patch.
_TRACKS = {
    1:[
        (50,[[0,674,465,.49],[4,683,478,.58],[7,683,497,.63],[11,665,520,.64],
             [12,663,523,.68],[15,657,534,.70],[19,669,580,.74],[22,670,606,.75],
             [25,649,635,.76],[28,622,679,.82],[30,605,727,.89]]),
        (23,[[0,1044,560,.61],[6,1043,563,.64],[14,1077,590,.71],[19,1091,612,.73],
             [21,1096,617,.78],[25,1104,630,.78],[30,1094,696,.84]]),
        (14,[[0,346,623,.65],[12,360,630,.69],[18,393,654,.75],[30,402,673,.84]])
    ],
    2:[
        (53,[[0,753,475,.51],[5,769,487,.55],[9,774,510,.59],[13,775,554,.63],
             [16,789,594,.7],[20,837,665,.78],[24,898,734,.85]]),
        (26,[[0,469,518,.55],[7,440,540,.58],[10,421,562,.61],
             [16,382,585,.7],[20,375,596,.73],[24,363,636,.76]]),
        (14,[[0,1044,515,.62],[7,1060,530,.68],[18,1113,563,.74],[24,1140,602,.76]])
    ]
}


def _curve(radius, points):
    # Cubic Hermite interpolation with velocities measured in reference frames.
    data = np.asarray(points, dtype=float)
    ticks, coordinates = data[:, 0], data[:, 1:]
    slopes = np.gradient(coordinates, ticks, axis=0)

    def sample(phase):
        time = np.asarray(phase) * ticks[-1]
        i = np.clip(np.searchsorted(ticks, time)-1, 0, len(ticks)-2)
        span = (ticks[i+1]-ticks[i])[..., None]
        u = (time-ticks[i])[..., None] / span
        a, b = coordinates[i], coordinates[i+1]
        start, end = slopes[i], slopes[i+1]
        point = a+(b-a)*u*u*(3-2*u) + span*u*(1-u)*((1-u)*start-u*end)
        velocity = 6*u*(1-u)*(b-a)/span + (1-u)*(1-3*u)*start + u*(3*u-2)*end
        return point, velocity
    return radius, sample


def _dew(p, quad, target, curves, k, count, fps):
    total = np.zeros(W*H*3, np.float32)
    for offset in np.linspace(-.147, .147, 7):
        frame = np.clip(k+offset, 0, count-1)
        phase = frame / max(1, count-1)
        p["t"], p["phase"] = frame/fps, phase
        params = []
        for radius, curve in curves:
            (x, y, z), (vx, vy, _) = curve(phase)
            r = radius * (.95+.09*(y-450)/270)
            params.extend(((x,y,r,z), (vx,vy,0,0)))
        p["drops"].write(np.asarray(params, np.float32))
        trace, _ = curves[0][1](np.linspace(0, phase, 26))
        p["trace"].write(np.ascontiguousarray(trace[:, :2], np.float32))
        quad.render(vertices=3)
        raw = np.frombuffer(target.read(components=3, alignment=1), np.uint8)
        total += np.square(raw, dtype=np.float32)
    return Image.frombytes("RGB", (W,H), np.rint(np.sqrt(total/7)).astype(np.uint8).tobytes())


def _surf(ctx):
    rng = np.random.default_rng(633)
    noise = ctx.texture((512,512), 4, rng.integers(0,256,(512,512,4),dtype=np.uint8).tobytes())
    spray = ctx.program(vertex_shader=_shader("spray.vert"), fragment_shader=_shader("spray.frag"))
    # Dense patches produce short jets separated by quiet spots across the rim.
    data=[]
    for x0 in [57,148,190,288,325,484,520,607,756,906,967,1100,1161,1245,1300]:
        t0=rng.uniform(-.13,.24)
        for _ in range(43):
            x=x0+rng.normal(0,19)
            y=391+110*((x-683)/683)**2+rng.uniform(-1,12)
            data.append((x,y,t0+rng.normal(0,.085),rng.normal(105,80),
                         rng.uniform(62,215),1.6+6.2*rng.random()**4,rng.uniform(.5,1.)))
    buf=ctx.buffer(np.array(data,np.float32).tobytes())
    pts=ctx.vertex_array(spray,[(buf,'4f 3f','seed','props')])
    ctx.enable(gl.PROGRAM_POINT_SIZE)
    ctx.blend_func=gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA
    return noise, spray, pts


_TONGZI = "e8032f893e09063964ac6fedcd5619586ade224b16580e2b4dd74eac29cb281b"
N = 1024


def _boat(ctx, image):
    plate = np.asarray(image)
    boat = ctx.texture((1260,520), 4, _boat_texture(plate).tobytes())
    palette = ctx.texture3d((128,35,12), 3, _water_ramp(plate).tobytes())
    palette.repeat_x = palette.repeat_y = palette.repeat_z = False
    return boat, palette, ctx.texture((N,N),3,dtype="f4")


def _boat_texture(plate):
    import cv2 as cv
    # Rotoscope at four samples per pixel to preserve the fine rigging.
    tex = cv.resize(plate[550:680,530:845], (1260,520), interpolation=cv.INTER_CUBIC)
    m = np.zeros(tex.shape[:2], np.uint8)
    def face(*pts):
        cv.fillPoly(m, [np.array(pts)], 255, cv.LINE_AA)
    def rope(size, *pts):
        cv.polylines(m, [np.array(pts)], False, 255, size, cv.LINE_AA)
    face((149,322),(155,304),(155,285),(164,276),(183,276),(201,283),(217,283),
         (224,296),(222,315),(231,312),(243,295),(290,292),(295,248),(270,247),
         (280,236),(327,231),(338,215),(351,226),(372,225),(403,205),(418,177),
         (431,172),(440,179),(445,229),(460,240),(492,231),(497,247),(478,260),
         (467,263),(466,290),(490,292),(494,319),(505,318),(527,314),(548,311),
         (557,328),(643,328),(665,322),(701,326),(803,314),(812,305),(849,308),
         (880,301),(892,292),(916,289),(938,299),(968,288),(996,285),(1026,275),
         (1063,270),(1093,263),(1109,254),(1122,257),(1128,284),(1110,298),(1093,316),
         (1076,347),(1043,418),(836,423),(658,422),(499,417),(360,413),(219,406),
         (175,343))
    face((960,66),(985,76),(1016,86),(1036,99),(1011,99),(1016,105),
         (1016,120),(986,118),(960,116))
    face((572,175),(592,174),(605,184),(605,204),(598,218),(591,239),
         (577,215),(571,205))
    for size, points in [
        (4,[(440,87),(442,135)]),(10,[(439,124),(447,236)]),
        (3,[(585,83),(587,146)]),(7,[(585,114),(588,158),(593,344)]),
        (4,[(956,56),(959,108),(953,149)]),(13,[(952,134),(955,202),(951,312)]),
        (4,[(272,220),(221,333)]),(6,[(259,180),(276,232)]),
        (5,[(307,193),(301,235)]),(7,[(138,209),(210,214),(272,212)]),
        (4,[(445,187),(519,174),(589,148)]),(4,[(493,240),(589,147)]),
        (4,[(969,148),(1018,224),(1062,274)]),(4,[(973,150),(774,179),(675,181)]),
        (7,[(590,150),(684,194),(775,225),(929,296)]),
        (3,[(945,159),(918,184),(933,201)]),(3,[(705,249),(761,230)]),
        (4,[(825,193),(864,193)]),(4,[(151,322),(138,350),(76,409),(58,408)]),
        (4,[(1106,279),(1150,373),(1184,429),(1200,430)]),
    ]:
        rope(size,*points)
    alpha = cv.GaussianBlur(m,(5,5),.86)[:,:,None].astype(np.float32)/255
    # Premultiplied edge sampling keeps the moving matte free from cyan fringes.
    tex = tex.astype(np.float32)/255
    tex += .26*(tex-cv.GaussianBlur(tex,(15,15),3.1))
    return np.uint8(255*np.clip(np.dstack((tex*alpha,alpha)),0,1))


def _water_ramp(plate):
    import cv2 as cv
    # The plate contributes only low-resolution distributions of color. Wave
    # geometry and reflection coordinates are generated afresh for every frame.
    palette = np.empty((12,35,128,3), np.float32)
    for j,y in enumerate(np.linspace(389,768,12)):
        for i,x in enumerate(np.linspace(0,W,35)):
            if y>530 and 515<x<862:
                x = 490 if x<675 else 890
            horizon = 389 + 93*((x-683)/683)**2
            yc = max(y, horizon+18)
            roi = plate[int(max(horizon+9, yc-29)):int(yc+28),
                        max(0,int(x)-41):int(x)+42].reshape(-1,3)
            roi = roi[np.argsort(roi[:,0]*.27+roi[:,1]*.64+roi[:,2]*.09)]
            palette[j,i] = cv.resize(roi.reshape(1,-1,3).astype(np.float32),
                                     (128,1), interpolation=cv.INTER_AREA)[0]
    for layer in palette:
        layer[:] = cv.GaussianBlur(layer,(5,3),.8)
    return np.uint8(np.clip(palette,0,255))


def _spectrum(fps):
    """Directional gravity / capillary waves. The periodic tile represents 43 m."""
    kx = (2*np.pi*np.fft.rfftfreq(N,43/N))[None,:]
    kz = (2*np.pi*np.fft.fftfreq(N,43/N))[:,None]
    k = np.hypot(kx,kz)
    q = np.hypot(1.72*kx,kz)
    amp = np.exp(-.5*(2.1/(q+.001))**2 - .5*(q/28)**2)/(q+.001)**2.26
    rng = np.random.default_rng(3812)
    C = (amp*(rng.normal(size=k.shape)+1j*rng.normal(size=k.shape))).astype('complex64')
    # The two halves travel towards camera but arrive from different bearings.
    omega = np.sqrt(9.81*k + 7.3e-5*k**3)*np.sign(kz)
    omega *= np.where(rng.random(k.shape)<.16,-1,1)
    C[:,0] = 0
    shift = np.exp(-1j*omega*.78/fps).astype('complex64')
    field = np.stack([C, C*(1j*kx), C*(1j*kz)]).astype('complex64')
    sigma = np.fft.irfft2(field).std(axis=(1,2),keepdims=True)
    field /= sigma
    while True:
        h = np.fft.irfft2(field)
        yield np.ascontiguousarray(h.transpose(1,2,0), dtype=np.float32)
        field *= shift
