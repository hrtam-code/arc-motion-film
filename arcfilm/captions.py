"""Curved bilingual captions. See THIRD_PARTY_NOTICES."""
from functools import lru_cache
import math
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


def _stamp(canvas, text, face, y, tracking, dot_pad, offset):
    """Place each glyph tangent to the same parabola, at 3× design size."""
    ref = face.getbbox("国H")
    height = max(12, ref[3] - ref[1])
    mid = (ref[1] + ref[3]) / 2
    boxes = [face.getbbox(c) for c in text]
    spacing = {" ": height * .36, "·": height * .34 + 2 * dot_pad}
    widths = [spacing.get(c, max(6, b[2] - b[0])) for c, b in zip(text, boxes)]
    length = sum(widths) + tracking * (len(text) - 1)
    if length + 2 * abs(offset) > canvas.width - 40:
        raise ValueError(f"Caption too wide. Shorten this line: {text}")
    cursor = offset - length / 2
    curvature = .000175 / 3
    for c, width, box in zip(text, widths, boxes):
        dx = cursor + width / 2
        cursor += width + tracking
        x, cy = canvas.width / 2 + dx, y + curvature * dx * dx
        if c == " ":
            continue
        if c == "·":
            r = max(2, round(height * .11))
            x, cy = round(x), round(cy)
            ImageDraw.Draw(canvas).ellipse((x-r, cy-r, x+r, cy+r), fill=255)
            continue
        pad = int(height * .45)
        glyph = Image.new("L", (width + 2 * pad, int(height * 1.9)))
        pos = pad - box[0], round(glyph.height / 2 - mid)
        ImageDraw.Draw(glyph).text(pos, c, font=face, fill=255)
        angle = -math.degrees(math.atan(2 * curvature * dx))
        glyph = glyph.rotate(angle, Image.Resampling.BICUBIC, expand=True)
        px, py = round(x - glyph.width / 2), round(cy - glyph.height / 2)
        prev = canvas.crop((px, py, px + glyph.width, py + glyph.height))
        canvas.paste(ImageChops.lighter(prev, glyph), (px, py))


@lru_cache(maxsize=4)
def _masks(cn, en, font, split):
    # Preserve the 1080p design grid. Only resize alpha masks, never the footage.
    def line(text, size, y, tracking, pad):
        canvas = Image.new("L", (1520 * 3, 260 * 3))
        if text:
            face = ImageFont.truetype(font, round(size * 3))
            parts = text.split("·", 1) if split else [text]
            for part, x in zip(parts, (-424, 424) if split else (0,)):
                _stamp(canvas, part.strip(), face, y * 3, tracking * 3, pad * 3, x * 3)
        mask = canvas.resize((1520, 260), Image.Resampling.LANCZOS)
        alpha = np.asarray(mask, dtype=np.float32) / 255
        return cv.resize(alpha, (1082, 185), interpolation=cv.INTER_LANCZOS4).clip(0, 1)

    primary = line(cn, 44, 75, 5.5 if split else 6.5, 10 if split else 14)
    secondary = line(en, 17.5, 115, 2.6 if split else 3, 6 if split else 8)
    halo = cv.GaussianBlur(np.minimum(primary + secondary, 1), (0, 0), 3.55)
    return primary, secondary, halo


@lru_cache(maxsize=4)
def _title(text, font, tracking, height):
    face = ImageFont.truetype(font, 320)
    boxes = [face.getbbox(c) for c in text]
    widths = [max(b[2] - b[0], 102 if c == " " else 0) for c, b in zip(text, boxes)]
    gap = round(320 * tracking)
    mask = Image.new("L", (sum(widths) + gap * (len(text) - 1) + 40, 440))
    draw = ImageDraw.Draw(mask)
    x = 20
    for c, width, b in zip(text, widths, boxes):
        draw.text((x - b[0], 40), c, font=face, fill=255)
        x += width + gap
    mask = mask.crop(mask.getbbox())
    w = min(570, max(12, round(height * mask.width / mask.height)))
    h = max(4, round(w * mask.height / mask.width))
    return mask.resize((w, h), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(.55))


def caption(image: Image.Image, shot: dict, k: int, count: int, font: Path,
            fps: int = 24) -> Image.Image:
    """Overlay one frame. k is zero-based within the shot. Fade to black separately."""
    cn = (shot.get("caption_cn") or shot.get("title") or "").strip()
    en = (shot.get("caption_en") or "").strip()
    if not (cn or en):
        return image
    if image.size != (1366, 768) or image.mode != "RGB":
        raise ValueError("Captions require a 1366 × 768 RGB frame")
    color = shot.get("text_color", "auto")
    if color == "auto":
        sky = image.crop((280, 200, 1086, 300)).convert("L")
        color = "light" if sky.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)) < 124 else "dark"
    light = color == "light"
    out = image.copy()
    if shot.get("is_finale"):
        # Give a short finale enough time to show the title, even at one frame.
        end = min(32 * fps / 24, count - 1)
        t = min(1., max(0., (k / end - .21) / .79)) if end else 1.
        opacity = t * t * (3 - 2 * t)
        for text, tracking, height, cy, ink, amount in (
            (cn, .20, 61, 234, (.980, .968, .940) if light else (.085, .082, .08), .93),
            (en, .28, 14, 286, (.937, .922, .878) if light else (.175, .17, .165), .90),
        ):
            if not text or not opacity:
                continue
            mask = _title(text, str(font), tracking, height)
            x, y = round(683 - mask.width / 2), round(cy - mask.height / 2)
            patch = np.asarray(out.crop((x, y, x + mask.width, y + mask.height)), dtype=np.float32) / 255
            alpha = np.asarray(mask, dtype=np.float32)[:, :, None] / 255 * (opacity * amount)
            patch = patch * (1 - alpha) + np.float32(ink) * alpha
            out.paste(Image.fromarray(np.rint(patch * 255).astype("uint8")), (x, y))
        return out

    split = bool(shot.get("split_spire"))
    a, b, halo = _masks(cn, en, str(font), split)
    opacity = float(shot.get("caption_opacity", .93 if light else .89))
    if not 0 <= opacity <= 1:
        raise ValueError("caption_opacity must be between 0 and 1")
    if count >= .75 * fps:
        opacity *= min(1., min(k + 1, count - k) * 24 / (2.5 * fps))
    x, y = 142, round((244 if split else 275) * 768 / 1080)
    h, w = a.shape
    patch = np.array(image.crop((x, y, x + w, y + h)), dtype=np.float32)
    for mask, ink, amount in (
        (halo, (5, 6, 10) if light else (247, 245, 240), .58 if light else .45),
        (b, (239, 235, 224) if light else (34, 37, 41), .96),
        (a, (250, 247, 240) if light else (18, 20, 23), 1.),
    ):
        patch += (np.float32(ink) - patch) * (mask * opacity * amount)[:, :, None]
    out.paste(Image.fromarray(np.rint(patch).astype("uint8")), (x, y))
    return out
