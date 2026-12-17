"""Put numbers and letters on the screenshots of QGIS, and save them as the figures of the chapters.

  python figures/annotate.py ch01

The screenshots are in figures/raw/, made by `python qgis/shoot.py ch01`. Next to a picture whose parts get a mark
is a .json file that says where those parts are, so a number sits on its part even when a later QGIS version moves
it. The marks are numbers and letters only, without words, so the same figure serves the English and the
Indonesian chapter; the words are in the list under the figure.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "figures" / "raw"
OUT = [ROOT / "en" / "images", ROOT / "id" / "images"]
MARK, INK, EDGE = "#b3261e", "#ffffff", "#8a8a8a"          # mark fill, mark text, picture border
FONT = "C:/Windows/Fonts/segoeuib.ttf"


def mark(draw, x, y, text, r=15):
    draw.ellipse([x - r, y - r, x + r, y + r], fill=MARK, outline=INK, width=2)
    draw.text((x, y - 1), text, fill=INK, font=ImageFont.truetype(FONT, int(r * 1.25)), anchor="mm")


def save(image, name):
    image = image.convert("RGB")
    ImageDraw.Draw(image).rectangle([0, 0, image.width - 1, image.height - 1], outline=EDGE)
    for folder in OUT:
        folder.mkdir(parents=True, exist_ok=True)
        image.save(folder / name, optimize=True)
    print(f"{name}: {image.width} x {image.height}")


# One function per chapter, named chNN, added as the chapters are written (see ../earthquake-expressions for examples).


def ch01():
    """The 120 E meridian on the map of Sumba; the other pictures go in as they are."""
    for name in ("01-puskesmas", "01-zone", "01-areas", "01-project-crs", "01-save-as", "01-variables", "01-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")

    # The canvas showed 118.75 to 121.05 E and 10.56352 to 9.03648 S (figures/raw/ch01-checks.txt), in EPSG:4326,
    # where a meridian is a vertical line.
    image = Image.open(RAW / "01-sumba.png").convert("RGB")
    x, y, w, h = json.loads((RAW / "01-sumba.json").read_text(encoding="utf-8"))["canvas"]
    px = x + (120.0 - 118.75) / (121.05 - 118.75) * w
    draw = ImageDraw.Draw(image)
    draw.line([px, y + 4, px, y + h - 4], fill=MARK, width=3)
    save(image, "01-sumba.png")



def ch02():
    """A red ring around the hospital that SIRS places far from Sumba; the other pictures go in as they are."""
    for name in ("02-fix-hospital", "02-hospitals", "02-osm-puskesmas", "02-match", "02-sources", "02-map", "02-stats",
                 "02-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")

    # The lone point is the only dark square in the upper half of the canvas: find it in the picture itself.
    image = Image.open(RAW / "02-sirs.png").convert("RGB")
    x, y, w, h = json.loads((RAW / "02-sirs.json").read_text(encoding="utf-8"))["canvas"]
    dark = [(i, j) for i in range(x, x + w // 2) for j in range(y, y + h // 2) if sum(image.getpixel((i, j))) < 120]
    assert dark, "no dark point in the upper left of the canvas"
    cx, cy = sum(p[0] for p in dark) / len(dark), sum(p[1] for p in dark) / len(dark)
    ImageDraw.Draw(image).ellipse([cx - 22, cy - 22, cx + 22, cy + 22], outline=MARK, width=4)
    print(f"02-sirs: ring at {cx:.0f}, {cy:.0f} ({len(dark)} dark pixels)")
    save(image, "02-sirs.png")



def ch03():
    """No marks: the pictures go in as they are."""
    for name in ("03-classes", "03-components-log", "03-pieces", "03-components", "03-clean", "03-network", "03-gap",
                 "03-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def ch04():
    """No marks: the pictures go in as they are."""
    for name in ("04-worldpop", "04-ghsl", "04-bps", "04-desa", "04-warp", "04-landcover", "04-crossings", "04-crossing",
                 "04-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")



def ch05():
    """No marks: the pictures go in as they are."""
    for name in ("05-centroid", "05-hub", "05-lines", "05-hexagons", "05-voronoi-dialog", "05-voronoi", "05-sea",
                 "05-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")



def ch06():
    """No marks: the pictures go in as they are."""
    for name in ("06-speed", "06-route-dialog", "06-route", "06-null", "06-batch", "06-service", "06-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")



def ch07():
    """No marks: the pictures go in as they are."""
    for name in ("07-vnet", "07-distance", "07-nearest-puskesmas", "07-nearest-hospital", "07-alloc", "07-check"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")



def ch08():
    """No marks: the pictures go in as they are."""
    for name in ("08-calc", "08-speed", "08-rcost", "08-walk", "08-flat8", "08-flat16"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")



def ch16():
    """No marks: the pictures go in as they are."""
    for name in ("16-package", "16-classes", "16-map", "16-layout", "16-atlas", "16-chart", "16-bivariate", "16-page"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def pair(top, bottom, gap=14, pad=10):
    """Two map canvases of the same extent, one over the other, each cropped to the island and marked 1 and 2."""
    def crop(im):
        im = im.convert("RGB").crop((2, 2, im.width - 2, im.height - 2))       # the canvas frame off
        box = Image.eval(im.convert("L"), lambda v: 255 if v < 250 else 0).getbbox()
        x0, y0, x1, y1 = box
        return im.crop((max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, im.width), min(y1 + pad, im.height)))
    a, b = crop(top), crop(bottom)
    w = max(a.width, b.width)
    out = Image.new("RGB", (w, a.height + gap + b.height), "#ffffff")
    out.paste(a, (0, 0))
    out.paste(b, (0, a.height + gap))
    ImageDraw.Draw(out).line([(0, a.height + gap // 2), (w, a.height + gap // 2)], fill=EDGE, width=1)
    d = ImageDraw.Draw(out)
    mark(d, 28, 28, "1")
    mark(d, 28, a.height + gap + 28, "2")
    return out


def ch15():
    """No marks but on the whole-island pairs, numbered 1 (a normal day) and 2 (the day of the loss)."""
    for name in ("15-time", "15-alloc", "15-zonal", "15-people", "15-chart", "15-model", "15-run", "15-losses", "15-added",
                 "15-gain", "15-bridge"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")
    for tag in ("kataka", "bridge"):
        if (RAW / f"15-{tag}-before.png").exists():
            save(pair(Image.open(RAW / f"15-{tag}-before.png"), Image.open(RAW / f"15-{tag}-after.png")), f"15-{tag}-island.png")


def ch14():
    """No marks: the pictures go in as they are."""
    for name in ("14-next", "14-round2", "14-rainy", "14-after"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def ch13():
    """No marks: the pictures go in as they are."""
    for name in ("13-pustu", "13-model", "13-run", "13-results", "13-table"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def ch12():
    """No marks: the pictures go in as they are."""
    for name in ("12-diff", "12-cells", "12-warp", "12-kecamatan", "12-kecamatan-left"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def ch11():
    """No marks: the pictures go in as they are."""
    for name in ("11-batch", "11-routes", "11-virtual"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def ch10():
    """No marks: the pictures go in as they are."""
    for name in ("10-warp", "10-table", "10-kecamatan", "10-cells"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


def ch09():
    """No marks: the pictures go in as they are."""
    for name in ("09-rasterize", "09-friction", "09-time", "09-barrier", "09-thin", "09-closed", "09-wet"):
        save(Image.open(RAW / f"{name}.png"), f"{name}.png")


if __name__ == "__main__":
    chapters = {name: f for name, f in globals().items() if name.startswith("ch") and callable(f)}
    if len(sys.argv) < 2 or sys.argv[1] not in chapters:
        raise SystemExit(f"usage: python figures/annotate.py chNN; written so far: {', '.join(sorted(chapters)) or 'none'}")
    chapters[sys.argv[1]]()
