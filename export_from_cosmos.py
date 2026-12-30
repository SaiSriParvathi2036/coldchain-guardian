"""
Exports the results from Cosmos DB to CSV files for Power BI and prints your project KPIs.
    pip install --user azure-cosmos
    python export_from_cosmos.py
Creates: powerbi/live_shipments.csv, powerbi/live_alerts.csv
"""
import csv
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
for line in open(os.path.join(HERE, ".env")):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1)
        os.environ.setdefault(k, v.strip("'\""))

from azure.cosmos import CosmosClient

db = CosmosClient(os.environ["COSMOS_ENDPOINT"], os.environ["COSMOS_KEY"]).get_database_client("coldchain")


def dump(name, out):
    rows = list(db.get_container_client(name).query_items("SELECT * FROM c", enable_cross_partition_query=True))
    rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    if rows:
        cols = sorted({k for r in rows for k in r})
        os.makedirs(os.path.join(HERE, "powerbi"), exist_ok=True)
        with open(os.path.join(HERE, "powerbi", out), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    return rows


ships = dump("shipments", "live_shipments.csv")
alerts = dump("alerts", "live_alerts.csv")
print("\nShipments scored :", len(ships))
for s in ("OK", "WARNING", "CRITICAL"):
    print("  %-9s: %d" % (s, sum(1 for r in ships if r.get("status") == s)))
print("Alerts raised    :", len(alerts))
lat = [r["latency_ms"] for r in alerts if r.get("latency_ms") is not None]
if lat:
    print("Alert latency    : avg %.0f ms | median %.0f ms | max %d ms  (target < 10,000 ms)"
          % (statistics.mean(lat), statistics.median(lat), max(lat)))
demo = [r["latency_ms"] for r in alerts if str(r.get("shipment_id", "")).startswith("DEMO-") and r.get("latency_ms") is not None]
if demo:
    print("Live demo alerts : %d | latency avg %.0f ms | max %d ms   <- use THIS for your KPI" % (len(demo), statistics.mean(demo), max(demo)))
    print("  (the all-alerts figure above is inflated when events waited in Event Hubs before the Function ran)")
print("\nFiles written to powerbi/  ->  load them in Power BI Desktop (Get data > Text/CSV)")
