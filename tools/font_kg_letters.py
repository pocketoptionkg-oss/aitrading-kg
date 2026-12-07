"""Unbounded'ге кыргыз тамгаларын кошуу: Ң ң Ө ө Ү ү (06.12.2026).

Unbounded'де бул тамгалар жок — браузер аларды башка шрифттен алат да, аталыштарда «чоң» болуп калат.
Тамгалар Unbounded'дин өз бөлүктөрүнөн курамдык (composite) глиф катары жасалат:
  Ң/ң = Н/н + куйрук (bar), Ө/ө = О/о + сызык (2 × hyphen), Ү = Y, ү = v + бут (bar).
Ошондуктан жоондугу (wght 200–900) шрифттин өзү менен кошо өзгөрөт.

python tools/font_kg_letters.py site/assets/fonts
(булак: Google Fonts'тун unbounded-cyrillic-ext.woff2 + unbounded-cyrillic.woff2 + unbounded-latin.woff2,
 натыйжа: unbounded-cyrillic-ext-kg.woff2 — жаңы ат, анткени шрифттер бир жылга кэштелет)
Шрифт — SIL OFL 1.1, өзгөртүлгөн нуска (Reserved Font Name жок).
"""
import os
import sys

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
from fontTools.ttLib.tables.TupleVariation import TupleVariation

D = sys.argv[1]
ext = TTFont(os.path.join(D, "unbounded-cyrillic-ext.woff2"))
srcs = [TTFont(os.path.join(D, "unbounded-cyrillic.woff2")), TTFont(os.path.join(D, "unbounded-latin.woff2"))]

order = ext.getGlyphOrder()
have = set(order)


def find(name):
    for s in srcs:
        if name in s["glyf"].glyphs:
            return s
    raise KeyError(name)


def copy(name):
    """Глифти (жана анын компоненттерин) gvar/hmtx менен кошо көчүрүү."""
    if name in have:
        return
    s = find(name)
    g = s["glyf"][name]
    if g.isComposite():
        for c in g.components:
            copy(c.glyphName)
    ext["glyf"].glyphs[name] = g
    ext["hmtx"][name] = s["hmtx"][name]
    if name in s["gvar"].variations:
        ext["gvar"].variations[name] = s["gvar"].variations[name]
    order.append(name)
    have.add(name)


def comp(name, x=0, y=0, sx=1.0, sy=1.0):
    c = GlyphComponent()
    c.glyphName, c.x, c.y = name, int(round(x)), int(round(y))
    c.flags = 0x2 | 0x4  # ARGS_ARE_XY_VALUES | ROUND_XY_TO_GRID
    if sx != 1.0 or sy != 1.0:
        c.transform = [[sx, 0], [0, sy]]
    return c


# (код, ат, база (туурасы ушундан), компоненттер)
NEW = [
    (0x04A2, "uni04A2", "uni041D", [("uni041D",), ("bar", 625, -134, 1.0, 0.192)]),   # Ң
    (0x04A3, "uni04A3", "uni043D", [("uni043D",), ("bar", 488, -123, 1.0, 0.177)]),   # ң
    # сызык эки бөлүктөн (масштаб шрифтте ≤ 2)
    (0x04E8, "uni04E8", "uni041E", [("uni041E",), ("hyphen", -52, 78, 1.75, 0.85), ("hyphen", 331, 78, 1.75, 0.85)]),  # Ө
    (0x04E9, "uni04E9", "uni043E", [("uni043E",), ("hyphen", -42, -13, 1.4, 0.85), ("hyphen", 254, -13, 1.4, 0.85)]),  # ө
    (0x04AE, "uni04AE", "Y", [("Y",)]),                                               # Ү
    (0x04AF, "uni04AF", "v", [("v",), ("bar", 225, -157, 1.0, 0.236)]),               # ү
]

for _, name, base, parts in NEW:
    for p in parts:
        copy(p[0])
    copy(base)

for code, name, base, parts in NEW:
    g = Glyph()
    g.numberOfContours = -1
    g.components = [comp(*p) for p in parts]
    ext["glyf"].glyphs[name] = g
    g.recalcBounds(ext["glyf"])
    ext["hmtx"][name] = (ext["hmtx"][base][0], g.xMin)
    # туурасы (phantom points) базалык глиф менен бирге өзгөрсүн
    bv = ext["gvar"].variations.get(base, [])
    bg = ext["glyf"][base]
    nb = len(bg.components) if bg.isComposite() else len(bg.getCoordinates(ext["glyf"])[0])
    tv = []
    for v in bv:
        ph = [(0, 0) if d is None else d for d in v.coordinates[nb:nb + 4]]
        if len(ph) == 4 and any(p != (0, 0) for p in ph):
            tv.append(TupleVariation(dict(v.axes), [(0, 0)] * len(parts) + ph))
    ext["gvar"].variations[name] = tv
    if name not in have:
        order.append(name)
        have.add(name)
    for t in ext["cmap"].tables:
        if t.isUnicode():
            t.cmap[code] = name

ext.setGlyphOrder(order)
ext["glyf"].glyphOrder = order
if "HVAR" in ext:          # жаңы глифтер HVAR'да жок — туурасынын өзгөрүшү gvar'дын phantom чекиттеринен алынат
    del ext["HVAR"]
if "post" in ext:
    ext["post"].extraNames = []
    ext["post"].mapping = {}
out = os.path.join(D, "unbounded-cyrillic-ext-kg.woff2")
ext.flavor = "woff2"
ext.save(out)
print("ok", out, len(order), "глиф")
