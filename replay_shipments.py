"""
ColdChain Guardian - shipment event replayer (the "sensor simulator")

Streams shipment records from the dataset into Azure Event Hubs, a few per second.
While it runs:   press ENTER          -> inject a BAD shipment (should raise an alert)
                 type  good + ENTER   -> inject a normal shipment
                 type  q + ENTER      -> quit

Usage (Azure Cloud Shell):
    pip install --user azure-eventhub websocket-client
    python replay_shipments.py                 # needs EVENTHUB_CONN (read from .env automatically)
    python replay_shipments.py --dry-run       # prints events instead of sending (no Azure needed)
"""
import argparse
import csv
import json
import os
import queue
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def load_env():
    path = os.path.join(HERE, ".env")
    if os.path.exists(path):
        for line in open(path):
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v.strip("'\""))


def read_rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def to_event(row, shipment_id=None):
    ev = {}
    for k, v in row.items():
        if k == "demo_label":
            continue
        if k == "shipment_id":
            ev[k] = v
        else:
            ev[k] = None if v in ("", None) else float(v)
    if shipment_id:
        ev["shipment_id"] = shipment_id
    ev["sent_at"] = int(time.time() * 1000)
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=os.path.join(HERE, "data", "stream_sample.csv"))
    ap.add_argument("--demo-file", default=os.path.join(HERE, "data", "demo_shipments.csv"))
    ap.add_argument("--rate", type=float, default=2.0, help="shipments per second")
    ap.add_argument("--limit", type=int, default=0, help="stop after N shipments (0 = all)")
    ap.add_argument("--hub", default="shipments")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    load_env()
    rows = read_rows(args.file)
    demo = read_rows(args.demo_file)
    bad = [r for r in demo if r["demo_label"] == "BAD"]
    good = [r for r in demo if r["demo_label"] == "GOOD"]

    producer = None
    if not args.dry_run:
        from azure.eventhub import EventData, EventHubProducerClient, TransportType
        conn = os.environ.get("EVENTHUB_CONN")
        if not conn:
            sys.exit("EVENTHUB_CONN not set. Run deploy.sh first (it creates .env), or use --dry-run.")
        producer = EventHubProducerClient.from_connection_string(
            conn, eventhub_name=args.hub, transport_type=TransportType.AmqpOverWebsocket)

    def send(events):
        if args.dry_run:
            for e in events:
                print("  ->", json.dumps({k: e[k] for k in ("shipment_id", "transit_days", "temp_max_c", "door_opens")}))
            return
        batch = producer.create_batch()
        for e in events:
            batch.add(EventData(json.dumps(e)))
        producer.send_batch(batch)

    inject = queue.Queue()
    counters = {"bad": 0, "good": 0}

    def keyboard():
        for line in sys.stdin:
            cmd = line.strip().lower()
            if cmd == "q":
                inject.put("q")
                return
            inject.put("good" if cmd == "good" else "bad")

    threading.Thread(target=keyboard, daemon=True).start()
    print("Streaming %d shipments at %.1f/s.  ENTER = inject BAD shipment, 'good' = normal one, 'q' = quit\n"
          % (len(rows), args.rate))

    sent = 0
    try:
        for row in rows:
            while not inject.empty():
                cmd = inject.get()
                if cmd == "q":
                    raise KeyboardInterrupt
                pool, key = (good, "good") if cmd == "good" else (bad, "bad")
                counters[key] += 1
                sid = "DEMO-%s-%03d" % (key.upper(), counters[key])
                send([to_event(pool[(counters[key] - 1) % len(pool)], sid)])
                print(">>> injected %s shipment %s" % (key.upper(), sid))
            send([to_event(row)])
            sent += 1
            if sent % 20 == 0:
                print("sent %d shipments" % sent)
            if args.limit and sent >= args.limit:
                break
            time.sleep(1.0 / args.rate)
    except KeyboardInterrupt:
        pass
    finally:
        if producer:
            producer.close()
    print("done, sent %d shipments" % sent)


if __name__ == "__main__":
    main()
