"""python sheet.py <folder>: dated overview sheets of every picture in it"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
folder = Path(sys.argv[1]); out = Path("sheets"); out.mkdir(exist_ok=True)
font, page, x, y, number = ImageFont.load_default(18), None, 0, 0, 0
for path in sorted(folder.glob("*.jpg")):
    image = Image.open(path); image.thumbnail((470, 330)); wide = max(image.width, 200) + 5
    if page and x + wide > 1900: x, y = 0, y + 360
    if not page or y + 360 > 1800:
        if page: page.save(out / f"{folder}_{number}.jpg", quality=80)
        page, x, y, number = Image.new("RGB", (1900, 1800), "#222"), 0, 0, number + 1
    page.paste(image, (x, y + 24)); ImageDraw.Draw(page).text((x + 2, y + 1), path.stem[:22], "white", font); x += wide
if page: page.save(out / f"{folder}_{number}.jpg", quality=80)
for text in folder.glob("*.txt"): (out / text.name).write_bytes(text.read_bytes())
