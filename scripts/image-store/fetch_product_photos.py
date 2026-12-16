"""Download the catalog photo of every product (meant to run on the image-store machine).

  python3 fetch_product_photos.py --out ~/product-photos              # all products
  python3 fetch_product_photos.py --out ~/product-photos --limit 10   # quick trial
  python3 fetch_product_photos.py --only P012,P047 --refresh          # redo two products

Every product of data/sample/products.json is a real Amazon listing taken from the Amazon Berkeley Objects dataset
(ABO, https://amazon-berkeley-objects.s3.amazonaws.com/index.html), published by Amazon under the Creative Commons
Attribution 4.0 licence. scripts/catalog.csv stores, for each product, the listing id (abo_item_id) and the path of its
main photo in the dataset (abo_image), so the picture always shows the product named in the shop: no search, no guess.

Photos are fetched one by one from the public dataset bucket (no account, no scraping) and shrunk to MAX_SIDE pixels
when Pillow is installed (pip install pillow); without it, a photo that is too large for the catalog (MAX_BYTES) is
replaced by the dataset's 256 px version. `credits.csv` keeps the attribution the licence requires, and `review.html`
is a contact sheet to check the result before uploading it.

Output folder: P001.jpg, P002.jpg ... (the names scripts/seed_product_images.py --dir expects), credits.csv,
missing.txt, review.html. Running it again resumes: products that already have a file are skipped (--refresh to redo).
"""
import argparse
import csv
import io
import json
import sys
import time
import urllib.error
import urllib.request
from html import escape
from pathlib import Path

BUCKET = "https://amazon-berkeley-objects.s3.amazonaws.com/images"
LICENSE, LICENSE_URL = "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"
CREATOR = "Amazon.com, Amazon Berkeley Objects dataset"
AGENT = "market-student-project/1.0 (course project; product photos)"
MAX_BYTES = 900_000                   # the catalog refuses larger pictures
MAX_SIDE = 800                        # pixels, when Pillow is available
ROOT = Path(__file__).resolve().parents[2]

try:
    from PIL import Image
except ImportError:
    Image = None


def download(url: str) -> bytes | None:
    for attempt in range(4):
        req = urllib.request.Request(url, headers={"User-Agent": AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(3 * (attempt + 1))
    return None


def shrink(data: bytes) -> bytes:
    """JPEG no wider or taller than MAX_SIDE (white background kept)."""
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()


def fetch(path: str) -> bytes | None:
    data = download(f"{BUCKET}/original/{path}")
    if data and Image is not None:
        return shrink(data)
    if data and len(data) <= MAX_BYTES:
        return data
    return download(f"{BUCKET}/small/{path}")       # 256 px, always small enough


def write_review(out: Path, names: dict) -> None:
    """review.html: every downloaded picture next to the product it is meant for."""
    cards = []
    credits = out / "credits.csv"
    for row in (csv.DictReader(credits.open()) if credits.exists() else []):
        if not (out / row["file"]).exists():
            continue    # deleted after review
        cards.append(f'<figure><img src="{escape(row["file"])}" loading="lazy"><figcaption><b>{escape(row["product_id"])}</b> '
                     f'{escape(names.get(row["product_id"], ""))}<br><small>{escape(row["license"])} · '
                     f'<a href="{escape(row["source_url"])}">listing {escape(row["item_id"])}</a></small></figcaption></figure>')
    (out / "review.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Product photos</title><style>body{font:14px system-ui;margin:20px}"
        "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:14px}"
        "figure{margin:0;border:1px solid #ccc;border-radius:8px;overflow:hidden}"
        "img{width:100%;aspect-ratio:1;object-fit:contain;background:#fff;display:block}"
        "figcaption{padding:8px}</style><h1>Product photos</h1><p>Photos: Amazon Berkeley Objects, "
        f'<a href="{LICENSE_URL}">{LICENSE}</a>.</p><main>' + "".join(cards) + "</main>")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=Path("product-photos"))
    ap.add_argument("--products", type=Path, default=ROOT / "data" / "sample" / "products.json")
    ap.add_argument("--limit", type=int, help="only the first N products")
    ap.add_argument("--only", help="comma-separated product ids, e.g. P012,P047")
    ap.add_argument("--refresh", action="store_true", help="download again even if a file exists")
    args = ap.parse_args()

    all_products = json.loads(args.products.read_text())
    products = all_products
    if args.only:
        wanted = {p.strip().upper() for p in args.only.split(",")}
        products = [p for p in products if p["product_id"] in wanted]
    if args.limit:
        products = products[: args.limit]
    if Image is None:
        print("Pillow not installed: large photos fall back to 256 px (pip install pillow for 800 px).", file=sys.stderr)
    args.out.mkdir(parents=True, exist_ok=True)

    credits = args.out / "credits.csv"
    rows = {r["product_id"]: r for r in csv.DictReader(credits.open())} if credits.exists() else {}
    got = skipped = 0
    missing = []
    for n, p in enumerate(products, 1):
        pid, path = p["product_id"], p.get("abo_image")
        target = args.out / f"{pid}.jpg"
        if target.exists() and not args.refresh:
            skipped += 1
            continue
        data = fetch(path) if path else None
        if not data:
            missing.append(f"{pid} {p['name']}")
            print(f"[{n}/{len(products)}] {pid} {p['name']}: download failed")
            continue
        for old in args.out.glob(f"{pid}.*"):
            old.unlink()
        target.write_bytes(data)
        rows[pid] = {"product_id": pid, "file": target.name, "name": p["name"], "creator": CREATOR, "license": LICENSE,
                     "license_url": LICENSE_URL, "source_url": f"https://www.amazon.com/dp/{p['abo_item_id']}",
                     "item_id": p["abo_item_id"]}
        got += 1
        print(f"[{n}/{len(products)}] {pid} {p['name']}: {len(data) // 1024} KB")

    with credits.open("w", newline="") as fh:
        fields = ["product_id", "file", "name", "creator", "license", "license_url", "source_url", "item_id"]
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))
    write_review(args.out, {p["product_id"]: p["name"] for p in all_products})
    (args.out / "missing.txt").write_text("\n".join(missing) + ("\n" if missing else ""))
    print(f"\ndownloaded {got}, already there {skipped}, failed {len(missing)}. Folder: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
