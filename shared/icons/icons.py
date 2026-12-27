"""Draws the icons of the three apps: python icons.py [folder for a picture of all sizes]

One black tile, one figure of dust, one spot in the one colour. Large icons are made of grains like
the headings in the apps. In small ones grains would only be noise, so there the same figure is
drawn with plain strokes that sit on the points of the screen.
"""
import io
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
GROUND, INK, ACCENT = (5, 6, 7), (244, 245, 248), (0, 255, 238)
FINE = 4  # so many points for each point of the finished picture


def ring(x, y, r, n=240, start=0.0, part=1.0):
    angles = start + np.linspace(0, 2 * math.pi * part, n)
    return np.stack([x + r * np.cos(angles), y + r * np.sin(angles)], 1)


def line(*points):
    return np.array(points, float)


# The figures, on a square from 0 to 1. Each stroke: its way, how wide it is, whether it is in the
# colour, and how bright. `small` leaves out what a small icon has no room for.

def rows(small):
    """Rows of a table, and one of them has changed."""
    if small:
        return [(line((0.22, y), (0.76, y)), 0.105, False, 1) for y in (0.29, 0.71)] + [(line((0.34, 0.5), (0.88, 0.5)), 0.105, True, 1)]
    cells = {0.262: ((0.17, 0.31), (0.415, 0.565), (0.64, 0.76)), 0.42: ((0.17, 0.355), (0.415, 0.52), (0.64, 0.79)), 0.738: ((0.17, 0.28), (0.415, 0.59), (0.64, 0.73))}
    out = [(line((a, y), (b, y)), 0.052, False, 1) for y, all_ in cells.items() for a, b in all_]
    return out + [(line((a, 0.579), (b, 0.579)), 0.052, True, 1) for a, b in ((0.25, 0.40), (0.495, 0.615), (0.72, 0.85))]


def curve(small):
    """A cubic through the crossing of the axes, and its root."""
    x = np.linspace(-1, 1, 400)
    y = 2.05 * x ** 3 - 1.05 * x
    way = np.stack([0.5 + x * 0.335, 0.5 - y * 0.335], 1)
    if small:
        return [(way, 0.10, False, 1), (ring(0.5, 0.5, 0.055), 0.115, True, 1)]
    return [
        (line((0.13, 0.5), (0.87, 0.5)), 0.010, False, 0.42), (line((0.5, 0.13), (0.5, 0.87)), 0.010, False, 0.42),
        (way, 0.040, False, 1), (ring(0.5, 0.5, 0.066), 0.036, True, 1),
    ]


def star(small):
    """The star of the calculator, and around it a whole that is divided into three shares."""
    r, thick, gap = (0.30, 0.155, 0.215) if small else (0.365, 0.026, 0.075)
    shares, at = [], -0.25
    for part in (1 / 2, 1 / 3, 1 / 6):
        free = gap / r / (2 * math.pi)
        shares.append((ring(0.5, 0.5, r, 200, (at + free / 2) * 2 * math.pi, part - free), thick, part < 0.2, 1))
        at += part
    if small:
        return shares
    corner = ring(0.5, 0.5, 0.288, 11, -math.pi / 2)
    return shares + [(line(corner[i], corner[(i + 4) % 10]), 0.021, False, 1) for i in range(10)]


ICONS = {"query-visualizer": rows, "mathlab-gui": curve, "inheritance-calculator": star}


def along(way, n, random):
    """Places spread evenly along a way, and the direction across it."""
    steps = np.diff(way, axis=0)
    long = np.hypot(*steps.T)
    far = np.concatenate([[0], np.cumsum(long)])
    at = (np.arange(n) + random.random(n)) / n * far[-1]
    i = np.clip(np.searchsorted(far, at, "right") - 1, 0, len(long) - 1)
    part = (at - far[i]) / np.maximum(long[i], 1e-9)
    across = np.stack([-steps[i, 1], steps[i, 0]], 1) / np.maximum(long[i], 1e-9)[:, None]
    return way[i] + steps[i] * part[:, None], across, far[-1]


def dust(strokes, size):
    """Two layers of light, for the ink and for the colour."""
    random = np.random.default_rng(5)
    wide = size * FINE
    layers = np.zeros((2, wide, wide))
    for way, thick, lit, bright in strokes:
        long = float(np.hypot(*np.diff(way, axis=0).T).sum())
        n = int(long * 5200 * (0.35 + thick * 26) * (size / 256) ** 1.1)
        at, across, _ = along(way, n, random)
        off = random.beta(2.1, 2.1, n) - 0.5
        loose = random.random(n) < 0.05  # a few grains have come off
        off = np.where(loose, off * 2.6, off)
        if len(way) == 2 and thick > 0.04:  # round ends
            end = np.minimum(np.hypot(*(at - way[0]).T), np.hypot(*(at - way[1]).T)) / (thick / 2)
            off = off * np.sqrt(np.clip(1 - np.clip(1 - end, 0, 1) ** 2, 0.02, 1))
        at = at + across * (off * thick)[:, None] + random.normal(0, 0.0016, (n, 2))
        grain = (0.0022 + 0.0024 * random.random(n) ** 2) * wide * (256 / size) ** 0.45
        light = bright * (0.42 + 0.58 * random.random(n)) * np.where(loose, 0.5, 1)
        x, y = at[:, 0] * wide, at[:, 1] * wide
        reach = int(math.ceil(grain.max())) + 1
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                px, py = np.floor(x) + dx, np.floor(y) + dy
                cover = np.clip(grain + 0.5 - np.hypot(px + 0.5 - x, py + 0.5 - y), 0, 1) * light
                ok = (cover > 0) & (px >= 0) & (py >= 0) & (px < wide) & (py < wide)
                np.maximum.at(layers[int(lit)], (py[ok].astype(int), px[ok].astype(int)), cover[ok])
    return layers


def plain(strokes, size):
    """The same with full strokes, for small sizes."""
    fine = 16
    wide = size * fine
    ys, xs = np.mgrid[0:wide, 0:wide] + 0.5
    layers = np.zeros((2, wide, wide))
    snap = lambda v, t: (round(v * size - t * size / 2) + t * size / 2) / size  # noqa: E731
    for way, thick, lit, bright in strokes:
        t = max(1, round(thick * size * 2) / 2) / size
        way = way.copy()
        if len(way) == 2 and way[0][1] == way[1][1]:  # a level stroke lies exactly on whole points
            t = max(1, round(thick * size)) / size
            way[:, 1] = snap(way[0][1], t)
        step = max(1, len(way) // 60)
        way = np.concatenate([way[:-1:step], way[-1:]])
        near = np.full((wide, wide), np.inf)
        for a, b in zip(way[:-1] * wide, way[1:] * wide):
            d = b - a
            k = np.clip(((xs - a[0]) * d[0] + (ys - a[1]) * d[1]) / max(d @ d, 1e-9), 0, 1)
            near = np.minimum(near, np.hypot(xs - a[0] - k * d[0], ys - a[1] - k * d[1]))
        cover = np.clip(t * wide / 2 + 0.5 - near, 0, 1) * bright
        if lit:
            layers[0] *= 1 - np.clip(t * wide / 2 + 0.055 * wide + 0.5 - near, 0, 1)  # a little room around it
        layers[int(lit)] = np.maximum(layers[int(lit)], cover)
    return layers


def tile(size, fine):
    """How much of each point belongs to the tile, and the thin edge that keeps it apart from black."""
    wide = size * fine
    ys, xs = np.mgrid[0:wide, 0:wide] + 0.5
    r = 0.225 * wide
    out = np.hypot(np.maximum(np.abs(xs - wide / 2) - (wide / 2 - r), 0), np.maximum(np.abs(ys - wide / 2) - (wide / 2 - r), 0)) - r
    edge = max(1.0, size / 170) * fine
    return np.clip(0.5 - out, 0, 1), np.clip(out + edge + 0.5, 0, 1) * np.clip(0.5 - out, 0, 1)


def draw(figure, size):
    drawn = size < 64
    layers = plain(figure(size < 40), size) if drawn else dust(figure(False), size)
    fine = 16 if drawn else FINE
    inside, edge = tile(size, fine)
    picture = np.empty((size * fine, size * fine, 4))
    colour = np.array(GROUND, float) + edge[..., None] * 34
    colour += (np.array(INK) - colour) * layers[0][..., None]
    colour += (np.array(ACCENT) - colour) * layers[1][..., None]
    picture[..., :3] = colour * inside[..., None]
    picture[..., 3] = inside * 255
    mean = picture.reshape(size, fine, size, fine, 4).mean((1, 3))
    solid = np.maximum(mean[..., 3:] / 255, 1e-6)
    mean[..., :3] = mean[..., :3] / solid
    return Image.fromarray(np.clip(mean + 0.5, 0, 255).astype("uint8"), "RGBA")


def ico(pictures):
    """Small ones as plain points, as old parts of Windows want them, and large ones as PNG."""
    heads, bodies, at = b"", b"", 6 + 16 * len(pictures)
    for one in pictures:
        size = one.width
        if size >= 64:
            held = io.BytesIO()
            one.save(held, "PNG", optimize=True)
            body = held.getvalue()
        else:
            red, green, blue, alpha = one.transpose(Image.Transpose.FLIP_TOP_BOTTOM).split()
            body = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
            body += Image.merge("RGBA", (blue, green, red, alpha)).tobytes() + bytes(((size + 31) // 32) * 4 * size)
        heads += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(body), at + len(bodies))
        bodies += body
    return struct.pack("<HHH", 0, 1, len(pictures)) + heads + bodies


def main():
    show = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    all_ = {}
    for app, figure in ICONS.items():
        all_[app] = pictures = [draw(figure, size) for size in SIZES]
        if (HERE.parents[1] / app).is_dir():  # a repository on GitHub holds only one of them
            (HERE.parents[1] / app / "icon.ico").write_bytes(ico(pictures))
            pictures[-1].save(HERE.parents[1] / app / "icon.png", optimize=True)
    if show:
        sheet = Image.new("RGB", (1180, 900), (32, 32, 32))
        for row, pictures in enumerate(all_.values()):
            x = 20
            for one in reversed(pictures):
                sheet.paste(one, (x, 20 + row * 290), one)
                x += one.width + 14
            light = Image.new("RGB", (330, 60), (238, 240, 243))
            x = 14
            for one in pictures[:6]:
                light.paste(one, (x, (60 - one.height) // 2), one)
                x += one.width + 14
            sheet.paste(light, (820, 200 + row * 290))
        sheet.save(show / "icons.png")


if __name__ == "__main__":
    main()
