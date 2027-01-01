"""FR24's own picture files and blog posts about the app, from the Wayback Machine."""
import html, io, os, re, sys, time
from pathlib import Path
import requests
from PIL import Image

WAYBACK, PAUSE = os.environ.get("WAYBACK", "https://web.archive.org"), float(os.environ.get("PAUSE", "1.5"))
STOP = time.monotonic() + float(os.environ.get("MINUTES", "45")) * 60
WORDS = r"screen|ipad|iphone|android|tablet|mobile|app[-_s./]|feature|update|new-|version|redesign|look"
web, OUT, done = requests.Session(), Path("images"), set()
web.headers["User-Agent"] = "Mozilla/5.0 (compatible; app-history-script)"


def ask(path, **params):
    for wait in (20, 60, 0):
        time.sleep(PAUSE)
        try:
            answer = web.get(WAYBACK + path, params=params or None, timeout=120)
            if answer.status_code == 200:
                return answer
            print(f"  {answer.status_code} {path[:100]}", flush=True)
            if answer.status_code not in (429, 500, 502, 503, 504):
                return None
        except requests.RequestException as error:
            print(f"  {type(error).__name__} {path[:100]}", flush=True)
        if not wait or time.monotonic() + wait > STOP:
            return None
        time.sleep(wait * min(PAUSE, 1))


def listing(address, **more):
    answer = ask("/cdx/search/cdx", url=address, output="json", fl="timestamp,original", collapse="urlkey", limit="4000", **more)
    try:
        return answer.json()[1:] if answer else []
    except ValueError:
        return []


def keep(stamp, address, group):
    name = re.sub(r"-\d+x\d+(?=\.\w+$)", "", address.split("?")[0])
    if name in done or time.monotonic() > STOP:
        return
    done.add(name)
    answer = ask(f"/web/{stamp}im_/{name}") or (ask(f"/web/{stamp}im_/{address}") if address != name else None)
    try:
        image = Image.open(io.BytesIO(answer.content)).convert("RGB")
    except Exception:
        return
    if min(image.size) < 200 or max(image.size) < 350:
        return
    OUT.mkdir(exist_ok=True)
    image.thumbnail((2600, 2600))
    image.save(OUT / f"{group}_{stamp[:8]}_{len(done):04d}.jpg", quality=85)
    with open(OUT / "list.txt", "a") as file:
        file.write(f"{group}_{stamp[:8]}_{len(done):04d} {image.size} {name}\n")


def main():
    OUT.mkdir(exist_ok=True)
    posts = {}
    for start, end in (("201701", "201707"), ("202303", "202309"), ("201601", "201606")):
        for stamp, address in listing("flightradar24.com/blog/", matchType="prefix", **{"from": start, "to": end},
                                      filter=["statuscode:200", "mimetype:text/html"]):
            slug = address.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
            if not re.search(r"/(page|tag|category|author|feed|wp-)", address) and len(slug) > 12:
                posts.setdefault(slug, (stamp, address))
        print(f"blog {start}-{end}: {len(posts)} posts so far", flush=True)
    with open(OUT / "posts.txt", "w") as file:
        file.writelines(f"{stamp[:8]} {slug}\n" for slug, (stamp, _) in sorted(posts.items(), key=lambda p: p[1]))
    about = [(s, a, slug) for slug, (s, a) in posts.items() if re.search(WORDS, slug + "/", re.I)]
    print(f"{len(about)} posts about the app", flush=True)
    for stamp, address, slug in sorted(about)[:60]:
        answer = ask(f"/web/{stamp}id_/{address}")
        if not answer:
            continue
        text = html.unescape(answer.text)
        when = re.search(r'article:published_time" content="([\d-]+)', text)
        body = re.sub(r"\s+", " ", re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", text, flags=re.S))
        with open(OUT / "posts_text.txt", "a") as file:
            file.write(f"## {when and when[1]} {slug}\n{body[:2500]}\n\n")
        for link in list(dict.fromkeys(re.findall(r"https?://[^\s\"'<>,]+/uploads/[^\s\"'<>,]+?\.(?:png|jpe?g|webp)", text)))[:12]:
            keep(stamp, link, "blog")
    files = []
    for place in ("flightradar24.com/", "blog.flightradar24.com/", "cdn.flightradar24.com/", "static.flightradar24.com/", "images.flightradar24.com/"):
        found = listing(place, matchType="prefix", filter=["statuscode:200", "mimetype:image/(png|jpeg|webp)", f"original:(?i).*({WORDS}).*"])
        print(f"{place} {len(found)} picture files", flush=True)
        files += found
    with open(OUT / "files.txt", "w") as file:
        file.writelines(f"{s[:8]} {a}\n" for s, a in files)
    files = [f for f in files if not re.search(r"airline|logo|operator|flag|icon|favicon|badge|button|sprite", f[1], re.I)]
    for stamp, address in files[:400]:
        keep(stamp, address, "file")
    print(f"Done: {len(list(OUT.glob('*.jpg')))} pictures")


if __name__ == "__main__":
    main()
