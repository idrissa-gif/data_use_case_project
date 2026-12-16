"""Upload a picture for every product through the platform API (needs the image store to be reachable).

  python scripts/seed_product_images.py                      # generated placeholders (one colour per category)
  python scripts/seed_product_images.py --dir ~/photos       # real pictures named P001.jpg, P012.png, P100.webp...

Environment: GATEWAY_URL (default http://localhost:8000), SEED_USER (default catalog), DEMO_USERS_PASSWORD.
Or SEED_TOKEN (a catalog_manager JWT) instead of the password, to run this from another machine without sending the password.
Existing pictures are left alone unless --replace is given. Requires httpx (tests/requirements.txt has it).
"""
import argparse
import hashlib
import os
import re
import struct
import sys
import zlib
from pathlib import Path

import httpx

COLORS = {"home": (108, 140, 191), "kitchen": (214, 150, 90), "stationery": (112, 168, 130),
          "toys": (205, 110, 120), "garden": (96, 160, 96), "gifts": (160, 120, 190)}


def placeholder_png(product_id: str, category: str, size: int = 200) -> bytes:
    """A small PNG without any imaging library: category colour with a stripe pattern derived from the id."""
    base = COLORS.get(category, (150, 150, 150))
    seed = hashlib.sha256(product_id.encode()).digest()
    period, shade = 8 + seed[0] % 24, 20 + seed[1] % 30
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            k = shade if ((x + y) // period) % 2 else 0
            row += bytes(min(255, c + k) for c in base)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, help="folder of real pictures named after the product id")
    ap.add_argument("--replace", action="store_true", help="also replace products that already have a picture")
    args = ap.parse_args()

    gateway = os.getenv("GATEWAY_URL", "http://localhost:8000")
    with httpx.Client(base_url=gateway, timeout=30) as c:
        token = os.getenv("SEED_TOKEN")
        if not token:
            r = c.post("/v1/auth/login", json={"username": os.getenv("SEED_USER", "catalog"),
                                               "password": os.environ["DEMO_USERS_PASSWORD"]})
            r.raise_for_status()
            token = r.json()["access_token"]
        c.headers["Authorization"] = f"Bearer {token}"
        products, offset = [], 0
        while True:
            q = "query($o:Int){products(limit:100,offset:$o){total items{productId category imageUrl}}}"
            page = c.post("/v1/graphql", json={"query": q, "variables": {"o": offset}}).json()["data"]["products"]
            products += page["items"]
            offset += 100
            if offset >= page["total"]:
                break

        files = {}
        if args.dir:
            for f in args.dir.iterdir():
                m = re.fullmatch(r"(P\d{3})\.(jpe?g|png|webp)", f.name, re.I)
                if m:
                    files[m.group(1).upper()] = f
        done = skipped = failed = 0
        for p in products:
            pid = p["productId"]
            if p["imageUrl"] and not args.replace:
                skipped += 1
                continue
            if args.dir:
                if pid not in files:
                    continue
                data, name = files[pid].read_bytes(), files[pid].name
            else:
                data, name = placeholder_png(pid, p["category"]), f"{pid}.png"
            resp = c.post(f"/v1/products/{pid}/image", files={"file": (name, data)})
            if resp.status_code == 200:
                done += 1
            else:
                failed += 1
                print(f"{pid}: {resp.status_code} {resp.text[:120]}", file=sys.stderr)
                if resp.status_code == 503:
                    print("Image store unreachable: is the tunnel up (ssh -N market-gpu)?", file=sys.stderr)
                    return 1
        print(f"uploaded {done}, already had a picture {skipped}, failed {failed}, products {len(products)}")
        return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
