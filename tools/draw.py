"""Draws the two book scenes in web/art. Run: python tools/draw.py

Flat, cut-paper shapes in layers, so the page can move each layer a little.
"""
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "web" / "art"
W, H = 480, 640


def ridge(seed, base, height, rough=.55, step=6, x0=-40, x1=W + 40, peaks=()):
    """A torn-paper hill line. `peaks` are (x, height, width)."""
    r = random.Random(seed)
    waves = [(r.uniform(.004, .03), r.uniform(0, 6.3), r.uniform(.3, 1)) for _ in range(5)]
    total = sum(a for *_, a in waves)
    pts = []
    for x in range(x0, x1 + step, step):
        y = sum(a * math.sin(f * x + p) for f, p, a in waves) / total * height
        y += r.uniform(-1, 1) * rough
        y += sum(h * max(0, 1 - abs(x - px) / w) ** 1.25 for px, h, w in peaks)
        pts.append((x, base - y))
    return "M" + " L".join(f"{x:.0f} {y:.1f}" for x, y in pts) + f" L{x1 + 20} {H + 40} L{x0} {H + 40}Z"


def path(d, fill, extra=""):
    return f'<path d="{d}" fill="{fill}"{" " + extra if extra else ""}/>'


def layer(name, *parts):
    return f'<g class="{name}">' + "".join(parts) + "</g>"


def svg(name, *parts):
    text = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">{"".join(parts)}</svg>'
    (OUT / f"{name}.svg").write_text(text + "\n", "utf-8")
    print(name, len(text) // 1024, "KB")


def pine(x, y, h, fill, seed):
    r = random.Random(seed)
    left, right, n = [], [], 6
    for i in range(n):
        t = (i + 1) / n
        w = h * .19 * t * r.uniform(.85, 1.15)
        yy = y - h + h * t * .94
        left += [f"{x - w:.1f} {yy:.1f}", f"{x - w * .5:.1f} {yy - h * .02:.1f}"]
        right += [f"{x + w:.1f} {yy + r.uniform(-1, 1):.1f}", f"{x + w * .5:.1f} {yy - h * .02:.1f}"]
    pts = [f"{x} {y - h}"] + right + [f"{x + 2} {y}", f"{x - 2} {y}"] + left[::-1]
    return path("M" + " L".join(pts) + "Z", fill)


def dracula():
    cloud = lambda x, y, w, o: (f'<path d="M{x} {y} q{w*.12:.0f} -9 {w*.3:.0f} -6 q{w*.14:.0f} -10 {w*.34:.0f} -3 q{w*.2:.0f} -3 {w*.36:.0f} 8 '
                                f'q-{w*.3:.0f} 7 -{w*.55:.0f} 4 q-{w*.25:.0f} 5 -{w*.45:.0f} -3Z" fill="#E9E1C4" opacity="{o}"/>')
    ink = "#0E1A18"
    crag = "M150 660 L158 470 L170 452 L176 414 L190 398 L196 362 L214 344 L226 350 L236 336 L262 338 L276 346 L292 342 L304 366 L322 380 L326 412 L344 432 L350 468 L372 500 L384 560 L410 600 L430 660Z"
    # castle: keep, two round towers with pointed roofs, a wall with broken battlements
    castle = ("M200 366 L200 286 L196 286 L196 276 L202 276 L202 280 L207 280 L207 276 L213 276 L213 280 L218 280 L218 276 L224 276 L224 286 L220 286 L220 300 "
              "L232 300 L232 236 L228 236 L246 192 L264 236 L260 236 L260 284 L268 284 L268 278 L274 278 L274 284 L280 284 L280 278 L286 278 L286 284 L290 284 "
              "L290 254 L287 254 L300 220 L313 254 L310 254 L310 372 L200 380Z")
    windows = "".join(f'<path d="M{x} {y} v-7 q2.5 -4 5 0 v7Z" fill="{c}"{k}/>' for x, y, c, k in (
        (243, 256, "#F6B64B", ' class="lit"'), (297, 276, "#24403A", ""), (208, 306, "#24403A", ""), (243, 276, "#24403A", "")))
    road = '<path d="M60 664 C120 610 236 622 232 578 C229 548 160 548 172 512 C180 488 232 486 240 456 C246 434 226 420 236 392" fill="none" stroke="#C9B98B" stroke-width="5" stroke-linecap="round" opacity=".5"/>'
    coach = ('<g class="coach" transform="translate(176 520)"><path d="M-9 0 h18 l-2 -10 h-13Z M12 -1 q6 -10 12 -7 l3 -4 l1 6 q-2 6 -4 6 v7 h-2 l-1 -6 h-6 v6 h-2Z" fill="#0B1412"/>'
             '<circle cx="-5" cy="1" r="3" fill="#0B1412"/><circle cx="6" cy="1" r="3" fill="#0B1412"/><circle class="lamp" cx="10" cy="-8" r="2" fill="#F6B64B"/></g>')
    bat = lambda x, y, s, d: (f'<g class="bat" style="--d:{d}s"><path transform="translate({x} {y}) scale({s})" '
                              f'd="M0 0 q-5 -7 -12 -5 q-7 -6 -14 1 q6 -1 8 3 q5 -2 8 3 q3 -2 6 1 l4 5 l4 -5 q3 -3 6 -1 q3 -5 8 -3 q2 -4 8 -3 q-7 -7 -14 -1 q-7 -2 -12 5Z" fill="{ink}"/></g>')
    svg("dracula",
        f'<defs><linearGradient id="d-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#14262A"/><stop offset=".45" stop-color="#2B4A48"/><stop offset=".72" stop-color="#7E7F63"/></linearGradient><radialGradient id="d-glow"><stop offset=".5" stop-color="#E4683A" stop-opacity=".34"/><stop offset="1" stop-color="#E4683A" stop-opacity="0"/></radialGradient></defs>',
        f'<rect x="-40" y="-40" width="{W+80}" height="{H+80}" fill="url(#d-sky)"/>',
        layer("stars", *(f'<circle cx="{random.Random(i).uniform(0, W):.0f}" cy="{random.Random(i + 99).uniform(10, 210):.0f}" r="{random.Random(i + 7).choice((.8, 1, 1.4))}" fill="#EFE7CB" opacity=".7"/>' for i in range(34))),
        layer("moon", '<circle cx="318" cy="176" r="150" fill="url(#d-glow)"/><circle cx="318" cy="176" r="84" fill="#E4683A"/>',
              '<path d="M262 150 q18 -12 34 -2 q10 10 -4 16 q-22 6 -30 -14Z M330 206 q22 -8 34 6 q-6 18 -28 12 q-12 -6 -6 -18Z M330 128 q12 -6 20 2 q-4 10 -16 8Z" fill="#C9512B" opacity=".55"/>'),
        layer("clouds", cloud(210, 196, 210, .5), cloud(20, 120, 150, .22), cloud(330, 236, 190, .34)),
        layer("far", path(ridge(4, 420, 26, peaks=((70, 90, 120), (400, 110, 130))), "#3E5D55")),
        layer("mid", path(ridge(9, 470, 20, peaks=((20, 80, 120), (470, 60, 110))), "#294740")),
        layer("rock", path(crag, "#1A302C"), path("M236 336 L262 338 L276 346 L292 342 L304 366 L322 380 L326 412 L344 432 L350 468 L372 500 L384 560 L410 600 L430 660 L320 660 L300 520 L286 440 L268 390Z", "#142623"),
              path(castle, ink), path("M246 192 L264 236 L260 236 L260 372 L247 374Z M300 220 L313 254 L310 254 L310 372 L300 372Z", "#1D342F"), windows),
        layer("way", road, coach),
        layer("bats", bat(150, 150, .62, 0), bat(188, 124, .42, -4), bat(396, 268, .5, -8)),
        layer("near", path(ridge(21, 592, 16, peaks=((0, 60, 130), (480, 80, 150))), ink),
              *(pine(x, y, h, "#0B1614" if i % 2 else "#122320", i) for i, (x, y, h) in enumerate(((-4, 640, 190), (36, 650, 150), (70, 655, 112), (104, 660, 84), (486, 650, 214), (446, 655, 160), (412, 660, 116), (380, 664, 82))))))


def crime():
    r = random.Random(5)

    def house(x, w, top, wall, shade, roof, cols, rows, lit=None, chimney=True, dark="#5A3B1E"):
        base = 452
        out = [path(f"M{x} {base} L{x} {top} L{x + w} {top + r.uniform(-3, 3):.0f} L{x + w} {base}Z", wall),
                          path(f"M{x + w * .74:.0f} {base} L{x + w * .74:.0f} {top} L{x + w} {top} L{x + w} {base}Z", shade),
                          path(f"M{x - 4} {top + 3} L{x + 8} {top - 16} L{x + w - 9} {top - 15} L{x + w + 4} {top + 3}Z", roof)]
        if chimney:
            cx = x + w * r.uniform(.2, .6)
            out.append(path(f"M{cx:.0f} {top - 12} v-22 h11 v22Z", roof))
        gap, tall = w / (cols + .6), (base - top - 24) / rows
        for i in range(rows):
            for j in range(cols):
                wx, wy = x + gap * (j + .5), top + 14 + tall * i
                on = lit == (i, j)
                attr = 'class="lit"' if on else f'opacity="{r.choice((.55, .7, .85))}"'
                out.append(f'<path d="M{wx:.1f} {wy + tall * .56:.1f} v-{tall * .5:.1f} h{gap * .5:.1f} v{tall * .5:.1f}Z" fill="{"#FBE3A0" if on else dark}" {attr}/>')
        return "".join(out)

    man = ('<g class="man" transform="translate(300 459)"><path d="M-7 0 L-6 -24 Q-6 -33 1 -34 Q8 -33 8 -24 L10 0 L5 0 L4 -8 L-1 -8 L-2 0Z" fill="#241A10"/>'
           '<circle cx="1.5" cy="-38" r="4.6" fill="#7A4B2A"/><path d="M-6 -40 h15 l-1 -2.5 h-2 l-.5 -11 h-8 l-1 11 h-2Z" fill="#241A10"/></g>')
    water = "".join(f'<path d="M{r.uniform(-20, 420):.0f} {y} h{r.uniform(30, 120):.0f}" stroke="{c}" stroke-width="{r.uniform(1.4, 3.2):.1f}" stroke-linecap="round" opacity="{r.uniform(.35, .8):.2f}"/>'
                    for y, c in ((500 + i * 6.4, ("#F4CF7A", "#8C6426", "#F7DE9C")[i % 3]) for i in range(22)))
    rail = "".join(f'<path d="M{x} 640 L{x} 588" stroke="#1F2A20" stroke-width="5"/><path d="M{x} 612 q14 -18 28 0 q-14 18 -28 0" fill="none" stroke="#1F2A20" stroke-width="2.6"/>' for x in range(-6, W + 30, 28))
    svg("crime",
        '<defs><linearGradient id="c-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#D99A32"/><stop offset=".5" stop-color="#EBBE5E"/><stop offset="1" stop-color="#F3DA9B"/></linearGradient><radialGradient id="c-glow"><stop offset=".45" stop-color="#FBEBBB" stop-opacity=".75"/><stop offset="1" stop-color="#FBEBBB" stop-opacity="0"/></radialGradient></defs>',
        f'<rect x="-40" y="-40" width="{W+80}" height="{H+80}" fill="url(#c-sky)"/>',
        layer("moon", '<circle cx="146" cy="150" r="140" fill="url(#c-glow)"/><circle cx="146" cy="150" r="70" fill="#FBEFCB"/>'),
        layer("clouds", '<path d="M-30 176 q70 -13 150 -4 q60 -8 120 4 q-60 11 -130 7 q-80 8 -140 -7Z" fill="#F6DFA6" opacity=".8"/><path d="M260 96 q60 -11 130 -2 q50 -5 90 5 q-60 10 -120 5 q-60 6 -100 -8Z" fill="#F6DFA6" opacity=".55"/>'),
        # a cathedral, far off in the haze
        layer("far", path("M330 452 V330 h12 v-10 h16 v-14 q0 -30 26 -40 v-22 h-3 v-3 h3 v-7 h3 v7 h3 v3 h-3 v22 q26 10 26 40 v14 h16 v10 h12 v122Z", "#D9A548"), path("M-20 452 V372 h60 v-14 h50 v18 h70 v-26 h64 v30 h90 v72Z", "#DCAA50")),
        layer("mid", house(-14, 96, 262, "#C98A2C", "#A86E20", "#6B431C", 4, 5), house(82, 78, 304, "#DB9F3A", "#B97C26", "#7A4C1E", 3, 4),
              house(160, 92, 236, "#B5762A", "#935B1D", "#54351A", 4, 6, lit=(0, 2)), house(396, 110, 276, "#C48530", "#9F671F", "#5F3D1B", 4, 5)),
        layer("water", path("M-40 486 H520 V700 H-40Z", "#C08B32"), path("M160 486 h92 l-8 96 h-70Z", "#8A5B20", 'opacity=".45"'), path("M-14 486 h96 l-10 76 h-80Z", "#8A5B20", 'opacity=".35"'), path("M396 486 h110 v84 h-98Z", "#8A5B20", 'opacity=".35"'), f'<g class="shimmer" fill="none">{water}</g>'),
        layer("rock", path("M-40 452 H520 V488 H-40Z", "#7C5426"), path("M-40 452 H520 V459 H-40Z", "#A3743A"),
              path("M214 470 Q330 418 452 470 L470 500 H436 Q330 436 232 500 H196Z", "#4A3318"), path("M208 468 Q330 414 458 468 L458 460 Q330 406 208 460Z", "#6A4A24")),
        layer("life", '<g transform="translate(24 -29)">' + man + "</g>"),
        layer("near", rail, path("M-40 582 H520 V594 H-40Z", "#1F2A20"), path("M-40 628 H520 V700 H-40Z", "#1F2A20")))


def features(name):
    """A simple face. It stays hidden until you talk to them; the mouth opens with their voice."""
    brow, eye, mouth, blush = {  # brows as two lines; eye height; mouth height; cheeks
        "jonathan": ("M97 104 q8 -7 16 -3 M129 101 q8 -4 16 3", 118, 147, .45), "mina": ("M98 104 q7 -5 14 -2 M130 102 q7 -3 14 2", 118, 146, .7),
        "raskolnikov": ("M99 112 l14 5 M145 112 l-14 5", 123, 149, .25), "razumihin": ("M95 102 q9 -8 18 -3 M129 99 q9 -5 18 3", 116, 156, .7),
        "nastasya": ("M98 104 q7 -7 14 -4 M130 100 q7 -3 14 4", 118, 147, .85)}[name]
    ink = "#2A1A14"
    smile = f"M110 {mouth} q10 {-5 if name == 'raskolnikov' else 8} 20 0"
    return layer("face", f'<path d="{brow}" fill="none" stroke="{ink}" stroke-width="3.4" stroke-linecap="round"/>',
                 *(f'<ellipse cx="{x}" cy="{eye + 14}" rx="7.5" ry="4.5" fill="#F0705A" opacity="{blush}"/>' for x in (97, 144)),
                 f'<g class="eyes" style="transform-origin:120px {eye}px">' + "".join(f'<ellipse cx="{x}" cy="{eye}" rx="4.4" ry="5.6" fill="{ink}"/><circle cx="{x + 1.5}" cy="{eye - 2}" r="1.5" fill="#fff"/>' for x in (106, 136)) + "</g>",
                 f'<path class="smile" d="{smile}" fill="none" stroke="{ink if name != "razumihin" else "#F6C3A8"}" stroke-width="3.4" stroke-linecap="round"/>',
                 f'<g class="mouth" style="transform-origin:120px {mouth}px"><ellipse cx="120" cy="{mouth + 2}" rx="10" ry="8.5" fill="#6B1F1F"/><ellipse cx="120" cy="{mouth + 6}" rx="6" ry="3.6" fill="#F2798A"/></g>')


def bits():
    """Doodles for the talk screen, 100 by 100, with one thick line."""
    line = 'stroke="#2B2350" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"'
    eyes = lambda a, b, y, r=3.4: f'<circle cx="{a}" cy="{y}" r="{r}" fill="#2B2350"/><circle cx="{b}" cy="{y}" r="{r}" fill="#2B2350"/>'
    smile = lambda x, y, w=12: f'<path d="M{x - w / 2} {y} q{w / 2} {w * .6} {w} 0" fill="none" {line}/>'
    (OUT / "bits").mkdir(exist_ok=True)
    for name, body in {
        "bat": f'<path d="M50 38 L42 26 L37 38 Q22 24 5 40 Q14 42 16 54 Q26 48 32 60 Q40 74 50 74 Q60 74 68 60 Q74 48 84 54 Q86 42 95 40 Q78 24 63 38 L58 26Z" fill="#A78BF5" {line}/>' + eyes(43, 57, 51) + smile(50, 59),
        "moon": f'<path d="M62 10 Q24 14 22 50 Q24 88 64 90 Q42 72 42 50 Q42 26 62 10Z" fill="#FFD34E" {line}/>' + eyes(30, 30, 46) + '<ellipse cx="33" cy="58" rx="4" ry="3" fill="#FF8F6B"/>',
        "star": f'<path d="M50 12 L61 38 L89 41 L68 60 L74 88 L50 73 L26 88 L32 60 L11 41 L39 38Z" fill="#FF9EC4" {line}/>' + eyes(43, 57, 52) + smile(50, 60, 10),
        "garlic": f'<path d="M50 10 Q46 26 36 34 Q14 46 18 66 Q22 88 50 88 Q78 88 82 66 Q86 46 64 34 Q54 26 50 10Z" fill="#FFF6E2" {line}/><path d="M38 48 Q32 66 40 82 M62 48 Q68 66 60 82" fill="none" stroke="#E3C9A8" stroke-width="4" stroke-linecap="round"/>' + eyes(44, 58, 60) + smile(51, 68, 10),
        "sun": f'<path d="M50 6 L58 22 L74 13 L75 31 L93 32 L82 47 L95 60 L78 65 L80 83 L64 77 L53 92 L43 77 L27 84 L28 66 L10 61 L22 48 L10 34 L28 31 L28 14 L43 22Z" fill="#FFB52E" {line}/><circle cx="52" cy="49" r="22" fill="#FFE08A"/>' + eyes(45, 60, 46) + smile(52, 54),
        "hat": f'<path d="M28 68 L24 20 Q48 28 74 18 L72 68Z" fill="#5B6BE0" {line}/><path d="M8 68 Q50 84 92 66 Q92 80 50 86 Q10 86 8 68Z" fill="#5B6BE0" {line}/><path d="M27 54 Q50 62 73 53" stroke="#FF8F6B" stroke-width="9" fill="none"/>',
        "soup": f'<path d="M34 34 q-7 -8 0 -15 q6 -7 0 -14 M54 34 q-7 -8 0 -15 q6 -7 0 -14" fill="none" stroke="#FF9EC4" stroke-width="5" stroke-linecap="round"/><path d="M10 46 H90 Q88 86 50 88 Q12 86 10 46Z" fill="#FF6F61" {line}/><path d="M10 46 Q50 58 90 46 Q50 34 10 46Z" fill="#FFD34E" {line}/>' + eyes(41, 59, 66) + smile(50, 73),
        "coin": f'<circle cx="50" cy="50" r="36" fill="#8BD68A" {line}/><circle cx="50" cy="50" r="24" fill="none" stroke="#4FA861" stroke-width="4"/><path d="M44 40 h8 v22" fill="none" {line}/>',
    }.items():
        (OUT / "bits" / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{body}</svg>\n', "utf-8")


def people():
    """Faceless busts, 240 by 280, lit from the left. Readers have their own faces for these people."""
    def bust(name, back, body, neck, face, shade, hair, front=""):
        text = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 280" aria-hidden="true" focusable="false">'
                f'{layer("back", back)}{layer("body", body)}{layer("head", neck, face, shade, hair, features(name))}{front}</svg>')
        (OUT / f"{name}.svg").write_text(text + "\n", "utf-8")
    skin, dim = "#E9C39B", "#C9936A"
    face = lambda c=skin, w=0: path(f"M{84-w} 104 Q{82-w} 66 120 64 Q{158+w} 66 {156+w} 104 L{154+w} 128 Q{150+w} 158 120 172 Q{90-w} 158 {86-w} 128Z", c)
    shade = lambda c=dim, w=0: path(f"M132 65 Q{158+w} 70 {156+w} 104 L{154+w} 128 Q{150+w} 158 120 172 Q138 146 134 122 Q142 110 134 96Z", c)
    neck = lambda c=dim: path("M102 146 L138 146 L142 196 L98 196Z", c)

    # Jonathan: neat side parting, stiff collar, dark coat, a crucifix on its beads
    bust("jonathan", "", path("M22 290 Q26 214 78 198 L120 188 L162 198 Q214 214 218 290Z", "#1D332F") + path("M120 188 L162 198 Q214 214 218 290 H128Z", "#13231F")
         + path("M92 192 L120 262 L148 192 L134 184 H106Z", "#EFE8D2") + path("M112 200 L128 200 L133 254 L120 268 L107 254Z", "#8E3B25")
         + '<path d="M100 194 Q104 232 120 240 Q136 232 140 194" fill="none" stroke="#D9B45A" stroke-width="2" stroke-dasharray="1 4" stroke-linecap="round"/><path d="M120 238 v16 M115 243 h10" stroke="#D9B45A" stroke-width="3"/>',
         neck(), face(), shade(),
         path("M80 112 Q70 58 112 50 Q164 40 162 112 L155 106 Q152 84 140 78 Q116 90 96 76 Q86 88 86 108Z", "#4A3020") + path("M112 50 Q164 40 162 112 L155 106 Q152 84 140 78 Q132 64 112 50Z", "#33200F"),
         path("M94 182 L118 190 L104 208 L90 196Z M146 182 L122 190 L136 208 L150 196Z", "#F7F1DF"))
    # Mina: hair up, high collar and brooch, a pencil behind the ear for her shorthand
    bust("mina", path("M96 62 Q84 26 122 24 Q158 26 146 62Z", "#7C3F22") + path("M122 24 Q158 26 146 62 L128 60Z", "#5C2C16"),
         path("M34 290 Q38 218 84 200 L120 192 L156 200 Q202 218 206 290Z", "#3F6A66") + path("M120 192 L156 200 Q202 218 206 290 H126Z", "#2E514F")
         + path("M84 200 Q120 224 156 200 L150 232 Q120 248 90 232Z", "#E9E1C8"),
         neck() + path("M98 166 Q120 178 142 166 L146 200 Q120 212 94 200Z", "#F4EDD8"), face(), shade(),
         path("M80 118 Q66 56 120 48 Q174 56 160 118 Q158 92 144 78 Q122 66 98 80 Q84 94 84 118 Q82 126 80 118Z", "#8B4A2A") + path("M120 48 Q174 56 160 118 Q158 92 144 78 Q136 68 120 66Z", "#6A3419"),
         '<ellipse cx="120" cy="196" rx="7" ry="8.5" fill="#E4683A"/><ellipse cx="120" cy="196" rx="3" ry="4" fill="#F9D9A8"/><path d="M152 84 l24 -13" stroke="#E2B04A" stroke-width="4.5" stroke-linecap="round"/><path d="M176 71 l5 -3" stroke="#33200F" stroke-width="3" stroke-linecap="round"/>')
    # Raskolnikov: tall ruined hat, long hair, collar turned up in July
    pale, grey = "#E3C7A0", "#B98F65"
    bust("raskolnikov", path("M76 96 Q66 140 82 168 L158 168 Q174 140 164 96Z", "#2C1D12"),
         path("M20 290 Q26 222 74 200 L120 194 L166 200 Q214 222 220 290Z", "#4B3A22") + path("M120 194 L166 200 Q214 222 220 290 H124Z", "#352814")
         + path("M104 200 L120 246 L138 200Z", "#A98953"),
         neck(grey), face(pale, -5), shade(grey, -5),
         path("M82 98 Q78 128 88 146 Q90 116 96 98Z M158 98 Q164 130 152 148 Q150 118 144 98Z", "#3A2717")
         + path("M58 98 Q88 84 120 86 Q154 84 182 96 Q182 106 170 106 Q120 96 68 108 Q58 106 58 98Z", "#1F1810") + path("M86 92 L80 24 Q100 14 124 20 Q148 14 160 26 L154 92 Q120 82 86 92Z", "#2B2218")
         + path("M126 20 Q148 14 160 26 L154 92 Q142 86 130 86Z", "#1F1810") + path("M85 80 L84 68 Q120 58 156 68 L155 80 Q120 70 85 80Z", "#6B3A1E") + path("M104 34 l10 6 l-6 10 l8 6", "none", 'stroke="#5C4A32" stroke-width="2"'),
         path("M72 196 L100 160 L110 206 L92 232Z", "#5E4A2D") + path("M168 196 L140 160 L130 206 L148 232Z", "#3E3019"))
    # Razumihin: too tall for every door, hair on end, unshaven, open collar
    bust("razumihin", "", path("M4 290 Q10 208 70 194 L120 186 L170 194 Q230 208 236 290Z", "#5F7347") + path("M120 186 L170 194 Q230 208 236 290 H124Z", "#475933")
         + path("M98 188 L120 236 L142 188Z", "#E4B98C") + path("M84 190 L100 180 L120 232 L108 246Z M156 190 L140 180 L120 232 L132 246Z", "#F0E3C0"),
         neck(), face(skin, 7), shade(dim, 7),
         path("M78 126 Q82 160 120 178 Q158 160 162 126 Q156 146 140 146 Q120 138 100 146 Q84 146 78 126Z", "#5A3517") + path("M120 178 Q158 160 162 126 Q156 146 140 146 Q132 142 124 142Z", "#43260F")
         + path("M74 114 Q58 104 68 88 Q54 74 74 64 Q70 44 92 50 Q98 30 118 42 Q138 28 148 48 Q172 44 168 66 Q186 78 172 92 Q182 108 166 114 Q160 84 142 82 Q120 92 98 82 Q80 86 74 114Z", "#6B401D")
         + path("M122 41 Q138 28 148 48 Q172 44 168 66 Q186 78 172 92 Q182 108 166 114 Q160 84 142 82 Q134 62 122 41Z", "#4F2D12"))
    # Nastasya: headscarf tied under the chin, apron
    bust("nastasya", path("M76 120 Q84 190 120 196 Q158 190 166 120Z", "#7C2A14"), path("M26 290 Q30 216 82 200 L120 192 L158 200 Q210 216 214 290Z", "#8C3A24") + path("M120 192 L158 200 Q210 216 214 290 H124Z", "#6C2917")
         + path("M88 290 L92 236 Q120 226 148 236 L152 290Z", "#EFE3C4") + path("M92 238 L82 200 M148 238 L158 200", "none", 'stroke="#EFE3C4" stroke-width="7"'),
         neck(), face("#EBBE92", 5), shade("#CB8F64", 5),
         path("M88 92 Q96 74 120 76 Q146 74 152 92 Q120 82 88 92Z", "#4F2F18")
         + path("M70 132 Q58 54 120 42 Q182 54 170 132 Q166 168 124 190 Q150 160 154 128 Q160 82 120 80 Q80 82 86 128 Q90 160 116 190 Q74 168 70 132Z", "#C94F2C")
         + path("M120 42 Q182 54 170 132 Q166 168 124 190 Q150 160 154 128 Q160 82 120 80Z", "#A53C1E")
         + "".join(f'<circle cx="{x}" cy="{y}" r="3.4" fill="#F3D9A0"/>' for x, y in ((92, 66), (116, 56), (142, 62), (76, 96), (160, 92), (78, 128), (162, 126), (92, 156), (150, 154))),
         path("M120 186 L92 214 L108 218 L120 200 L132 218 L148 214Z", "#C94F2C") + path("M120 186 L148 214 L132 218 L120 200Z", "#A53C1E"))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    dracula()
    crime()
    people()
    bits()
