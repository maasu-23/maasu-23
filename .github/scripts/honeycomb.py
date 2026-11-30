#!/usr/bin/env python3
# Renders the GitHub contribution calendar as an animated pixel-art honeycomb (light + dark SVG).
import argparse
import datetime as dt
import json
import math
import os
import re
import urllib.request
from pathlib import Path

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

R = 8.0
HEX_R = 6.9
HW = math.sqrt(3) * R
VS = 1.5 * R
GRID_X0 = 168.0
GRID_Y0 = 52.0
W, H = 1060, 184
P = 3
GROUND = 59
SPEED = 105.0
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

THEMES = {
    "light": {
        "bg": None,
        "cells": [("#f7f2e4", "#e4d9bd"), ("#ffeb8f", "#e8cf5f"), ("#ffd54a", "#e3b324"),
                  ("#f29e1b", "#d0820c"), ("#c26800", "#9a5200")],
        "gloss": 0.55,
        "glow": None,
        "label": "#7a5634",
        "wood": ("#5a3518", "#9a6233", "#c58c52"),
        "canopy": ("#1f4a23", "#2f6b32", "#48913f", "#6db552", "#93cf6a"),
        "bark": ("#4a2c14", "#6e4420", "#93602f"),
        "grass": ("#3f8a3a", "#5fae48"),
        "drop": ("#e8930c", "#fff1b8"),
        "hiveglow": 0.45,
        "glint": 0.5,
        "sky": "clouds",
    },
    "dark": {
        "bg": "#0d1117",
        "cells": [("#12171e", "#2b2e27"), ("#554e26", "#655c2c"), ("#9a7a22", "#b08c2c"),
                  ("#d9951f", "#eaa834"), ("#ff9a1f", "#ffc35a")],
        "gloss": 0.4,
        "glow": "#ffab2e",
        "label": "#c9a37c",
        "wood": ("#2a170a", "#6b4224", "#8f5d33"),
        "canopy": ("#0d1f11", "#1b3b20", "#2a5a2c", "#3e7837", "#5a9645"),
        "bark": ("#24150a", "#40271a", "#5c3a22"),
        "grass": ("#2a5a2c", "#3e7837"),
        "drop": ("#ffa726", "#fff3c4"),
        "hiveglow": 0.85,
        "glint": 0.35,
        "sky": "night",
    },
}

SUNFLOWER = ["..y.y..", ".yyYyy.", "yyBbByy", ".YbBbY.", "yyBbByy", ".yyYyy.", "..y.y.."]
DAISY = ["..w..", ".wcw.", "wcCcw", ".wcw.", "..s.."]
VIOLET = [".p.p.", "ppPpp", ".pYp.", "..p.."]
TULIP = ["r.r.r", "rrRrr", ".rrr."]
LAVENDER = [".p.", "pPp", ".P.", "pPp", ".p.", "pP.", ".p."]
FLOWER_PAL = {"y": "#ffd23f", "Y": "#f2a51a", "B": "#5a3417", "b": "#7a4a22", "w": "#f6f4ee", "s": "#cfcfc8",
              "c": "#ffd23f", "C": "#f2a51a", "p": "#a77be0", "P": "#6e44b0", "r": "#e84a5f", "R": "#b8304a"}
FLOWERS = [(DAISY, 2, 47), (LAVENDER, 8, 43), (SUNFLOWER, 13, 38), (TULIP, 22, 49), (VIOLET, 27, 45), (DAISY, 32, 50)]

BEE_WINGS_UP = ["...ww.ww....", "..wWWwWWw...", "...wwwww...."]
BEE_WINGS_DOWN = ["............", "............", "..wwwwwww...", ".wWWw.wWWw.."]
BEE_BODY = ["............", "............", "............", "...kkkkk.k..", "..kYYkYYkkk.",
            ".kYYYkYYkkek", "skYYYkYYkkkk", ".kOOOkOOkkk.", "..kkkkkkkk.."]
BEE_PAL = {"k": "#2b1d0e", "Y": "#ffcb3d", "O": "#e09a1c", "e": "#ffffff", "s": "#2b1d0e",
           "w": "#a9cbe6", "W": "#f4fbff"}
DROP = [".h.", "hHh", "hLh", ".h."]
CLOUD = ["...cc......", ".cccccc.cc.", "ccccccccccc", ".sssssssss."]

# bee bands: rows covered, start offset (s), flower indices to visit
BEES = [((2, 3), 0.0, (2, 4)), ((6,), 2.3, (0, 1)), ((0, 1), 4.6, (4, 5)), ((4, 5), 6.9, (1, 3))]


def n(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def hashf(a, b):
    return ((a * 73856093) ^ (b * 19349663)) % 1000 / 1000


def fetch_graphql(user, token):
    query = ("query($login:String!){user(login:$login){contributionsCollection{contributionCalendar"
             "{weeks{contributionDays{date contributionLevel}}}}}}")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "honeycomb"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    weeks = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [(d["date"], LEVELS[d["contributionLevel"]]) for w in weeks for d in w["contributionDays"]]


def fetch_public(user):
    req = urllib.request.Request(f"https://github.com/users/{user}/contributions", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode()
    days = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*?data-level="(\d)"', html)
    if not days:
        raise SystemExit("Could not parse the public contributions page")
    return [(d, int(level)) for d, level in days]


def build_cells(days):
    days = sorted(days)
    first = dt.date.fromisoformat(days[0][0])
    start = first - dt.timedelta(days=(first.weekday() + 1) % 7)
    cells = []
    for date, level in days:
        d = dt.date.fromisoformat(date)
        row = (d.weekday() + 1) % 7
        col = (d - start).days // 7
        cells.append({"date": d, "level": level, "col": col, "row": row,
                      "x": GRID_X0 + col * HW + (row % 2) * HW / 2, "y": GRID_Y0 + row * VS})
    return start, cells


class Pixels:
    def __init__(self, size, ox=0.0, oy=0.0):
        self.size, self.ox, self.oy, self.px = size, ox, oy, {}

    def put(self, ix, iy, color):
        self.px[(ix, iy)] = color

    def sprite(self, rows, ix, iy, pal):
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch in pal:
                    self.put(ix + i, iy + j, pal[ch])

    def svg(self):
        rows, by_color, s = {}, {}, self.size
        for (ix, iy), c in self.px.items():
            rows.setdefault(iy, []).append((ix, c))
        for iy, items in rows.items():
            items.sort()
            i = 0
            while i < len(items):
                j = i
                while j + 1 < len(items) and items[j + 1] == (items[j][0] + 1, items[i][1]):
                    j += 1
                w = (j - i + 1) * s
                by_color.setdefault(items[i][1], []).append(
                    f"M{n(self.ox + items[i][0] * s)},{n(self.oy + iy * s)}h{n(w)}v{n(s)}h{n(-w)}z")
                i = j + 1
        return "".join(f'<path fill="{c}" d="{"".join(d)}"/>' for c, d in by_color.items())


def flower_targets():
    return [((ix + len(rows[0]) / 2) * P, iy * P - 5) for rows, ix, iy in FLOWERS]


def draw_flowers(theme):
    pix = Pixels(P)
    stem, leaf = "#3c8f3c", "#5fb04a"
    for rows, ix, iy in FLOWERS:
        sx = ix + len(rows[0]) // 2
        for y in range(iy + len(rows), GROUND):
            pix.put(sx, y, stem)
        mid = (iy + len(rows) + GROUND) // 2
        pix.put(sx - 1, mid, leaf)
        pix.put(sx + 1, mid + 2, leaf)
        pix.sprite(rows, ix, iy, FLOWER_PAL)
    draw_grass(pix, range(0, 40), theme)
    return pix.svg()


def draw_grass(pix, xs, theme):
    for ix in xs:
        height = int(hashf(ix, 7) * 3)
        for k in range(height):
            pix.put(ix, GROUND - 1 - k, theme["grass"][k % 2])


def draw_tree(theme):
    pix = Pixels(P)
    dark_bark, bark, light_bark = theme["bark"]
    for iy in range(26, GROUND):
        flare = max(0, iy - (GROUND - 4))
        x0, x1 = 328 - flare, 333 + flare
        for ix in range(x0, x1 + 1):
            c = light_bark if ix == x0 else dark_bark if ix >= x1 - 1 else bark
            if hashf(ix, iy) < 0.12:
                c = dark_bark
            pix.put(ix, iy, c)
    for ix in range(310, 328):
        pix.put(ix, 31, bark)
        if ix > 316:
            pix.put(ix, 30, light_bark)

    outline, dark, mid, light, speck = theme["canopy"]
    circles = [(331, 16, 12), (319, 20, 8), (343, 21, 8), (325, 10, 8), (338, 9, 7)]

    def inside(x, y):
        return any((x - cx) ** 2 + (y - cy) ** 2 <= r * r for cx, cy, r in circles)

    for iy in range(0, 32):
        for ix in range(308, 356):
            if not inside(ix, iy):
                continue
            if not all(inside(ix + dx, iy + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                pix.put(ix, iy, outline)
                continue
            cx, cy, r = max(circles, key=lambda c: c[2] - math.hypot(ix - c[0], iy - c[1]))
            v = (-(ix - cx) * 0.6 - (iy - cy) * 0.8) / r + (0.08 if (ix + iy) % 2 else -0.08)
            c = light if v > 0.3 else mid if v > -0.25 else dark
            if c != dark and hashf(ix, iy) < 0.06:
                c = speck
            pix.put(ix, iy, c)

    hive_outline, base, hi, shade, band = "#7a4510", "#f0b030", "#ffd56b", "#c98a1e", "#b8741a"
    widths = [2, 4, 5, 6, 6, 7, 7, 7, 6, 6, 5, 3]
    for k, w in enumerate(widths):
        for ix in range(313 - w, 313 + w + 1):
            if ix in (313 - w, 313 + w) or k in (0, len(widths) - 1):
                c = hive_outline
            elif k in (3, 6, 9):
                c = band
            elif ix <= 313 - w + 1:
                c = hi
            elif ix >= 313 + w - 1:
                c = shade
            else:
                c = base
            pix.put(ix, 32 + k, c)
    for ix in (309, 310):
        for iy in (40, 41):
            pix.put(ix, iy, "#2a170a")
    draw_grass(pix, range(318, 346), theme)
    return pix.svg()


HIVE_DOOR = (930.0, 123.0)
HIVE_CENTER = (940.5, 114.0)


def draw_sky(theme):
    if theme["sky"] == "clouds":
        pix = Pixels(P)
        pal = {"c": "#e9f1f8", "s": "#d4e2ee"}
        pix.sprite(CLOUD, 3, 6, pal)
        pix.sprite(CLOUD, 20, 15, pal)
        return pix.svg(), ""
    moon = Pixels(P)
    for iy in range(4, 15):
        for ix in range(4, 15):
            if (ix - 9) ** 2 + (iy - 9) ** 2 <= 16 and (ix - 11) ** 2 + (iy - 8) ** 2 > 12:
                moon.put(ix, iy, "#d8c98a" if ix + iy > 19 else "#f4e7b0")
    stars = [(64, 12), (100, 58), (14, 74), (300, 9), (452, 13), (618, 8), (790, 12), (868, 7),
             (88, 96), (1040, 118), (1052, 152), (970, 160), (112, 20)]
    out = []
    for i, (x, y) in enumerate(stars):
        s = 1.5
        d = f"M{n(x)},{n(y - s)}h{n(s)}v{n(3 * s)}h{n(-s)}z M{n(x - s)},{n(y)}h{n(3 * s)}v{n(s)}h{n(-3 * s)}z"
        out.append(f'<path class="st" style="animation-duration:{2 + (i % 4) * 0.7:.1f}s;'
                   f'animation-delay:{-(i * 0.9) % 3:.1f}s" fill="#e6edf3" d="{d}"/>')
    return moon.svg(), "".join(out)


def fall_time(fall):
    return 0.3 + fall * 0.016


def quad(p0, p1, p2, t):
    u = 1 - t
    return (u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0], u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1])


def plan_bee(rows, start, f1, f2, cells):
    by = GRID_Y0 + rows[0] * VS - 9
    x_in = GRID_X0 - HW / 2 - 10
    x_out = GRID_X0 + 53 * HW + 6
    frames = [(0.0, *f1, 0, 1), (start, *f1, 0, 1)]
    t = start + 0.35
    frames.append((t, *f1, 1, 1))
    t += 0.4
    frames.append((t, f1[0] + 2, f1[1] - 2, 1, 1))
    t += 0.4
    frames.append((t, *f1, 1, 1))

    def curve(a, ctrl, b, dur, steps):
        nonlocal t
        for k in range(1, steps + 1):
            frames.append((t + dur * k / steps, *quad(a, ctrl, b, k / steps), 1, 1))
        t += dur

    curve(f1, ((f1[0] + f2[0]) / 2, min(f1[1], f2[1]) - 14), f2, 0.6, 6)
    t += 0.4
    frames.append((t, f2[0] - 2, f2[1] - 2, 1, 1))
    t += 0.4
    frames.append((t, *f2, 1, 1))
    curve(f2, ((f2[0] + x_in) / 2, min(by, f2[1]) - 25), (x_in, by), 1.0, 8)
    t_cross = t
    t += (x_out - x_in) / SPEED
    frames.append((t, x_out, by, 1, 1))
    curve((x_out, by), (HIVE_DOOR[0] + 4, by), HIVE_DOOR, 0.9, 8)
    arrive = t
    t += 0.18
    frames.append((t, *HIVE_DOOR, 0, 0.2))

    drops = []
    for c in cells:
        if c["level"] and c["row"] in rows:
            fall = c["y"] - (by + 4)
            tf = fall_time(fall)
            drops.append({"cell": c, "fall": round(fall, 2), "tf": tf,
                          "release": t_cross + (c["x"] - SPEED * tf - x_in) / SPEED})
    return frames, drops, arrive, t


def pct(t, total):
    return f"{100 * t / total:.3f}%"


def render(theme_name, start, cells):
    th = THEMES[theme_name]
    targets = flower_targets()
    plans = [plan_bee(rows, s, targets[a], targets[b], cells) for rows, s, (a, b) in BEES]
    total = max(p[3] for p in plans) + 1.2

    css = [f".l{i}{{fill:{f};stroke:{s}}}" for i, (f, s) in enumerate(th["cells"])]
    css.append("use{stroke-width:1;stroke-linejoin:round}")
    css.append(".bee{opacity:0}.bob{animation:bob .5s ease-in-out infinite alternate}"
               ".wa{animation:fl .14s linear infinite}.wb{animation:fl .14s linear infinite reverse}"
               "@keyframes fl{0%,49%{opacity:1}50%,100%{opacity:0}}"
               "@keyframes bob{from{transform:translateY(-1.2px)}to{transform:translateY(1.2px)}}"
               ".st{animation:tw 3s ease-in-out infinite alternate}@keyframes tw{from{opacity:.2}to{opacity:1}}")

    bees_svg = []
    for i, (frames, _, _, _) in enumerate(plans):
        kf = "".join(f"{pct(t, total)}{{transform:translate({n(x)}px,{n(y)}px) scale({s});opacity:{o}}}"
                     for t, x, y, o, s in frames)
        last = frames[-1]
        kf += f"100%{{transform:translate({n(last[1])}px,{n(last[2])}px) scale({last[4]});opacity:0}}"
        css.append(f"#b{i}{{animation:b{i} {total:.2f}s linear infinite}}@keyframes b{i}{{{kf}}}")
        wings_up = Pixels(1.4, -8.4, -6.3)
        wings_up.sprite(BEE_WINGS_UP, 0, 0, BEE_PAL)
        wings_down = Pixels(1.4, -8.4, -6.3)
        wings_down.sprite(BEE_WINGS_DOWN, 0, 0, BEE_PAL)
        body = Pixels(1.4, -8.4, -6.3)
        body.sprite(BEE_BODY, 0, 0, BEE_PAL)
        bees_svg.append(f'<g class="bee" id="b{i}"><g class="bob" style="animation-delay:-{i * 0.13:.2f}s">'
                        f'<g class="wb">{wings_down.svg()}</g>{body.svg()}<g class="wa">{wings_up.svg()}</g></g></g>')

    falls = sorted({d["fall"] for p in plans for d in p[1]})
    for k, fall in enumerate(falls):
        tf = fall_time(fall)
        land, end = pct(tf, total), pct(tf + 0.35, total)
        css.append(f".dx{k}{{animation:dx{k} {total:.2f}s linear infinite}}"
                   f"@keyframes dx{k}{{0%{{transform:translateX({n(-SPEED * tf)}px)}}{land},100%{{transform:translateX(0)}}}}"
                   f".dy{k}{{opacity:0;animation:dy{k} {total:.2f}s linear infinite}}"
                   f"@keyframes dy{k}{{0%{{transform:translateY({n(-fall)}px) scale(1,1);opacity:1;"
                   f"animation-timing-function:cubic-bezier(.5,0,1,1)}}"
                   f"{land}{{transform:translateY(0) scale(1,1);opacity:1;animation-timing-function:ease-out}}"
                   f"{end},100%{{transform:translateY(0) scale(1.9,.35);opacity:0}}}}")
    css.append(f".g{{opacity:0;animation:gl {total:.2f}s linear infinite}}"
               f"@keyframes gl{{0%{{opacity:0}}{pct(0.1, total)}{{opacity:{th['glint']}}}"
               f"{pct(0.9, total)},100%{{opacity:0}}}}")

    glow_kf = ["0%{opacity:0}"]
    for arrive in sorted(p[2] for p in plans):
        glow_kf += [f"{pct(arrive, total)}{{opacity:0}}", f"{pct(arrive + 0.2, total)}{{opacity:{th['hiveglow']}}}",
                    f"{pct(arrive + 1.1, total)}{{opacity:0}}"]
    glow_kf.append("100%{opacity:0}")
    css.append(f".hg{{opacity:0;animation:hg {total:.2f}s linear infinite}}@keyframes hg{{{''.join(glow_kf)}}}")
    css.append("@media (prefers-reduced-motion:reduce){*{animation:none!important}}")

    drop_pix = Pixels(2, -3, -8)
    drop_pix.sprite(DROP, 0, 0, {"h": th["drop"][0], "H": th["drop"][0], "L": th["drop"][1]})
    drop_svg = drop_pix.svg()
    drops_svg = []
    glints = []
    for p in plans:
        for d in p[1]:
            c, k, rel = d["cell"], falls.index(d["fall"]), d["release"]
            drops_svg.append(f'<g transform="translate({n(c["x"])},{n(c["y"])})">'
                             f'<g class="dx{k}" style="animation-delay:{rel:.3f}s">'
                             f'<g class="dy{k}" style="animation-delay:{rel:.3f}s">{drop_svg}</g></g></g>')
            glints.append(f'<use href="#h" class="g" x="{n(c["x"])}" y="{n(c["y"])}" '
                          f'style="animation-delay:{rel + d["tf"]:.3f}s"/>')

    hexes = "".join(f'<use href="#h" class="l{c["level"]}" x="{n(c["x"])}" y="{n(c["y"])}">'
                    f'<title>{c["date"].isoformat()}</title></use>' for c in cells)
    gloss = "".join(f'M{n(c["x"] - 3.6)},{n(c["y"] - 4)}h2.2v1.4h-2.2z' for c in cells if c["level"] >= 2)
    glow = ""
    if th["glow"]:
        glow = (f'<g filter="url(#blur)" fill="{th["glow"]}" opacity=".55">'
                + "".join(f'<use href="#h" x="{n(c["x"])}" y="{n(c["y"])}"/>' for c in cells if c["level"] >= 3)
                + "</g>")

    labels = []
    prev = None
    last_col = -10
    for col in range(0, max(c["col"] for c in cells) - 1):
        d = start + dt.timedelta(days=7 * col)
        if (prev is None and d.day <= 7) or (prev is not None and d.month != prev.month):
            if col - last_col >= 3:
                labels.append(f'<text x="{n(GRID_X0 + col * HW - HW / 2)}" y="37">{d.strftime("%b")}</text>')
                last_col = col
        prev = d
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        labels.append(f'<text x="128" y="{n(GRID_Y0 + row * VS + 3)}">{name}</text>')

    fx1, fy1 = 120, 20
    fx2, fy2 = GRID_X0 + 53 * HW + 12, GRID_Y0 + 6 * VS + R + 12
    outer, wood, hi = th["wood"]
    frame = (f'<rect x="{fx1}" y="{fy1}" width="{n(fx2 - fx1)}" height="{n(fy2 - fy1)}" rx="3" fill="none" '
             f'stroke="{outer}" stroke-width="7"/>'
             f'<rect x="{fx1}" y="{fy1}" width="{n(fx2 - fx1)}" height="{n(fy2 - fy1)}" rx="3" fill="none" '
             f'stroke="{wood}" stroke-width="4"/>'
             f'<rect x="{fx1 - 1}" y="{fy1 - 1}" width="{n(fx2 - fx1 + 2)}" height="{n(fy2 - fy1 + 2)}" rx="3" '
             f'fill="none" stroke="{hi}" stroke-width="1" opacity=".7"/>'
             + "".join(f'<rect x="{n(x - 2.5)}" y="{n(y - 2.5)}" width="5" height="5" fill="{outer}"/>'
                       for x in (fx1, fx2) for y in (fy1, fy2)))

    sky_pixels, stars = draw_sky(th)
    bg = f'<rect width="{W}" height="{H}" rx="6" fill="{th["bg"]}"/>' if th["bg"] else ""
    hx = n(HEX_R * math.sqrt(3) / 2)
    hy = n(HEX_R / 2)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
        f"<title>Contribution honeycomb</title><style>{''.join(css)}</style>"
        f'<defs><path id="h" d="M0,{n(-HEX_R)}L{hx},-{hy}L{hx},{hy}L0,{n(HEX_R)}L-{hx},{hy}L-{hx},-{hy}Z"/>'
        f'<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4"/></filter>'
        f'<radialGradient id="hglow"><stop offset="0" stop-color="#ffcc4d" stop-opacity=".9"/>'
        f'<stop offset="1" stop-color="#ffcc4d" stop-opacity="0"/></radialGradient></defs>'
        f"{bg}"
        f'<g shape-rendering="crispEdges">{sky_pixels}{stars}{draw_flowers(th)}</g>'
        f"{frame}"
        f'<g font-family="{FONT}" font-size="8" font-weight="600" fill="{th["label"]}">{"".join(labels)}</g>'
        f"{glow}<g>{hexes}</g>"
        f'<path fill="#fff" opacity="{th["gloss"]}" d="{gloss}"/>'
        f'<g fill="#fff3c4">{"".join(glints)}</g>'
        f'<g shape-rendering="crispEdges">{"".join(drops_svg)}{"".join(bees_svg)}</g>'
        f'<circle class="hg" cx="{n(HIVE_CENTER[0])}" cy="{n(HIVE_CENTER[1])}" r="34" fill="url(#hglow)"/>'
        f'<g shape-rendering="crispEdges">{draw_tree(th)}</g>'
        "</svg>"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True)
    ap.add_argument("--out-dir", default="dist")
    ap.add_argument("--source", choices=["auto", "graphql", "public"], default="auto")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if args.source == "graphql" or (args.source == "auto" and token):
        days = fetch_graphql(args.user, token)
    else:
        days = fetch_public(args.user)

    start, cells = build_cells(days)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "honeycomb.svg").write_text(render("light", start, cells))
    (out / "honeycomb-dark.svg").write_text(render("dark", start, cells))
    print(f"Wrote {out}/honeycomb.svg and {out}/honeycomb-dark.svg ({sum(1 for c in cells if c['level'])} honey days)")


if __name__ == "__main__":
    main()
