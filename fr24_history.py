"""Collect old Flightradar24 app store pages and their screenshots from the Wayback Machine.

One saved copy per month for each store page. Needs no login. Everything lands in out/:
  out/index.json            what was found, with dates
  out/pages/<app>/<date>.html
  out/pictures/<app>/<first date seen>_<n>.<ext>
"""
import html, io, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image

WAYBACK = os.environ.get("WAYBACK", "https://web.archive.org")
MINUTES = float(os.environ.get("MINUTES", "45"))
PAUSE = float(os.environ.get("PAUSE", "1.5"))  # seconds between questions to the Wayback Machine
OUT = Path("out")
APPS = {
    "android-free": ["play.google.com/store/apps/details?id=com.flightradar24free"],
    "android-pro": ["play.google.com/store/apps/details?id=com.flightradar24pro"],
    "apple-free": ["itunes.apple.com/us/app/flightradar24-free/id382233851",
                   "itunes.apple.com/us/app/flightradar24-flight-tracker/id382233851",
                   "itunes.apple.com/us/app/id382233851", "itunes.apple.com/app/id382233851",
                   "apps.apple.com/us/app/flightradar24-flight-tracker/id382233851",
                   "apps.apple.com/us/app/id382233851", "apps.apple.com/app/id382233851"],
    "apple-pro": ["itunes.apple.com/us/app/flightradar24-pro/id382069612",
                  "itunes.apple.com/us/app/id382069612", "itunes.apple.com/app/id382069612"],
}
web = requests.Session()
web.headers["User-Agent"] = "Mozilla/5.0 (compatible; app-history-script)"
started, last_ask = time.monotonic(), 0.0


def time_left():
    return MINUTES * 60 - (time.monotonic() - started)


def ask(path, **kw):
    """One polite question to the Wayback Machine. None if it has nothing or keeps failing."""
    global last_ask
    for wait in (20, 60, 0):
        time.sleep(max(0, PAUSE - (time.monotonic() - last_ask)))
        try:
            answer = web.get(WAYBACK + path, timeout=60, **kw)
            last_ask = time.monotonic()
            if answer.status_code == 200:
                return answer
            print(f"  {answer.status_code} for {path[:110]}", flush=True)
            if answer.status_code not in (429, 500, 502, 503, 504):
                return None
        except requests.RequestException as error:
            last_ask = time.monotonic()
            print(f"  {type(error).__name__} for {path[:110]}", flush=True)
        if not wait or time_left() < wait:
            return None
        time.sleep(wait * min(PAUSE, 1))


def saved_copies(address):
    """[(timestamp, original address)], at most one per month"""
    answer = ask("/cdx/search/cdx", params={
        "url": address, "matchType": "prefix", "output": "json", "fl": "timestamp,original",
        "filter": "statuscode:200", "collapse": "timestamp:6", "limit": "3000"})
    try:
        return [tuple(row) for row in answer.json()[1:]] if answer else []
    except ValueError:
        return []


def picture_links(page):
    """{picture: [addresses to try, as written on the page]}"""
    page = html.unescape(page).replace("\\u003d", "=").replace("\\/", "/")
    found = {}
    pattern = r"(?:https?:)?//[\w.-]*(?:ggpht\.com|googleusercontent\.com|mzstatic\.com)/[^\s\"'<>\\),]+"
    for link in re.findall(pattern, page):
        link = "https:" + link if link.startswith("//") else link
        if "mzstatic" in link:
            if not re.search(r"\.(jpe?g|png|webp)$", link, re.I):
                continue
            key = link.rsplit("/", 1)[0] if re.search(r"/(screen)?\d+x\d+\w*(-\d+)?\.\w+$", link) else link
        else:
            key = link.split("=", 1)[0]
        key = re.sub(r"^https?://[^/]+", "", key)
        found.setdefault(key, [])
        if link not in found[key]:
            found[key].append(link)
    return found


def size_in(link):
    """The size written in an address, or None"""
    match = re.search(r"=w(\d+)-h(\d+)|[/n](\d+)x(\d+)\w*(?:-\d+)?\.\w+$", link)
    if match:
        return tuple(int(n) for n in match.groups() if n)
    return None


def picture(content):
    try:
        image = Image.open(io.BytesIO(content))
        return image.size, (image.format or "png").lower()
    except Exception:
        return None


def is_screenshot(size):
    return min(size) >= 200 and max(size) >= 400 and max(size) / min(size) > 1.15


def from_store(links):
    """Ask the store's own picture server: many old pictures are still up."""
    link = links[0]
    if "mzstatic" in link:
        tries = ([re.sub(r"/[^/]+$", "/2000x2000bb.jpg", link)] if "/image/thumb/" in link else []) + links
    else:
        tries = [link.split("=", 1)[0] + "=s0"]
    best = None
    for address in tries[:4]:
        try:
            answer = requests.get(address.replace("http://", "https://"), timeout=20)
        except requests.RequestException:
            continue
        info = picture(answer.content) if answer.status_code == 200 else None
        if info and (not best or max(info[0]) > max(best[1][0])):
            best = answer.content, info, address
    return best


def main():
    index, pages = {"pages": [], "pictures": []}, []
    for app, addresses in APPS.items():
        months = {}
        for address in addresses:
            for stamp, original in saved_copies(address):
                months.setdefault(stamp[:6], (stamp, original))
        print(f"{app}: {len(months)} months" + (f", {min(months)} to {max(months)}" if months else ""), flush=True)
        pages += [(app, *months[m]) for m in months]
    # the months we care about most go first, in case time runs out
    wanted = lambda p: (not "202301" <= p[1][:6] <= "202312", not "201401" <= p[1][:6] <= "201712", p[1])
    first_seen = {}
    for app, stamp, original in sorted(pages, key=wanted):
        if time_left() < 300:
            print("Out of time, skipping the rest of the pages")
            break
        answer = ask(f"/web/{stamp}id_/{original}")
        if not answer:
            continue
        text = answer.content.decode("utf-8", "replace")
        target = OUT / "pages" / app / f"{stamp}.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        links = picture_links(text)
        index["pages"].append({"app": app, "saved": stamp, "address": original, "pictures": list(links)})
        for key, addresses in links.items():
            known = first_seen.setdefault((app, key), [stamp, stamp, addresses])
            known[0], known[1] = min(known[0], stamp), max(known[1], stamp)
        print(f"{app} {stamp[:8]}: {len(links)} pictures", flush=True)

    todo = sorted(first_seen.items(), key=lambda item: item[1][0])
    print(f"{len(todo)} different pictures", flush=True)
    with ThreadPoolExecutor(6) as pool:
        live = list(pool.map(lambda item: from_store(item[1][2]), todo))
    for number, (((app, key), (first, last, links)), got) in enumerate(zip(todo, live)):
        source = "store"
        if not got:
            sizes = [size_in(link) for link in links]
            if time_left() < 60 or all(s and s[0] == s[1] and "screen" not in links[0] for s in sizes):
                continue  # an icon or a face, not a screenshot
            for link in sorted(links, key=lambda l: -max(size_in(l) or (0,)))[:2]:
                answer = ask(f"/web/{first}im_/{link}")
                info = picture(answer.content) if answer else None
                if info:
                    got, source = (answer.content, info, link), "wayback"
                    break
        if not got or not is_screenshot(got[1][0]):
            continue
        target = OUT / "pictures" / app / f"{first[:8]}_{number:04d}.{got[1][1]}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(got[0])
        index["pictures"].append({"file": str(target.relative_to(OUT)), "first": first, "last": last,
                                  "size": got[1][0], "from": source, "address": got[2]})
    OUT.mkdir(exist_ok=True)
    (OUT / "index.json").write_text(json.dumps(index, indent=1))
    print(f"Done: {len(index['pages'])} pages, {len(index['pictures'])} screenshots, "
          f"{(time.monotonic() - started) / 60:.0f} min")
    return 0 if index["pages"] else 1


if __name__ == "__main__":
    sys.exit(main())
