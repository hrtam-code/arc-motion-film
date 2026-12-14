"""A deterministic, offline set of four illustrated plates for the Maoming short."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H = 1366, 768


def _mix(a, b, factor):
    weight = np.clip(factor, 0, 1)[..., None]
    return np.asarray(a, np.float32) * (1-weight) + np.asarray(b, np.float32) * weight


def _plates():
    rng = np.random.default_rng(1618)
    x = np.arange(W, dtype="f")[None, :]
    y = np.arange(H, dtype="f")[:, None]
    d = y - 388 - 110*((x-683)/683)**2

    def noise(dx, dy=None):
        field = rng.standard_normal((H//(dy or dx), W//dx), dtype="f")
        return np.asarray(Image.fromarray(field).resize((W, H), Image.Resampling.BICUBIC))

    def plate(top, bottom, body, border=d):
        sky = _mix(top, bottom, y/495 + .07*np.cos(x/300))
        color = _mix(sky, body, border+.5) + 1.6*noise(1)[..., None]
        return Image.fromarray(color.clip(0, 255).astype("uint8"))

    # Fruit scales. The gap between the two nearest cell centres defines a bevel.
    u = x/54 + .12*noise(38) + .025*noise(9)
    v = np.sqrt(np.maximum(0, d+8))*.38 + .10*noise(38) + .025*noise(9)
    gx, gy = np.floor(u).astype(int), np.floor(v).astype(int)
    seeds = rng.uniform(.15, .85, (20, 40, 2)).astype("f")
    first = second = np.full_like(d, 20)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            point = seeds[gy+j+3, gx+i+3]
            dist = (u-gx-i-point[..., 0])**2 + (v-gy-j-point[..., 1])**2
            second = np.minimum(second, np.maximum(first, dist))
            first = np.minimum(first, dist)
    bevel = 1-np.exp(-4*(second-first))
    height = bevel - .65*first + .18*np.exp(-first*14) + .06*noise(4) + .024*noise(1)
    dy, dx = np.gradient(height)
    light = .39 + .45*bevel - .00035*x + .09*noise(75) + 1.6*dx + 1.9*dy
    fruit = _mix((77, 5, 23), (255, 66, 33), light)
    fruit += _mix((0, 0, 0), (116, 166, 119), (light-.95)*2.3)
    gleam = np.exp(-65*((dx-.09)**2+(dy-.12)**2)) * np.exp(-((x-380)/470)**2-d.clip(0)/210)
    fruit = _mix(fruit, (255, 205, 146), gleam**2*.84)
    yield plate((1, 22, 36), (13, 74, 81), fruit, d+3*height+noise(3))

    # Forest ridges and bands of fog in the valleys.
    trees = noise(14)*2.6 + noise(3)*1.9 + noise(1)*.75
    hills = _mix((251, 201, 137), (86, 136, 119), d/155)
    for i, ink in enumerate([(109, 149, 117), (49, 116, 105), (15, 80, 86), (9, 49, 60)]):
        z = d - 103*i + i*32*np.sin(x/238+i*3.7) + trees + i*2*noise(64)
        shade = (.96 + .06*trees + .11*noise(35))[..., None]
        ridge = _mix(ink*shade, (249, 221, 174), z/174+.12*noise(95, 21))
        hills = _mix(hills, ridge, z+.5)
    yield plate((228, 115, 103), (255, 215, 155), hills, d+trees+.8)

    # Aerated turquoise water with thin lines of foam on a breaking wave.
    turbulence = noise(46, 25) + .5*noise(16, 13) + .25*noise(5) + .16*noise(2)
    water = _mix((5, 69, 103), (38, 209, 175), .9-d/390+.24*turbulence)
    threads = np.exp(-3.5*np.abs(turbulence+.42*np.sin(x/46+d/40)))
    foam = .36*threads + (1-d/85) + .35*turbulence + .19*noise(2)
    water = _mix(water, (244, 254, 237), np.maximum(threads*.62, foam*1.6))
    yield plate((12, 38, 81), (18, 107, 152), water, d+6*turbulence+2*noise(2))

    # Low sun, fractured reflections and a small boat beneath the horizon.
    ripples = noise(28, 3) + .52*noise(9, 1) + .58*noise(56, 10)
    sea = _mix((15, 43, 60), (45, 132, 137), .72+.17*ripples-d/560)
    shine = np.exp(-((x-297+42*ripples)/(85+.24*d).clip(55))**2)
    sea = _mix(sea, (255, 197, 101), shine*(1.05+.58*ripples))
    trail = np.exp(-((x-876+19*ripples)/54)**2) * (y>615) * np.exp(-np.abs(y-615)/62)
    sea = _mix(sea, (220, 106, 52), trail*np.maximum(0, ripples)*.61)
    pic = plate((237, 118, 94), (255, 223, 149), sea)
    pen = ImageDraw.Draw(pic)
    pen.ellipse((260, 334, 334, 408), fill="#fff2be")
    pen.polygon([(807,606), (946,606), (922,621), (824,621)], fill="#112e3a")
    pen.line((876,496,876,607), fill="#112e3a", width=3)
    pen.polygon([(870,511), (870,598), (810,598)], fill="#ffe0ad")
    pen.polygon([(881,523), (930,598), (881,598)], fill="#c8442a")
    yield pic


def make_demo(work: Path):
    """Create all inputs for a six-second demo without replacing existing inputs."""
    board = work / "storyboard.json"
    paths = [work / "frames_raw" / f"shot_{i:02}.png" for i in range(1, 5)]
    for path in [board, *paths]:
        if path.exists():
            raise FileExistsError(path)
    rows = [
        (0, 1.5, "LYCHEE", "MORNING DEW", "dew", "light"),
        (1.5, 2.75, "DAWULING", "ABOVE THE CLOUDS", "mist", "dark"),
        (2.75, 3.75, "SOUTH SEA", "RISING TIDE", "surf", "light"),
        (3.75, 6, "MAOMING", "FROM GROVE TO SEA", "sea", "dark"),
    ]
    shots = [dict(index=i, start=a, end=b, title=title, caption_en=sub, effect=fx,
                  text_color=ink, auto_align=False, is_finale=i == 4)
             for i, (a, b, title, sub, fx, ink) in enumerate(rows, 1)]
    jobs = [dict(name="sea", shots=[4], seconds=4, prompt=(
        "Locked camera. Keep the illustrated sunset and the convex horizon fixed. "
        "Gentle ripples catch golden light. The small sailboat rocks and glides to the right. "
        "Preserve the empty upper sky, no text, no cuts."))]
    paths[0].parent.mkdir(parents=True, exist_ok=True)
    for path, pic in zip(paths, _plates()):
        with path.open("xb") as stream:
            pic.save(stream, format="PNG")
    with board.open("x", encoding="utf-8") as stream:
        json.dump(dict(fps=24, shots=shots, jobs=jobs), stream, indent=2)
