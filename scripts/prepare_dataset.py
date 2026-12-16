"""Build the project sample from the UCI "Online Retail II" dataset.

Source: https://archive.ics.uci.edu/dataset/502/online+retail+ii  (real invoices of a UK online gift retailer, 2009-2011)

What it does
  1. downloads the xlsx into data/raw/ (git-ignored) if it is missing
  2. cleans it: no cancellations, no non-positive quantity/price, no missing customer, product-like stock codes only
  3. keeps as many best sellers as there are rows in scripts/catalog.csv and a seeded random sample of N_ORDERS
     invoices from the last 12 months of the dataset, with dates shifted so the newest invoice is "now"
  4. writes the small sample files committed under data/sample/ (CSV / JSON), used by the DB seeds,
     the lakehouse batch ingestion and the Kafka event generator

Real, from the dataset: who bought together, quantities, dates, countries, sales ranking.
Synthetic: product prices and attributes, customer emails, warehouses, stock levels, payment status.
Product names and categories come from scripts/catalog.csv (the original gift-shop names were too hard to illustrate):
each row is a real listing of the Amazon Berkeley Objects dataset (CC BY 4.0,
https://amazon-berkeley-objects.s3.amazonaws.com/index.html), whose catalog photo
scripts/image-store/fetch_product_photos.py downloads.

Usage:  python3 scripts/prepare_dataset.py
Needs:  pip install openpyxl
"""
import collections
import csv
import hashlib
import json
import random
import re
import urllib.request
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR, OUT_DIR = ROOT / "data" / "raw", ROOT / "data" / "sample"
URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
CATALOG = ROOT / "scripts" / "catalog.csv"
N_ORDERS, N_WAREHOUSES, SEED = 5000, 4, 42

def load_catalog():
    """Curated everyday products, each tied to an Amazon Berkeley Objects listing. Row order = best-seller rank."""
    def value(v):
        if v in ("true", "false"):
            return v == "true"
        return float(v) if re.fullmatch(r"\d+\.\d+", v) else int(v) if v.isdigit() else v

    with open(CATALOG, newline="") as f:
        return [{"name": r["name"], "category": r["category"], "price_cents": int(r["price_cents"]),
                 "abo_item_id": r["abo_item_id"], "abo_image": r["abo_image"],
                 "attributes": {k: value(v) for k, v in (a.split("=") for a in r["attributes"].split(";") if a)}}
                for r in csv.DictReader(f)]


def fetch():
    xlsx = RAW_DIR / "online_retail_II.xlsx"
    if xlsx.exists():
        return xlsx
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    zpath = RAW_DIR / "online_retail_ii.zip"
    print("downloading", URL)
    urllib.request.urlretrieve(URL, zpath)
    with zipfile.ZipFile(zpath) as z:
        z.extract("online_retail_II.xlsx", RAW_DIR)
    return xlsx


def read_lines(xlsx):
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    for ws in wb.worksheets:
        for i, r in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:
                continue
            inv, code, desc, qty, ts, price, cust, country = r[:8]
            if cust is None or not inv or str(inv).startswith("C") or not code or not desc:
                continue
            if not (isinstance(qty, (int, float)) and qty > 0 and isinstance(price, (int, float)) and price > 0):
                continue
            if not re.match(r"^\d{5}", str(code)):      # drops POST, DOT, M, BANK CHARGES, gift vouchers...
                continue
            yield str(inv), str(code), str(desc).strip().upper(), int(qty), ts, float(price), int(cust), country


def main():
    rng = random.Random(SEED)
    lines = list(read_lines(fetch()))
    print("clean lines:", len(lines))
    max_ts = max(l[4] for l in lines)
    cutoff = max_ts - timedelta(days=365)

    qty_by_code = collections.Counter()
    for l in lines:
        qty_by_code[l[1]] += l[3]
    catalog = load_catalog()
    top = [c for c, _ in qty_by_code.most_common(len(catalog))]
    pid = {code: "P%03d" % (i + 1) for i, code in enumerate(top)}
    price_of = {code: item["price_cents"] for code, item in zip(top, catalog)}

    recent = [l for l in lines if l[4] >= cutoff and l[1] in pid]
    by_inv = collections.defaultdict(list)
    for l in recent:
        by_inv[l[0]].append(l)
    chosen = sorted(rng.sample(sorted(by_inv), min(N_ORDERS, len(by_inv))))
    shift = datetime.now().replace(microsecond=0) - max_ts

    # products: the best seller of the dataset becomes the first catalog row, and so on
    products = [{"product_id": pid[code], **item} for code, item in zip(top, catalog)]

    # orders / items / customers / payments
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    customers, orders, items, payments, baskets = {}, [], [], [], []
    now = datetime.now()
    for inv in chosen:
        ls = by_inv[inv]
        agg = collections.OrderedDict()
        for l in ls:                                  # merge duplicate lines of the same product
            agg[l[1]] = agg.get(l[1], 0) + l[3]
        ts = ls[0][4] + shift
        total = sum(q * price_of[code] for code, q in agg.items())
        cid = ls[0][6]
        customers.setdefault(cid, ls[0][7])
        age_days = (now - ts).days
        r = rng.random()
        status = "payment_failed" if r < 0.06 else ("delivered" if age_days > 7 else ("preparing" if r < 0.5 else "paid"))
        oid = "ORD-" + inv
        orders.append([oid, cid, status, total, ts.isoformat(sep=" ")])
        for n, (code, q) in enumerate(agg.items(), 1):
            items.append([oid, n, pid[code], q, price_of[code]])
        payments.append([oid, total, "failed" if status == "payment_failed" else "paid",
                         "card_declined" if status == "payment_failed" else "", ts.isoformat(sep=" ")])
        baskets.append({"customer_id": cid, "items": [{"product_id": pid[c], "quantity": q, "unit_cents": price_of[c]}
                                                       for c, q in agg.items()]})

    # customers (dataset is anonymised: emails are synthetic, which is exactly the PII the staging zone pseudonymises)
    cust_rows = [[cid, f"customer{cid}@example.com", f"Customer {cid}", country] for cid, country in sorted(customers.items())]

    # stock: synthetic. Days of cover is random between 2 and 25 so some best sellers are close to a stock-out.
    days = max(1, (max_ts - cutoff).days)
    stock = []
    for code in top:
        sold_recent = sum(l[3] for l in recent if l[1] == code) or 1
        daily = sold_recent / days
        h = int(hashlib.md5(code.encode()).hexdigest(), 16)
        stock.append([pid[code], 1 + h % N_WAREHOUSES, max(10, int(daily * rng.uniform(2, 25))), 20])

    def dump(name, header, rows):
        with open(OUT_DIR / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        print(f"{name}: {len(rows)} rows")

    dump("customers.csv", ["id", "email", "full_name", "country"], cust_rows)
    dump("orders.csv", ["id", "customer_id", "status", "total_cents", "created_at"], orders)
    dump("order_items.csv", ["order_id", "line_no", "product_id", "quantity", "unit_cents"], items)
    dump("payments.csv", ["order_id", "amount_cents", "status", "reason", "created_at"], payments)
    dump("stock.csv", ["product_id", "warehouse_id", "quantity", "reorder_level"], stock)
    (OUT_DIR / "products.json").write_text(json.dumps(products, indent=1))
    (OUT_DIR / "baskets.jsonl").write_text("\n".join(json.dumps(b) for b in baskets))
    print("products.json:", len(products), "| baskets.jsonl:", len(baskets))


if __name__ == "__main__":
    main()
