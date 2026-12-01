"""Event generator for the Market platform: replays real baskets (UCI Online Retail II sample) as live events.

Publishes JSON events to Kafka: clicks, orders, payments, stock, deliveries.
Rate and anomalies are configurable through environment variables so that the demo can
trigger each alert on demand (low stock, order spike, payment failures, abandoned carts).
"""
import csv
import json
import os
import random
import time
import uuid
from datetime import datetime, timezone

from kafka import KafkaProducer

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
RATE = float(os.getenv("EVENTS_PER_SECOND", "5"))            # orders-ish pace; clicks are ~6x
SPIKE_EVERY_S = int(os.getenv("SPIKE_EVERY_SECONDS", "0"))   # 0 = no automatic order spike
PAYMENT_FAILURE_RATE = float(os.getenv("PAYMENT_FAILURE_RATE", "0.12"))
ABANDON_RATE = float(os.getenv("CART_ABANDON_RATE", "0.4"))
N_WAREHOUSES = 4
BASKETS = [json.loads(line) for line in open(os.getenv("BASKETS_FILE", "/app/baskets.jsonl")) if line.strip()]
CUSTOMERS = sorted({b["customer_id"] for b in BASKETS})
# product -> warehouse, same assignment as the stock rows loaded in PostgreSQL
WAREHOUSE = {r["product_id"]: int(r["warehouse_id"]) for r in csv.DictReader(open(os.getenv("STOCK_FILE", "/app/stock.csv")))}
PRODUCTS = sorted(WAREHOUSE)


def now():
    return datetime.now(timezone.utc).isoformat()


def pid():
    return random.choice(PRODUCTS)


def producer():
    for _ in range(60):
        try:
            return KafkaProducer(
                bootstrap_servers=BOOTSTRAP,
                value_serializer=lambda v: json.dumps(v).encode(),
                key_serializer=lambda k: k.encode(),
                acks="all", retries=5, linger_ms=20,
            )
        except Exception as exc:
            print("Kafka not ready:", repr(exc), flush=True)
            time.sleep(2)
    raise RuntimeError("Kafka unreachable")


def make_order():
    """Replay a real basket (same customer, products, quantities, prices) as a new live order."""
    b = random.choice(BASKETS)
    items = [{"product_id": i["product_id"], "warehouse_id": WAREHOUSE[i["product_id"]],
              "quantity": i["quantity"], "unit_cents": i["unit_cents"]} for i in b["items"]]
    total = sum(i["quantity"] * i["unit_cents"] for i in items)
    return {"event_id": str(uuid.uuid4()), "ts": now(), "order_id": "ORD-" + uuid.uuid4().hex[:10],
            "customer_id": b["customer_id"], "items": items, "total_cents": total}


def main():
    p = producer()
    started = time.time()
    sessions = 0
    while True:
        spiking = SPIKE_EVERY_S and int(time.time() - started) % SPIKE_EVERY_S < 10
        burst = 5 if spiking else 1
        for _ in range(max(1, int(RATE)) * burst):
            o = make_order()
            p.send("orders", key=o["order_id"], value=o)
            failed = random.random() < PAYMENT_FAILURE_RATE
            p.send("payments", key=o["order_id"], value={
                "event_id": str(uuid.uuid4()), "ts": now(), "order_id": o["order_id"],
                "amount_cents": o["total_cents"], "status": "failed" if failed else "paid"})
            if not failed:
                for i in o["items"]:
                    p.send("stock", key=str(i["warehouse_id"]), value={
                        "event_id": str(uuid.uuid4()), "ts": now(), "warehouse_id": i["warehouse_id"],
                        "product_id": i["product_id"], "delta": -i["quantity"]})
        # Browsing sessions: some end in add_to_cart without an order (abandoned carts).
        for _ in range(int(RATE) * 3):
            sessions += 1
            sid, user = "S%d-%s" % (sessions, uuid.uuid4().hex[:6]), random.choice(CUSTOMERS)
            product = pid()
            p.send("clicks", key=sid, value={"event_id": str(uuid.uuid4()), "ts": now(), "session_id": sid,
                                             "user_id": user, "product_id": product, "action": "view"})
            if random.random() < 0.3:
                p.send("clicks", key=sid, value={"event_id": str(uuid.uuid4()), "ts": now(), "session_id": sid,
                                                 "user_id": user, "product_id": product, "action": "add_to_cart"})
                if random.random() >= ABANDON_RATE:
                    p.send("clicks", key=sid, value={"event_id": str(uuid.uuid4()), "ts": now(), "session_id": sid,
                                                     "user_id": user, "product_id": product, "action": "checkout"})
        if random.random() < 0.2:
            wh = random.randint(1, N_WAREHOUSES)
            p.send("deliveries", key=str(wh), value={"event_id": str(uuid.uuid4()), "ts": now(),
                                                      "warehouse_id": wh, "kind": random.choice(["inbound", "outbound"]),
                                                      "units": random.randint(10, 80)})
        p.flush()
        time.sleep(1)


if __name__ == "__main__":
    main()
