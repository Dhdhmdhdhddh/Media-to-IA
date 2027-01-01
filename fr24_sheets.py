"""Keep only app screenshots from the big collection and lay them out on dated sheets."""
import html, json, re, shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BIG, CLEAN, SHEETS = Path("big"), Path("clean"), Path("sheets")
FACE = re.compile(r"photo\.(jpe?g|png)|googleusercontent\.com/(a|a-|ogw)/|/-[\w-]{11}/|plus\.google")


def look(image):
    """A tiny fingerprint, so the same picture under a new address counts once."""
    small = image.convert("L").resize((16, 16))
    data = list(small.getdata())
    middle = sum(data) / len(data)
    return sum((value > middle) << n for n, value in enumerate(data))


def shown_wide():
    """Google pictures a page showed as something other than a small square (so not an icon or a face)"""
    wide = set()
    for page in BIG.glob("pages/android*/*.html"):
        text = html.unescape(page.read_text()).replace("\\u003d", "=")
        for name, how in re.findall(r"(?:ggpht|googleusercontent)\.com/([\w/.-]+)=([\w-]+)", text):
            w, h = re.search(r"(?:^|-)w(\d+)", how), re.search(r"(?:^|-)h(\d+)", how)
            if (w or h) and "-cc" not in how and not (w and h and w[1] == h[1]):
                wide.add(name)
    return wide


def main():
    wide = shown_wide()
    index = json.loads((BIG / "index.json").read_text())
    kept, faces = [], 0
    for entry in sorted(index["pictures"], key=lambda e: e["first"]):
        google = re.search(r"(?:ggpht|googleusercontent)\.com/([\w/.-]+)", entry["address"])
        if FACE.search(entry["address"]) or google and google[1] not in wide:
            faces += 1
            continue
        app = entry["file"].split("/")[1]
        try:
            image = Image.open(BIG / entry["file"]).convert("RGB")
        except OSError:
            continue
        mark = look(image)
        twin = next((k for k in kept if k["app"] == app and bin(k["mark"] ^ mark).count("1") <= 6
                     and abs(k["ratio"] - image.width / image.height) < 0.05), None)
        if twin:
            twin["last"] = max(twin["last"], entry["last"])
            continue
        kept.append({**entry, "app": app, "mark": mark, "ratio": image.width / image.height})
        target = CLEAN / entry["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(BIG / entry["file"], target)
    print(f"{len(index['pictures'])} pictures, {faces} icons and people skipped, {len(kept)} kept")
    SHEETS.mkdir(exist_ok=True)
    font = ImageFont.load_default(16)
    for app in sorted({k["app"] for k in kept}):
        sheet, x, y, number = Image.new("RGB", (1900, 1480), "#222"), 0, 0, 1
        for n, k in enumerate(e for e in kept if e["app"] == app):
            image = Image.open(BIG / k["file"]).convert("RGB")
            image.thumbnail((460, 330))
            width = max(image.width, 210) + 10
            if x + width > 1900:
                x, y = 0, y + 365
            if y + 365 > 1480:
                sheet.save(SHEETS / f"{app}_{number}.jpg", quality=82)
                sheet, x, y, number = Image.new("RGB", (1900, 1480), "#222"), 0, 0, number + 1
            sheet.paste(image, (x, y + 24))
            ImageDraw.Draw(sheet).text((x + 2, y + 2), f"#{n} {k['first'][:6]}-{k['last'][:6]}", "white", font)
            k["n"], x = n, x + width
        sheet.save(SHEETS / f"{app}_{number}.jpg", quality=82)
    lines = [f"{k['app']} #{k['n']} {k['first'][:8]}-{k['last'][:8]} {k['size']} {k['file']} {k['address']}" for k in kept]
    (SHEETS / "pictures.txt").write_text("\n".join(lines))
    news = []
    for page in sorted(BIG.glob("pages/*/*.html"), key=lambda p: (p.parent.name, p.name)):
        text = re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", page.read_text(), flags=re.S)
        text = re.sub(r"\s+", " ", html.unescape(text))
        found = [text[m.start():m.start() + size] for word, size in
                 ((r"What.s New", 380), (r"Updated:? ?(on)? ?\w", 45), (r"(Current )?Version:? ?\d", 30), (r"Released:", 30))
                 for m in list(re.finditer(word, text))[:1]]
        news.append(f"{page.parent.name} {page.stem[:8]}: " + " | ".join(found))
    (SHEETS / "news.txt").write_text("\n".join(news))


if __name__ == "__main__":
    main()
