"""Download a real, freely licensed photo for every product (meant to run on the image-store machine).

  python3 fetch_product_photos.py --out ~/product-photos              # all 300 products
  python3 fetch_product_photos.py --out ~/product-photos --limit 10   # quick trial
  python3 fetch_product_photos.py --only P012,P047 --refresh          # redo two products

It uses the Openverse API (https://api.openverse.org), the open search engine for Creative Commons and public-domain
images, instead of scraping web pages: no HTML parsing, no terms-of-service problem, and every picture comes with its
author and licence. Only licences that allow commercial use are requested, and `credits.csv` keeps the author, licence
and source page of each picture, so the credits can be shown or checked later.

Product names are English retail names ("Jumbo Bag Red White Spotty"), so the search tries the cleaned name, then its
last two words. A result is kept only if its title or tags contain the product noun and at least two of the query words,
and a photo is never used for two products. Products with no good match are listed in `missing.txt` and keep their
placeholder (--loose also tries the noun alone for common nouns such as bag or mug: more pictures, more wrong ones).
Matching generic retail names to stock photos is approximate: open `review.html` (a contact sheet) and delete the files
that are wrong before uploading them.

Output folder: P001.jpg, P002.jpg ... (the names scripts/seed_product_images.py --dir expects), credits.csv, missing.txt,
review.html.
Running it again resumes: products that already have a file are skipped (--refresh to redo them).

Needs only the standard library. Anonymous Openverse limits: 100 requests per minute, 1000 per day; the script waits
between requests and stops cleanly if the daily limit is reached (run it again the next day).
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.openverse.org/v1/images/"
AGENT = "market-student-project/1.0 (course project; product photos)"
MIN_INTERVAL = 0.8                    # seconds between two API calls (about 75 per minute)
MAX_BYTES = 900_000                   # the catalog refuses larger pictures
LICENSES = {"cc0", "pdm", "by", "by-sa"}
NOISE = set("""pack of set assorted asstd assorted colour colours color colors design designs size small medium large big
mini jumbo in with and the a an for to piece pieces pcs x pk new original traditional vintage retro antique""".split())
ROOT = Path(__file__).resolve().parents[2]


def words(name: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 1]


def clean(name: str) -> list[str]:
    kept = [w for w in words(name) if w not in NOISE]
    return kept or words(name)


def singular(w: str) -> str:
    for suffix, repl in (("ies", "y"), ("ses", "s"), ("s", "")):
        if w.endswith(suffix) and len(w) > len(suffix) + 2:
            return w[: -len(suffix)] + repl
    return w


# Nouns that name a kind of product. Names often end with an adjective ("Jumbo Bag Red White Spotty"), so the product
# noun is the last word found in this list. With --loose, SAFE nouns are also searched alone.
NOUNS = set("""bag bags mug mugs jar jars box boxes holder holders ornament ornaments purse purses fan fans candle candles plate plates
cup cups glass glasses bowl bowls tin tins clock clocks lamp lamps frame frames card cards tissue tissues napkin napkins pen pens
pencil pencils basket baskets bottle bottles teapot teapots tray trays doll dolls toy toys book books cushion cushions
bunting lantern lanterns necklace bracelet earrings ring rings hook hooks hanger hangers mirror mirrors vase vases
tea cake case cases ribbon wrap sign signs light lights decoration decorations kit set apron aprons towel towels""".split())
SAFE = set("""bag mug jar box candle plate cup glass bowl tin clock lamp frame purse napkin pen pencil basket bottle teapot tray doll
book cushion lantern necklace bracelet mirror vase apron towel ornament""".split())


def queries(name: str, category: str, loose: bool = False) -> list[tuple[str, str]]:
    """(search text, noun that must appear in the result), most specific first."""
    w = clean(name)
    idx = next((i for i in range(len(w) - 1, -1, -1) if singular(w[i]) in NOUNS), len(w) - 1)
    noun = singular(w[idx])
    upto = w[: idx + 1]                  # everything up to the noun: trailing colours or adjectives are dropped
    out = [(" ".join(upto[-3:]), noun)]
    if len(upto) > 2:
        out.append((" ".join(upto[-2:]), noun))
    if loose and (noun in SAFE or len(upto) == 1):
        out.append((noun, noun))
    seen, uniq = set(), []
    for q in out:
        if q[0] not in seen:
            seen.add(q[0])
            uniq.append(q)
    return uniq


class RateLimited(Exception):
    pass


class Client:
    def __init__(self):
        self.last = 0.0

    def get(self, url: str, binary: bool = False):
        for attempt in range(4):
            wait = MIN_INTERVAL - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = r.read(MAX_BYTES + 1 if binary else 2_000_000)
                    return body if binary else json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    retry = int(e.headers.get("Retry-After") or 30)
                    if retry > 300:
                        raise RateLimited(f"limit reached, try again in {retry // 60} min") from e
                    time.sleep(retry + 1)
                    continue
                if e.code in (500, 502, 503, 504) and attempt < 3:
                    time.sleep(3 * (attempt + 1))
                    continue
                return None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                if attempt < 3:
                    time.sleep(3 * (attempt + 1))
                    continue
                return None
        return None


def image_ext(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def licence_url(lic: str, version: str | None) -> str:
    if lic == "cc0":
        return "https://creativecommons.org/publicdomain/zero/1.0/"
    if lic == "pdm":
        return "https://creativecommons.org/publicdomain/mark/1.0/"
    return f"https://creativecommons.org/licenses/{lic}/{version or '2.0'}/"


def search(client: Client, text: str, noun: str, used: set) -> dict | None:
    params = {"q": text, "category": "photograph", "license_type": "commercial", "mature": "false",
              "page_size": 12, "extension": "jpg"}
    data = client.get(API + "?" + urllib.parse.urlencode(params))
    best, best_score = None, 0
    query_words = set(words(text))
    need = 1 if len(query_words) == 1 else 2
    for r in (data or {}).get("results", []):
        if (r.get("license") or "") not in LICENSES or not r.get("thumbnail") or (r.get("width") or 0) < 300:
            continue
        haystack = set(words(r.get("title") or "")) | {singular(t["name"].lower()) for t in (r.get("tags") or []) if t.get("name")}
        haystack |= {singular(w) for w in haystack}
        overlap = len(query_words & haystack)
        if noun not in haystack or overlap < need or r.get("id") in used:
            continue            # wrong noun, too few matching words, or already used for another product
        score = overlap * 10 - len(words(r.get("title") or "")) * 0.1  # prefer short, on-topic titles
        if score > best_score:
            best, best_score = r, score
    return best


def write_review(out: Path, names: dict) -> None:
    """review.html: every downloaded picture next to the product it is meant for, to spot the wrong ones."""
    from html import escape
    cards = []
    credits = out / "credits.csv"
    for row in (csv.DictReader(credits.open()) if credits.exists() else []):
        if not (out / row["file"]).exists():
            continue    # deleted after review
        cards.append(f'<figure><img src="{escape(row["file"])}" loading="lazy"><figcaption><b>{escape(row["product_id"])}</b> '
                     f'{escape(names.get(row["product_id"], ""))}<br><small>found: {escape(row["title"][:70])}<br>'
                     f'{escape(row["creator"] or "")} · {escape(row["license"])} · <a href="{escape(row["source_url"] or "")}">source</a>'
                     f'</small></figcaption></figure>')
    (out / "review.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Product photos</title><style>body{font:14px system-ui;margin:20px}"
        "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}figure{margin:0;border:1px solid #ccc;"
        "border-radius:8px;overflow:hidden}img{width:100%;aspect-ratio:1;object-fit:cover;display:block}figcaption{padding:8px}"
        "</style><h1>Product photos: delete the files that are wrong</h1><main>" + "".join(cards) + "</main>")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=Path("product-photos"))
    ap.add_argument("--products", type=Path, default=ROOT / "data" / "sample" / "products.json")
    ap.add_argument("--limit", type=int, help="only the first N products")
    ap.add_argument("--only", help="comma-separated product ids, e.g. P012,P047")
    ap.add_argument("--refresh", action="store_true", help="download again even if a file exists")
    ap.add_argument("--loose", action="store_true", help="also search the noun alone (more pictures, more wrong ones)")
    args = ap.parse_args()

    products = json.loads(args.products.read_text())
    if args.only:
        wanted = {p.strip().upper() for p in args.only.split(",")}
        products = [p for p in products if p["product_id"] in wanted]
    if args.limit:
        products = products[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    credits = args.out / "credits.csv"
    new_file = not credits.exists()
    client, got, skipped, missing = Client(), 0, 0, []
    used: set = set()
    if credits.exists():
        used = {row.get("image_id") for row in csv.DictReader(credits.open()) if row.get("image_id")}

    with credits.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["product_id", "file", "title", "creator", "license", "license_url", "source_url", "query", "image_id"])
        for n, p in enumerate(products, 1):
            pid = p["product_id"]
            if not args.refresh and any((args.out / f"{pid}.{e}").exists() for e in ("jpg", "png", "webp")):
                skipped += 1
                continue
            try:
                found = None
                for text, noun in queries(p["name"], p["category"], args.loose):
                    hit = search(client, text, noun, used)
                    data = client.get(hit["thumbnail"], binary=True) if hit else None
                    ext = image_ext(data) if data else None
                    if hit and ext and 3_000 < len(data) <= MAX_BYTES:
                        found = (hit, data, ext, text)
                        break
            except RateLimited as e:
                print(f"\nstopped: {e}. Run the same command again later, it resumes.", file=sys.stderr)
                break
            if not found:
                missing.append(f"{pid} {p['name']}")
                print(f"[{n}/{len(products)}] {pid} {p['name']}: no good match")
                continue
            hit, data, ext, text = found
            for old in args.out.glob(f"{pid}.*"):
                old.unlink()
            (args.out / f"{pid}.{ext}").write_bytes(data)
            w.writerow([pid, f"{pid}.{ext}", hit.get("title"), hit.get("creator"), hit["license"],
                        licence_url(hit["license"], hit.get("license_version")), hit.get("foreign_landing_url"), text, hit.get("id")])
            used.add(hit.get("id"))
            fh.flush()
            got += 1
            print(f"[{n}/{len(products)}] {pid} {p['name']}: {hit['title'][:50]!r} ({hit['license']}) <- {text!r}")

    write_review(args.out, {p["product_id"]: p["name"] for p in json.loads(args.products.read_text())})
    (args.out / "missing.txt").write_text("\n".join(missing) + ("\n" if missing else ""))
    print(f"\ndownloaded {got}, already there {skipped}, no match {len(missing)}. Folder: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
