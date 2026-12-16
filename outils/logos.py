"""Extrait les logos transparents a partir de logo-source.png (fond vert)."""
import png, os
w, h, bpp, px = png.lire(os.path.join(os.path.dirname(__file__), "logo-source.png"))
BG = (46, 74, 64); OR = (201, 164, 92); CREME = (240, 235, 224); TAG = (223, 206, 167); VERT = (46, 74, 64)
OUT = os.path.join(os.path.dirname(__file__), "..", "web", "assets")
def region(x, y):
    if x < 640: return OR
    if 660 <= x <= 680: return OR
    return TAG if y > 470 else CREME
def alpha(p, fg):
    num = sum((a - b) * (c - b) for a, b, c in zip(p, BG, fg)); den = sum((c - b) ** 2 for c, b in zip(fg, BG))
    return max(0.0, min(1.0, num / den))
def sortie(nom, x0, y0, x1, y1, couleur=lambda fg: fg, carre=False):
    rows = []
    for y in range(y0, y1):
        r = bytearray()
        for x in range(x0, x1):
            p = tuple(px[y][x * bpp:x * bpp + 3]); fg = region(x, y)
            r += bytes(couleur(fg)) + bytes([round(alpha(p, fg) * 255)])
        rows.append(r)
    png.ecrire(os.path.join(OUT, nom), x1 - x0, y1 - y0, rows); print(nom, x1 - x0, y1 - y0)
sombre = lambda fg: VERT if fg == CREME else ((150, 118, 60) if fg == TAG else fg)
sortie("monogramme-or.png", 236, 226, 598, 524)
sortie("logo-clair.png", 230, 205, 1650, 540)                 # pour fond vert / sombre
sortie("logo-sombre.png", 230, 205, 1650, 540, sombre)          # pour fond creme / clair
sortie("wordmark-creme.png", 755, 244, 1642, 434)
sortie("wordmark-vert.png", 755, 244, 1642, 434, sombre)
# favicon : monogramme sur carre vert
rows = []
for y in range(200, 550):
    r = bytearray()
    for x in range(242, 592): r += bytes(px[y][x * bpp:x * bpp + 3]) + b"\xff"
    rows.append(r)
png.ecrire(os.path.join(OUT, "icone.png"), 350, 350, rows); print("icone.png")
