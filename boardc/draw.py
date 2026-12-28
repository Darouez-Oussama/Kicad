"""Pictures for people: placement with its connections, copper heat maps."""
import math

from PIL import Image, ImageDraw, ImageFont

from .place import pad_xy, turn, world_rects

INK = {"bg": (250, 250, 247), "board": (255, 255, 255), "edge": (40, 44, 52), "part": (226, 232, 240), "line": (100, 116, 139),
       "pad": (180, 140, 60), "text": (30, 41, 59)}
KIND = {"signal": (37, 99, 235), "clock": (190, 24, 93), "switch": (220, 38, 38), "analog": (5, 150, 105), "power": (217, 119, 6), "ground": (148, 163, 184)}


def font(px):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


def pad_corners(p, q):
    out = []
    a = math.radians(q.angle)
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x, y = sx * q.w / 2, sy * q.h / 2
        x, y = x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)
        x, y = turn(q.x + x, q.y + y, p.rot)
        out.append((p.x + x, p.y + y))
    return out


def tree(points):
    """Minimum spanning tree over points, as index pairs."""
    left, out = set(range(1, len(points))), []
    dist = {i: (math.dist(points[0], points[i]), 0) for i in left}
    while left:
        i = min(left, key=lambda k: dist[k][0])
        out.append((dist[i][1], i))
        left.remove(i)
        for k in left:
            d = math.dist(points[i], points[k])
            if d < dist[k][0]:
                dist[k] = (d, i)
    return out


def connections(board, quiet=("ground",)):
    """(net, (x0, y0), (x1, y1)) for every connection still to be made."""
    for n in board.nets.values():
        if n.kind in quiet:
            continue
        pts = [min(pad_xy(p, num), key=lambda q: 0) for p, num in board.on(n.name)]
        if len(pts) > 1 and not (n.kind == "power" and len(pts) > 6 and len(board.layers) > 2):
            for i, j in tree(pts):
                yield n, pts[i], pts[j]


def placement(board, path, scale=14, title=""):
    W, H = board.size
    m = 6
    im = Image.new("RGB", (int((W + 2 * m) * scale), int((H + 2 * m) * scale)), INK["bg"])
    d = ImageDraw.Draw(im, "RGBA")
    t = lambda x, y: ((x + m) * scale, (y + m) * scale)
    d.rectangle([t(0, 0), t(W, H)], fill=INK["board"], outline=INK["edge"], width=3)
    small, big = font(int(scale * .95)), font(int(scale * 1.6))
    for p in board.parts.values():
        for r in world_rects(p):
            d.rectangle([t(r[0], r[1]), t(r[2], r[3])], fill=INK["part"] + (255,), outline=INK["line"])
        for q in p.fp.pads:
            d.polygon([t(*c) for c in pad_corners(p, q)], fill=INK["pad"])
    for n, a, z in connections(board):
        d.line([t(*a), t(*z)], fill=KIND[n.kind] + (190,), width=3 if n.kind in ("power", "switch") else 2)
    for p in board.parts.values():
        r = world_rects(p)[0]
        name = p.ref if min(r[2] - r[0], r[3] - r[1]) < 6 else f"{p.ref}\n{p.value[:16]}"
        d.multiline_text(t((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), name, fill=INK["text"], font=small if "\n" not in name else big, anchor="mm", align="center",
                         stroke_width=2, stroke_fill=(255, 255, 255))
    if title:
        d.text((m * scale, scale), title, fill=INK["text"], font=big)
    im.save(path)


def copper(board, path, box=None, scale=14, names=True, marks=()):
    """Both copper layers with pads, for looking at a corner of the board."""
    r = board.routing
    x0, y0, x1, y1 = box or (0, 0, *board.size)
    im = Image.new("RGB", (int((x1 - x0) * scale), int((y1 - y0) * scale)), (18, 22, 30))
    d = ImageDraw.Draw(im, "RGBA")
    t = lambda x, y: ((x - x0) * scale, (y - y0) * scale)
    side = {"B.Cu": (70, 130, 240, 200), "In2.Cu": (240, 200, 60, 200), "F.Cu": (220, 70, 60, 215)}
    for layer in ("B.Cu", "In2.Cu", "F.Cu"):
        for s in r["tracks"]:
            if s.layer == layer:
                w = max(1, int(s.w * scale))
                d.line([t(s.x0, s.y0), t(s.x1, s.y1)], fill=side[layer], width=w)
                for c in ((s.x0, s.y0), (s.x1, s.y1)):
                    cx, cy = t(*c)
                    d.ellipse([cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], fill=side[layer])
        if layer == "B.Cu":
            for p in board.parts.values():
                for q in p.fp.pads:
                    d.polygon([t(*c) for c in pad_corners(p, q)], fill=(214, 170, 80, 255) if q.kind == "smd" else (120, 200, 120, 255))
    for v in r["vias"]:
        cx, cy = t(v.x, v.y)
        a, b = v.d / 2 * scale, v.drill / 2 * scale
        d.ellipse([cx - a, cy - a, cx + a, cy + a], fill=(235, 235, 235, 255) if v.net == "GND" else (250, 200, 90, 255))
        d.ellipse([cx - b, cy - b, cx + b, cy + b], fill=(18, 22, 30, 255))
    for x, y in marks:
        cx, cy = t(x, y)
        d.ellipse([cx - scale * .9, cy - scale * .9, cx + scale * .9, cy + scale * .9], outline=(255, 255, 0, 255), width=max(2, int(scale / 8)))
    if names:
        f = font(max(9, int(scale * .32)))
        for p in board.parts.values():
            for q in p.fp.pads:
                net = p.pins.get(q.number)
                if net and scale >= 30:
                    x, y = turn(q.x, q.y, p.rot)
                    d.text(t(x + p.x, y + p.y), net.replace("ETH_", "")[-9:], fill=(0, 0, 0), font=f, anchor="mm")
            bx = world_rects(p)[0]
            d.text(t((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2), p.ref, fill=(255, 255, 255), font=font(int(scale * .55)), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
    im.save(path)
