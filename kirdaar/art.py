"""Pictures for books readers add: a kit of drawn parts, put together from a list of choices.

Sarvam 105B only chooses (see `choose` in kirdaar/own.py). Everything drawn is here, so a
strange answer can at worst give a plain picture, never a broken or unsafe one.
"""
import math
import random

W, H = 480, 640
LOOKS = {  # sky top, sky bottom, sun or moon, far, middle, rock, nearest, accent
    "moonlit": ("#1D2B4A", "#54639A", "#F5E6B8", "#5C6B98", "#414F7D", "#2B375E", "#151D38", "#F2B84B"),
    "golden": ("#E39A3B", "#F6D58B", "#FFF0C4", "#DDAA58", "#B97C34", "#7E5426", "#3A2915", "#C4472B"),
    "sea": ("#7FC1D2", "#E9F1DC", "#FFF6D8", "#6FAFC0", "#3F879E", "#2B5F77", "#173B4E", "#F2784B"),
    "forest": ("#B5D3A0", "#F2EFC9", "#FBE9A0", "#8DB58A", "#5C8E6B", "#3B6A52", "#1E3F33", "#E2683C"),
    "rose": ("#EE9C9B", "#FBE0C6", "#FFF1DA", "#D98B94", "#B3637A", "#7D3F5E", "#45233F", "#F2B84B"),
    "storm": ("#566273", "#B9BDB4", "#E8E6D6", "#7E8B94", "#5B6A75", "#3E4B57", "#222C36", "#E0A03A"),
}
SCENE = {
    "look": list(LOOKS), "ground": ["hills", "mountains", "sea", "river", "city", "village", "desert", "forest"],
    "landmark": ["none", "house", "castle", "palace", "church", "temple", "mosque", "lighthouse", "hut", "ship", "tower", "tent"],
    "weather": ["clear", "clouds", "rain", "snow"], "life": ["none", "walker", "two people", "boat", "birds", "bats", "lamp"],
}
PERSON = {
    "age": ["child", "young", "middle", "old"], "skin": ["light", "tan", "brown", "dark"],
    "hair": ["short", "long", "bun", "curly", "bald", "braid"], "hair_colour": ["black", "brown", "red", "fair", "grey", "white"],
    "beard": ["none", "moustache", "short", "long"], "head": ["none", "top hat", "cap", "turban", "scarf", "bonnet", "crown", "topi"],
    "clothes": ["coat", "shirt", "dress", "sari", "kurta", "robe", "uniform"],
    "colour": ["red", "orange", "yellow", "green", "teal", "blue", "purple", "brown", "black", "white"],
    "thing": ["none", "glasses", "flower", "pencil", "cross", "bindi", "earrings", "necklace"],
}
SKIN = {"light": ("#EDC8A0", "#CC966C"), "tan": ("#DDAA7C", "#B67E53"), "brown": ("#B67B4F", "#8E5936"), "dark": ("#875334", "#633A24")}
HAIR = {"black": ("#2E2426", "#1B1517"), "brown": ("#5B3820", "#3D2413"), "red": ("#A34E27", "#7A3518"), "fair": ("#D9AE5F", "#B48640"),
        "grey": ("#A7A39B", "#827E77"), "white": ("#EEEAE0", "#CBC6BA")}
CLOTH = {"red": ("#B5402C", "#8A2D1E"), "orange": ("#D9792F", "#AF5B1E"), "yellow": ("#DDAE42", "#B4882B"), "green": ("#5F7F4C", "#456037"),
         "teal": ("#3F716C", "#2C5450"), "blue": ("#3F5E8C", "#2C4469"), "purple": ("#74508C", "#563868"), "brown": ("#6E4D2C", "#4F351C"),
         "black": ("#2F3236", "#1E2023"), "white": ("#EDE6D2", "#CDC4AA")}


def tidy(choice: dict, options: dict) -> dict:
    """Only known options; the first one stands in for anything else."""
    return {k: choice.get(k) if isinstance(choice, dict) and choice.get(k) in o else o[0] for k, o in options.items()}


def path(d, fill, extra=""):
    return f'<path d="{d}" fill="{fill}"{" " + extra if extra else ""}/>'


def layer(name, *parts):
    return f'<g class="{name}">' + "".join(parts) + "</g>"


def ridge(r, base, height, peaks=(), rough=.6):
    waves = [(r.uniform(.004, .026), r.uniform(0, 6.3), r.uniform(.3, 1)) for _ in range(5)]
    total, points = sum(a for *_, a in waves), []
    for x in range(-40, W + 46, 6):
        y = sum(a * math.sin(f * x + p) for f, p, a in waves) / total * height + r.uniform(-rough, rough)
        y += sum(h * max(0, 1 - abs(x - px) / w) ** 1.25 for px, h, w in peaks)
        points.append(f"{x} {base - y:.1f}")
    return "M" + " L".join(points) + f" L{W + 60} {H + 60} L-60 {H + 60}Z"


def _tree(x, y, h, fill, r, round_=False):
    if round_:
        return (path(f"M{x - 2} {y} h4 l-1 {-h * .5:.0f} h-2Z", fill)
                + "".join(f'<ellipse cx="{x + dx * h:.0f}" cy="{y - h * dy:.0f}" rx="{h * s:.0f}" ry="{h * s * .85:.0f}" fill="{fill}"/>' for dx, dy, s in ((0, .72, .25), (-.15, .56, .2), (.16, .56, .2))))
    left, right = [], []
    for i in range(1, 7):
        w, yy = h * .19 * i / 6 * r.uniform(.85, 1.15), y - h + h * i / 6 * .94
        left += [f"{x - w:.1f} {yy:.1f}", f"{x - w * .5:.1f} {yy - h * .02:.1f}"]
        right += [f"{x + w:.1f} {yy:.1f}", f"{x + w * .5:.1f} {yy - h * .02:.1f}"]
    return path("M" + " L".join([f"{x} {y - h}", *right, f"{x + 2} {y}", f"{x - 2} {y}", *left[::-1]]) + "Z", fill)


def _landmark(kind, c, lit):
    """Stands with its foot at (0, 0), lit from the left."""
    dark, side, roof = c[6], c[5], c[7]
    win = lambda x, y, w=9, h=13, on=False: f'<path d="M{x} {y} v{-h * .6:.0f} q{w / 2} {-h * .7:.0f} {w} 0 v{h * .6:.0f}Z" fill="{lit if on else c[3]}"{" class=" + chr(34) + "lit" + chr(34) if on else ""}/>'
    box = lambda x, y, w, h: path(f"M{x} {y} h{w} v{-h} h{-w}Z", dark) + path(f"M{x + w * .68:.0f} {y} h{w * .32:.0f} v{-h} h{-w * .32:.0f}Z", side)
    onion = lambda x, y, s, f: path(f"M{x - s} {y} Q{x - s * 1.35:.0f} {y - s * .9:.0f} {x} {y - s * 2:.0f} Q{x + s * 1.35:.0f} {y - s * .9:.0f} {x + s} {y}Z", f)
    return {
        "house": lambda: box(-62, 4, 124, 78) + path("M-76 -72 L-44 -122 H48 L78 -72Z", roof) + path("M20 -72 L48 -122 L78 -72Z", side) + path("M-34 -108 v-38 h16 v38Z", dark)
        + win(-44, -34) + win(-14, -34, on=True) + win(16, -34) + path("M-12 4 v-24 h16 v24Z", c[3]),
        "hut": lambda: box(-42, 4, 84, 44) + path("M-60 -36 Q0 -120 60 -36 Q0 -48 -60 -36Z", roof) + win(-8, -8, 14, 22, True),
        "castle": lambda: box(-80, 4, 160, 70) + box(-92, 4, 34, 118) + box(56, 4, 34, 104) + box(-24, 4, 40, 156) + path("M-98 -112 L-75 -164 L-52 -112Z M50 -98 L73 -146 L96 -98Z M-32 -150 L-4 -214 L24 -150Z", roof)
        + win(-80, -78) + win(-10, -112, on=True) + win(68, -66),
        "palace": lambda: box(-96, 4, 192, 74) + box(-30, 4, 60, 104) + onion(0, -100, 30, roof) + onion(-78, -70, 16, roof) + onion(78, -70, 16, roof) + path("M-2 -160 h4 v-18 h-4Z", dark)
        + "".join(win(x, -28, 13, 24, x == -7) for x in (-84, -58, -7, 44, 70)),
        "church": lambda: box(-30, 4, 100, 66) + path("M-36 -60 L20 -104 L78 -60Z", roof) + box(-66, 4, 38, 118) + path("M-74 -112 L-47 -190 L-20 -112Z", roof) + path("M-49 -188 h4 v-22 h-4Z M-55 -204 h16 v4 h-16Z", dark)
        + win(-52, -78, 10, 18, True) + win(-10, -28) + win(16, -28) + win(42, -28),
        "temple": lambda: path("M-70 4 h140 l-8 -26 h-124Z", dark) + "".join(path(f"M{-52 + i * 9} {-20 - i * 24} h{104 - i * 18} l-7 -22 h{-(90 - i * 18)}Z", dark if i % 2 else side) for i in range(5)) + path("M-10 -138 Q0 -168 10 -138Z", roof)
        + path("M-1.500 -160 h3 v-32 h-3Z", dark) + path("M1 -192 L30 -184 L1 -174Z", roof) + win(-9, -2, 18, 34, True),
        "mosque": lambda: box(-64, 4, 128, 66) + onion(0, -62, 38, roof) + box(-98, 4, 20, 128) + box(78, 4, 20, 128) + onion(-88, -122, 12, roof) + onion(88, -122, 12, roof) + win(-9, -4, 18, 34, True) + win(-46, -14, 13, 24) + win(33, -14, 13, 24),
        "lighthouse": lambda: path("M-24 4 L-15 -140 H15 L24 4Z", "#F1E8D2") + path("M4 4 L4 -140 H15 L24 4Z", "#D3C6A6") + path("M-21 -44 L-19 -74 H19 L21 -44Z M-17 -104 L-15.500 -128 H15.500 L17 -104Z", roof) + path("M-19 -140 h38 v-7 h-38Z", dark)
        + f'<path class="lit" d="M-10 -147 h20 v-20 h-20Z" fill="{lit}"/>' + path("M-15 -167 L0 -186 L15 -167Z", dark),
        "tower": lambda: box(-26, 4, 52, 170) + "".join(path(f"M{x} -164 h11 v-14 h-11Z", dark) for x in (-28, -6, 17)) + win(-10, -118, 12, 20, True) + win(-10, -58, 12, 20),
        "ship": lambda: path("M-92 -10 Q-70 34 -30 34 H52 Q88 30 100 -22 Q60 -8 -92 -10Z", dark) + path("M-34 -12 v-140 h4 v140Z M34 -12 v-118 h4 v118Z", dark)
        + path("M-30 -146 Q26 -108 -30 -44Z M-36 -132 Q-80 -86 -36 -40Z", "#F3E9D0") + path("M38 -124 Q86 -88 38 -38Z", "#D9CBA8") + path("M-32 -152 l24 7 l-24 7Z", roof),
        "tent": lambda: path("M-84 4 L0 -96 L84 4Z", roof) + path("M12 -82 L0 -96 L84 4 H34Z", side) + path("M-14 4 L0 -60 L16 4Z", lit, 'class="lit"') + path("M-1.500 -94 h3 v-24 h-3Z M1 -118 l20 6 l-20 7Z", dark),
    }.get(kind, lambda: "")()


def scene(choice: dict, seed: str = "") -> str:
    """A book's picture: 480 by 640, in the layers the page moves."""
    s = tidy(choice, SCENE)
    c, r = LOOKS[s["look"]], random.Random(seed or str(s))
    top, bottom, orb, far, mid, rock, near, accent = c
    night, lit = s["look"] in ("moonlit", "storm"), "#FFD98A"
    tag, ox, oy = f"k{r.randrange(10**8)}", r.choice((150, 320)), r.choice((140, 176))
    lx = W - ox + r.randint(-24, 24)  # the landmark stands across from the sun
    wet = s["ground"] in ("sea", "river")
    foot = 440 if not wet else 446
    out = [f'<defs><linearGradient id="{tag}s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/><stop offset=".72" stop-color="{bottom}"/></linearGradient>'
           f'<radialGradient id="{tag}g"><stop offset=".45" stop-color="{orb}" stop-opacity=".5"/><stop offset="1" stop-color="{orb}" stop-opacity="0"/></radialGradient></defs>'
           f'<rect x="-40" y="-40" width="{W + 80}" height="{H + 80}" fill="url(#{tag}s)"/>']
    if night:
        out.append(layer("stars", *(f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(10, 230):.0f}" r="{r.choice((.8, 1, 1.4))}" fill="#F4EBD0" opacity=".75"/>' for _ in range(34))))
    out.append(layer("moon", f'<circle cx="{ox}" cy="{oy}" r="136" fill="url(#{tag}g)"/><circle cx="{ox}" cy="{oy}" r="66" fill="{accent if s["look"] == "storm" else orb}"/>'))
    if s["weather"] != "clear" or r.random() < .7:
        out.append(layer("clouds", *(f'<path d="M{x} {y} q{w * .12:.0f} -11 {w * .3:.0f} -7 q{w * .14:.0f} -12 {w * .34:.0f} -3 q{w * .2:.0f} -3 {w * .36:.0f} 9 q{-w * .3:.0f} 8 {-w * .55:.0f} 5 q{-w * .25:.0f} 5 {-w * .45:.0f} -4Z" fill="#FFF7E2" opacity="{o}"/>'
                                     for x, y, w, o in ((ox - 120, oy + 26, 210, .55), (r.randint(-10, 260), oy - 70, 170, .32), (260, oy + 74, 200, .3)))))
    high = [(70, 100, 120), (400, 120, 130)] if s["ground"] == "mountains" else []
    if s["ground"] in ("sea", "river"):
        out.append(layer("far", path(ridge(r, 432, 12, [(90, 34, 120), (420, 44, 110)]), far)))
    else:
        out.append(layer("far", path(ridge(r, 420, 24, high), far)))
        out.append(layer("mid", path(ridge(r, 462, 18, [(10, 60, 110), (470, 50, 100)] if high else []), mid)))
    if s["ground"] == "city":
        homes = []
        for x in range(-20, W + 20, 62):
            w, h = r.randint(50, 64), r.randint(70, 170)
            homes += [path(f"M{x} 466 v{-h} h{w} v{h}Z", mid if (x // 62) % 2 else rock), path(f"M{x - 3} {466 - h} l8 -13 h{w - 12} l9 13Z", near)]
            homes += [f'<path d="M{x + 9 + 15 * i} {466 - h + 20 + 24 * j} h7 v11 h-7Z" fill="{lit if r.random() < .16 else near}" opacity=".8"/>' for i in range((w - 12) // 15) for j in range((h - 20) // 24)]
        out.append(layer("mid", *homes))
    if s["ground"] == "village":
        out.append(layer("mid", *(f'<g transform="translate({x} {y}) scale({k})">' + path("M-26 0 v-26 h52 v26Z", rock) + path("M-34 -24 L0 -54 L34 -24Z", accent if i % 2 else near) + path("M-6 0 v-14 h12 v14Z", lit if i == 1 else near) + "</g>"
                                  for i, (x, y, k) in enumerate(((60, 462, .9), (130, 470, 1.05), (360, 466, .95), (432, 474, 1.1))) if abs(x - lx) > 70)))
    if wet:
        shine = "".join(f'<path d="M{r.uniform(-20, 420):.0f} {470 + i * 7} h{r.uniform(30, 120):.0f}" stroke="{(orb, near, bottom)[i % 3]}" stroke-width="{r.uniform(1.4, 3):.1f}" stroke-linecap="round" opacity="{r.uniform(.3, .7):.2f}"/>' for i in range(20))
        out.append(layer("water", path("M-40 452 H540 V700 H-40Z", mid), f'<g class="shimmer" fill="none">{shine}</g>'))
    if s["ground"] == "desert":
        out.append(layer("rock", path(ridge(r, 500, 26, [(120, 46, 190)], .1), rock), path(ridge(r, 540, 20, [(380, 40, 200)], .1), mid)))
    elif not wet:
        out.append(layer("rock", path(ridge(r, 508, 12, [(lx, 72, 210)], .3), rock)))
    if s["landmark"] != "none":
        y = foot if not wet else 470 if s["landmark"] == "ship" else 462
        base = path(f"M{lx - 130} 492 Q{lx - 90} 452 {lx} 452 Q{lx + 96} 452 {lx + 132} 492Z", rock) if wet and s["landmark"] != "ship" else ""
        out.append(layer("life" if s["landmark"] == "ship" else "rock", base, f'<g transform="translate({lx} {y})">{_landmark(s["landmark"], c, lit)}</g>'))
    man = lambda x, y, k=1: (f'<g transform="translate({x} {y}) scale({k})">' + path("M-7 0 L-6 -24 Q-6 -33 1 -34 Q8 -33 8 -24 L10 0 H5 L4 -8 H-1 L-2 0Z", near) + '<circle cx="1.5" cy="-39" r="5" fill="#8A5A38"/></g>')
    px = 120 if lx > 240 else 360
    bird = lambda x, y, k: f'<path transform="translate({x} {y}) scale({k})" d="M-14 -4 q8 -6 14 4 q6 -10 14 -4" fill="none" stroke="{near}" stroke-width="3" stroke-linecap="round"/>'
    bat = lambda x, y, k, d: f'<g class="bat" style="--d:{d}s"><path transform="translate({x} {y}) scale({k})" d="M0 0 q-5 -7 -12 -5 q-7 -6 -14 1 q6 -1 8 3 q5 -2 8 3 q3 -2 6 1 l4 5 l4 -5 q3 -3 6 -1 q3 -5 8 -3 q2 -4 8 -3 q-7 -7 -14 -1 q-7 -2 -12 5Z" fill="{near}"/></g>'
    out.append({"walker": lambda: layer("life", man(px, 512 if not wet else 590)), "two people": lambda: layer("life", man(px, 512 if not wet else 590), man(px + 24, 514 if not wet else 592, .92)),
                "boat": lambda: layer("life", f'<g transform="translate({px} {520 if wet else 516})">' + path("M-34 -6 Q-22 12 0 12 H14 Q30 10 38 -10Z", near) + path("M0 -8 v-44 h3 v44Z", near) + path("M5 -50 Q32 -30 5 -12Z", "#F3E9D0") + "</g>"),
                "birds": lambda: layer("bats", bird(px, 250, .9), bird(px + 34, 236, .7), bird(px - 26, 226, .6)), "bats": lambda: layer("bats", bat(px, 230, .7, 0), bat(px + 50, 200, .5, -4)),
                "lamp": lambda: layer("life", path(f"M{px - 2} 520 v-74 h4 v74Z", near) + f'<circle cx="{px}" cy="440" r="22" fill="{lit}" opacity=".25"/><circle class="lamp" cx="{px}" cy="440" r="7" fill="{lit}"/>')}.get(s["life"], lambda: "")())
    front = [path(ridge(r, 594, 14, [(0, 50, 130), (480, 70, 150)]), near)]
    if s["ground"] in ("forest", "mountains", "hills", "village"):
        thick = s["ground"] == "forest"
        spots = [(-4, 190), (36, 150), (72, 112), (104, 84), (486, 214), (446, 160), (412, 116), (380, 82)] + ([(140, 104), (344, 98), (176, 78), (310, 72)] if thick else [])
        front += [_tree(x, 645, h, rock if i % 3 == 1 else near, r, s["ground"] in ("hills", "village")) for i, (x, h) in enumerate(spots)]
    if s["ground"] == "desert":
        front.append(path("M54 610 v-74 q0 -9 7 -9 t7 9 v22 h9 v-15 q0 -6 5 -6 t5 6 v26 h-19 v41Z", near))
    out.append(layer("near", *front))
    if s["weather"] in ("rain", "snow"):
        drops = (f'<path d="M{r.uniform(-20, W):.0f} {r.uniform(0, 600):.0f} l-7 22" stroke="#FFFFFF" stroke-width="1.6" opacity=".35"/>' if s["weather"] == "rain"
                 else f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(0, 620):.0f}" r="{r.uniform(1.6, 3.6):.1f}" fill="#FFFFFF" opacity=".8"/>' for _ in range(56))
        out.append(layer("clouds", *drops))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">{"".join(out)}</svg>'


def person(choice: dict) -> str:
    """A bust, 240 by 280. The simple face is shown only on the talk screen."""
    p = tidy(choice, PERSON)
    (skin, dim), (hair, hairdark) = SKIN[p["skin"]], HAIR["white" if p["age"] == "old" and p["hair_colour"] in ("black", "brown") else p["hair_colour"]]
    cloth, clothdark = CLOTH[p["colour"]]
    pale = "#F3EAD2" if p["colour"] != "white" else "#B9C4B8"
    child, soft = p["age"] == "child", p["clothes"] in ("dress", "sari")
    wide = 0 if soft else 6
    shoulders = path(f"M{28 - wide} 290 Q{32 - wide} 218 82 200 L120 190 L158 200 Q{208 + wide} 218 {212 + wide} 290Z", cloth) + path(f"M120 190 L158 200 Q{208 + wide} 218 {212 + wide} 290 H124Z", clothdark)
    skinv = path("M100 188 L120 226 L140 188Z", skin)
    front = {
        "coat": path("M94 192 L120 262 L146 192 L132 184 H108Z", pale) + path("M92 184 L118 192 L102 214 L84 198Z M148 184 L122 192 L138 214 L156 198Z", clothdark),
        "shirt": skinv + path("M88 192 L102 182 L120 226 L108 238Z M152 192 L138 182 L120 226 L132 238Z", pale),
        "dress": path("M92 196 Q120 222 148 196 L144 186 H96Z", skin) + path("M88 198 Q120 232 152 198 L150 208 Q120 242 90 208Z", pale),
        "sari": path("M92 196 Q120 220 148 196 L144 186 H96Z", skin) + path("M70 206 Q120 236 196 290 H150 Q96 250 58 226Z", pale) + path("M66 214 Q116 244 184 290 H172 Q110 252 61 221Z", "#D9A441"),
        "kurta": path("M106 188 Q120 200 134 188 L130 204 H110Z", skin) + path("M112 200 h16 v58 h-16Z", clothdark) + "".join(f'<circle cx="120" cy="{y}" r="2.4" fill="{pale}"/>' for y in (212, 228, 244)),
        "robe": path("M100 188 L120 290 L140 188 L128 184 H112Z", pale) + path("M84 200 L120 290 H108 L74 206Z M156 200 L120 290 H132 L166 206Z", clothdark),
        "uniform": path("M100 184 h40 l4 16 h-48Z", clothdark) + "".join(f'<circle cx="120" cy="{y}" r="3.6" fill="#E0B44C"/>' for y in (214, 236, 258)) + path("M48 214 l34 -12 l4 9 l-34 13Z M192 214 l-34 -12 l-4 9 l34 13Z", "#E0B44C"),
    }[p["clothes"]]
    neck = path("M102 146 H138 L142 194 Q120 204 98 194Z", dim)
    face = path("M84 104 Q82 66 120 64 Q158 66 156 104 L154 128 Q150 158 120 172 Q90 158 86 128Z", skin) + path("M132 65 Q158 70 156 104 L154 128 Q150 158 120 172 Q138 146 134 122 Q142 110 134 96Z", dim)
    if child:
        face = path("M82 112 Q80 68 120 66 Q160 68 158 112 Q160 160 120 168 Q80 160 82 112Z", skin) + path("M134 68 Q160 74 158 112 Q160 160 120 168 Q142 146 136 122 Q144 108 134 68Z", dim)
    behind, top = {
        "short": ("", path("M80 112 Q70 58 112 50 Q164 40 162 112 L155 106 Q152 84 140 78 Q116 90 96 76 Q86 88 86 108Z", hair) + path("M112 50 Q164 40 162 112 L155 106 Q152 84 140 78 Q132 64 112 50Z", hairdark)),
        "long": (path("M74 96 Q60 180 78 216 H162 Q180 180 166 96Z", hairdark), path("M78 124 Q64 54 120 46 Q176 54 162 124 Q160 92 140 78 Q118 72 98 82 Q84 94 78 124Z", hair) + path("M120 46 Q176 54 162 124 Q160 92 140 78 Q132 68 120 66Z", hairdark)),
        "bun": (path("M96 62 Q84 26 122 24 Q158 26 146 62Z", hairdark), path("M80 118 Q66 56 120 48 Q174 56 160 118 Q158 92 144 78 Q122 66 98 80 Q84 94 84 118Z", hair) + path("M120 48 Q174 56 160 118 Q158 92 144 78 Q136 68 120 66Z", hairdark)),
        "curly": ("", path("M74 114 Q58 104 68 88 Q54 74 74 64 Q70 44 92 50 Q98 30 118 42 Q138 28 148 48 Q172 44 168 66 Q186 78 172 92 Q182 108 166 114 Q160 84 142 82 Q120 92 98 82 Q80 86 74 114Z", hair) + path("M122 41 Q138 28 148 48 Q172 44 168 66 Q186 78 172 92 Q182 108 166 114 Q160 84 142 82 Q134 62 122 41Z", hairdark)),
        "bald": ("", path("M83 118 Q78 100 84 92 L88 116Z M157 118 Q162 100 156 92 L152 116Z", hairdark)),
        "braid": (path("M152 110 Q176 150 164 196 Q160 226 168 250 L154 246 Q146 214 150 190 Q156 150 140 120Z", hairdark), path("M80 120 Q66 56 120 48 Q174 56 160 120 Q156 90 120 72 Q86 90 80 120Z", hair) + path("M120 48 Q174 56 160 120 Q156 90 120 72Z", hairdark)),
    }[p["hair"]]
    beard = {"none": "", "moustache": path("M100 140 Q110 132 120 138 Q130 132 140 140 Q130 146 120 143 Q110 146 100 140Z", hairdark),
             "short": path("M82 124 Q84 158 120 176 Q156 158 158 124 Q152 144 138 144 Q120 136 102 144 Q88 144 82 124Z", hair) + path("M120 176 Q156 158 158 124 Q152 144 138 144 Q130 140 124 140Z", hairdark),
             "long": path("M82 122 Q78 190 120 226 Q162 190 158 122 Q152 142 138 142 Q120 134 102 142 Q88 142 82 122Z", hair) + path("M120 226 Q162 190 158 122 Q152 142 138 142 Q130 138 124 138Z", hairdark)}[p["beard"]]
    hat = {"none": "",
           "top hat": path("M58 92 Q88 78 120 80 Q154 78 182 90 Q182 100 170 100 Q120 90 68 102 Q58 100 58 92Z", "#1F1C1C") + path("M86 86 L82 24 Q120 14 158 24 L154 86 Q120 76 86 86Z", "#2D2929") + path("M85 76 L84 64 Q120 54 156 64 L155 76 Q120 66 85 76Z", cloth),
           "cap": path("M78 90 Q74 48 120 46 Q166 48 162 90 Q120 76 78 90Z", clothdark) + path("M70 92 Q96 78 146 84 Q120 92 74 102Z", "#26211F"),
           "turban": path("M74 96 Q58 44 120 34 Q182 44 166 96 Q120 66 74 96Z", cloth) + path("M74 96 Q96 48 158 48 Q178 66 166 96 Q120 66 74 96Z", clothdark) + path("M80 78 Q104 50 150 44 M88 86 Q118 58 164 64", "none", f'stroke="{pale}" stroke-width="2.5" opacity=".6"') + path("M116 66 l4 -14 l4 14 l-4 7Z", "#E0B44C"),
           "scarf": path("M70 132 Q58 54 120 42 Q182 54 170 132 Q166 168 124 190 Q150 160 154 128 Q160 82 120 78 Q80 82 86 128 Q90 160 116 190 Q74 168 70 132Z", cloth) + path("M120 42 Q182 54 170 132 Q166 168 124 190 Q150 160 154 128 Q160 82 120 78Z", clothdark),
           "bonnet": path("M66 128 Q52 46 120 34 Q188 46 174 128 Q162 82 120 74 Q78 82 66 128Z", pale) + path("M120 34 Q188 46 174 128 Q162 82 120 74Z", "#D5C9A8") + path("M112 176 L92 200 L112 196 L120 182 L128 196 L148 200 L128 176Z", cloth),
           "crown": path("M80 82 L74 40 L98 60 L120 32 L142 60 L166 40 L160 82 Q120 70 80 82Z", "#E3B548") + path("M120 32 L142 60 L166 40 L160 82 Q140 76 120 75Z", "#BD8F2C"),
           "topi": path("M80 80 L88 46 Q120 36 152 46 L160 80 Q120 66 80 80Z", pale) + path("M122 41 Q140 42 152 46 L160 80 Q142 74 122 72Z", "#D5C9A8")}[p["head"]]
    thing = {"none": "", "glasses": '<g fill="#FFFFFF" fill-opacity=".25" stroke="#2A1A14" stroke-width="2.6"><circle cx="105" cy="118" r="12"/><circle cx="136" cy="118" r="12"/><path d="M117 117 q3 -3 7 0 M93 116 l-8 -3 M148 116 l8 -3" fill="none"/></g>',
             "flower": "".join(f'<ellipse cx="80" cy="74" rx="5" ry="10" transform="rotate({a} 80 82)" fill="#E8604A"/>' for a in range(0, 360, 60)) + '<circle cx="80" cy="82" r="5" fill="#F3CB5E"/>',
             "pencil": '<path d="M152 88 l24 -13" stroke="#E2B04A" stroke-width="4.5" stroke-linecap="round"/><path d="M176 75 l5 -3" stroke="#33200F" stroke-width="3" stroke-linecap="round"/>',
             "bindi": '<circle cx="119" cy="98" r="3.8" fill="#C22F2F"/>', "earrings": '<circle cx="84" cy="138" r="5" fill="#E0B44C"/><circle cx="156" cy="138" r="5" fill="#BD8F2C"/>', "cross": "", "necklace": ""}[p["thing"]]
    worn = {"cross": '<path d="M102 194 Q106 226 120 234 Q134 226 138 194" fill="none" stroke="#D9B45A" stroke-width="2"/><path d="M120 232 v20 M113 239 h14" stroke="#D9B45A" stroke-width="3.4"/>',
            "necklace": '<path d="M98 196 Q120 232 142 196" fill="none" stroke="#E0B44C" stroke-width="5" stroke-dasharray="1 8" stroke-linecap="round"/>'}.get(p["thing"], "")
    lines = path("M92 134 q5 6 4 12 M148 134 q-5 6 -4 12", "none", 'stroke="#000" stroke-opacity=".18" stroke-width="2"') if p["age"] == "old" else ""
    parts = [neck, face, lines, beard, top, hat, features("", covered=p["beard"] in ("short", "long")), thing]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 280" aria-hidden="true" focusable="false">{layer("back", behind)}'
            f'{layer("body", shoulders, front, worn)}{layer("head", *parts)}</svg>')


FACES = {  # brows, eye height, mouth height; a mouth that turns down for one who never smiles
    "": ("M98 105 q7 -5 14 -2 M129 103 q7 -3 14 2", 118, 147), "jonathan": ("M97 105 q8 -6 15 -3 M129 102 q8 -4 15 3", 118, 147),
    "mina": ("M98 104 q7 -5 14 -2 M130 102 q7 -3 14 2", 118, 146), "raskolnikov": ("M99 112 l14 4 M145 112 l-14 4", 123, 149),
    "razumihin": ("M95 103 q9 -7 18 -3 M129 100 q9 -4 18 3", 116, 156), "nastasya": ("M98 104 q7 -6 14 -3 M130 101 q7 -3 14 3", 118, 147)}


def features(name: str, covered: bool = False) -> str:
    """Quiet features: small eyes that blink, and a mouth that moves with the voice."""
    brow, eye, mouth = FACES.get(name, FACES[""])
    ink, covered = "#2A1A14", covered or name == "razumihin"
    mouth = 156 if covered else mouth
    return layer("face", f'<path d="{brow}" fill="none" stroke="{ink}" stroke-width="2.6" stroke-linecap="round" opacity=".85"/>',
                 f'<g class="eyes" style="transform-origin:120px {eye}px">' + "".join(f'<ellipse cx="{x}" cy="{eye}" rx="3" ry="4" fill="{ink}"/>' for x in (106, 136)) + "</g>",
                 f'<path class="smile" d="M112 {mouth} q8 {-2 if name == "raskolnikov" else 4} 16 0" fill="none" stroke="{"#EBC0A6" if covered else ink}" stroke-width="2.4" stroke-linecap="round"/>',
                 f'<g class="mouth" style="transform-origin:120px {mouth}px"><ellipse cx="120" cy="{mouth + 1}" rx="7.5" ry="6" fill="#5B1D1D"/></g>')
