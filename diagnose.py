"""
Checks every part of the pipeline from Cloud Shell and says what is wrong.
    pip install --user azure-eventhub azure-cosmos azure-storage-blob websocket-client
    python diagnose.py
"""
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
for line in open(os.path.join(HERE, ".env")):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1)
        os.environ.setdefault(k, v.strip("'\""))


def say(tag, msg):
    print("[%s] %s" % (tag, msg))


print("\n=== 1. Cosmos DB ===")
try:
    from azure.cosmos import CosmosClient
    db = CosmosClient(os.environ["COSMOS_ENDPOINT"], os.environ["COSMOS_KEY"]).get_database_client("coldchain")
    c = db.get_container_client("shipments")
    c.upsert_item({"id": "diag-test", "shipment_id": "diag-test"})
    c.read_item("diag-test", "diag-test")
    c.delete_item("diag-test", "diag-test")
    q = lambda name: list(db.get_container_client(name).query_items("SELECT VALUE COUNT(1) FROM c", enable_cross_partition_query=True))[0]
    say("OK", "can read/write. shipments scored: %s, alerts: %s" % (q("shipments"), q("alerts")))
except Exception as e:
    say("FAIL", "Cosmos DB problem: %s" % str(e)[:300])

print("\n=== 2. Blob Storage and Function notes ===")
try:
    from azure.storage.blob import BlobServiceClient
    svc = BlobServiceClient.from_connection_string(os.environ["ST_CONN"])
    cont = svc.get_container_client("raw-data")
    cont.get_blob_client("_diagnostics/_selftest.txt").upload_blob("ok", overwrite=True)
    names = [b.name for b in cont.list_blobs()]
    raw = [n for n in names if not n.startswith("_diagnostics")]
    notes = sorted(n for n in names if n.startswith("_diagnostics/") and "selftest" not in n)
    say("OK", "can write. raw data files saved by the Function: %d" % len(raw))
    if notes:
        say("INFO", "the Function left %d note(s). Newest:" % len(notes))
        for n in notes[-4:]:
            print("   ---", n)
            print("   " + cont.get_blob_client(n).download_blob().readall().decode()[-900:].replace("\n", "\n   "))
    else:
        say("INFO", "the Function has written no notes (it has not run the new code yet)")
    try:
        cp = [b.name for b in svc.get_container_client("azure-webjobs-eventhub").list_blobs()]
        say("INFO", "Event Hub checkpoints: %d (more than 0 means the trigger has been reading events)" % len(cp))
    except Exception:
        say("INFO", "no Event Hub checkpoints yet (the trigger has not read any events)")
except Exception as e:
    say("FAIL", "Blob problem: %s" % str(e)[:300])

print("\n=== 3. Event Hubs ===")
try:
    from azure.eventhub import EventHubConsumerClient, TransportType
    cl = EventHubConsumerClient.from_connection_string(os.environ["EVENTHUB_CONN"], consumer_group="$Default",
                                                       eventhub_name="shipments", transport_type=TransportType.AmqpOverWebsocket)
    total = 0
    with cl:
        for pid in cl.get_eventhub_properties()["partition_ids"]:
            p = cl.get_partition_properties(pid)
            if not p["is_empty"]:
                total += p["last_enqueued_sequence_number"] - p["beginning_sequence_number"] + 1
    say("OK", "events currently stored in Event Hubs: %d (1 day retention)" % total)
except Exception as e:
    say("FAIL", "Event Hubs problem: %s" % str(e)[:300])

print("\n=== 4. Function App ===")
rg, fn = os.environ.get("RG", "coldchain-rg"), os.environ.get("FUNC", "")
def az(args):
    try:
        return subprocess.run(["az"] + args, capture_output=True, text=True, timeout=90).stdout.strip()
    except Exception as e:
        return "(could not run az: %s)" % e
print("state:", az(["functionapp", "show", "-g", rg, "-n", fn, "--query", "state", "-o", "tsv"]))
names = az(["functionapp", "config", "appsettings", "list", "-g", rg, "-n", fn, "--query", "[].name", "-o", "tsv"]).split()
for need in ["EventHubConnection", "STORAGE_CONN", "COSMOS_ENDPOINT", "COSMOS_KEY"]:
    say("OK" if need in names else "FAIL", "setting %s %s" % (need, "present" if need in names else "MISSING"))
print("functions:", az(["functionapp", "function", "list", "-g", rg, "-n", fn, "--query", "[].name", "-o", "tsv"]))
print("\nSend a screenshot of this whole output.")
