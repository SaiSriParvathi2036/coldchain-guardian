"""
ColdChain Guardian - Azure Function
Trigger : every batch of shipment events arriving in Event Hubs
Does    : 1) saves the raw events to Blob Storage (data lake)
          2) scores each shipment for silent-failure risk (bundled model, or Azure ML endpoint if configured)
          3) saves the result to Cosmos DB  (container `shipments`)
          4) for CRITICAL shipments writes an alert (container `alerts`) and calls the Logic App (email) if configured
"""
import json
import logging
import os
import time
import traceback
import uuid
from datetime import datetime, timezone
from typing import List

import azure.functions as func

import scoring

app = func.FunctionApp()
_clients = {}


def cosmos(container):
    """Create Cosmos / Blob clients lazily so the module imports without any connection."""
    if "cosmos" not in _clients:
        from azure.cosmos import CosmosClient
        c = CosmosClient(os.environ["COSMOS_ENDPOINT"], credential=os.environ["COSMOS_KEY"])
        _clients["cosmos"] = c.get_database_client(os.environ.get("COSMOS_DB", "coldchain"))
    return _clients["cosmos"].get_container_client(container)


def blob():
    if "blob" not in _clients:
        from azure.storage.blob import BlobServiceClient
        _clients["blob"] = BlobServiceClient.from_connection_string(os.environ["STORAGE_CONN"])
    return _clients["blob"]


_diag_count = {"n": 0}


def diag(text, limit=25):
    """Write a small diagnostic note to Blob Storage (raw-data/_diagnostics/) so problems are visible."""
    if _diag_count["n"] >= limit:
        return
    _diag_count["n"] += 1
    try:
        name = "_diagnostics/%s-%s.txt" % (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S"), uuid.uuid4().hex[:6])
        blob().get_blob_client("raw-data", name).upload_blob(text)
    except Exception:
        logging.exception("could not write diagnostic note")


@app.event_hub_message_trigger(arg_name="events", event_hub_name="shipments",
                               connection="EventHubConnection", cardinality="many")
def process_shipments(events: List[func.EventHubEvent]):
    diag("trigger fired with %d events" % len(events), limit=3)
    items = [json.loads(e.get_body().decode("utf-8")) for e in events]
    process_batch(items)


def process_batch(items):
    try:
        save_raw(items)
    except Exception:
        diag("save_raw failed:\n" + traceback.format_exc())
    for item in items:
        try:
            handle(item)
        except Exception:
            logging.exception("Failed to process shipment %s", item.get("shipment_id"))
            diag("handle failed for %s:\n%s" % (item.get("shipment_id"), traceback.format_exc()))


def save_raw(items):
    """Data lake: one JSON-lines file per batch, organised by date and hour."""
    now = datetime.now(timezone.utc)
    path = now.strftime("%Y/%m/%d/%H") + "/" + uuid.uuid4().hex + ".jsonl"
    body = chr(10).join(json.dumps(scoring.clean(i)) for i in items)
    blob().get_blob_client("raw-data", path).upload_blob(body)


def send_alert(alert):
    url = os.environ.get("LOGICAPP_URL")
    if not url:
        return
    import requests
    try:
        requests.post(url, json=alert, timeout=10)
    except Exception as e:
        logging.warning("Logic App call failed: %s", e)


def handle(item, now_ms=None):
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    ship_id = str(item["shipment_id"])
    risk, source = scoring.get_risk(item)
    thr = scoring.threshold()
    status = scoring.status_for(risk, thr)
    _, meta = scoring.load_model()

    doc = {k: item.get(k) for k in meta["features"]}
    doc.update({"id": ship_id, "shipment_id": ship_id, "risk": round(risk, 4), "status": status,
                "risk_source": source, "model": meta["model_name"], "threshold": thr,
                "scored_at": datetime.now(timezone.utc).isoformat()})

    if status == "CRITICAL":
        latency = now_ms - int(item.get("sent_at") or now_ms)
        alert = {"id": ship_id + "-" + uuid.uuid4().hex[:8], "shipment_id": ship_id,
                 "risk": round(risk, 3), "status": status, "reasons": "; ".join(scoring.reasons(item)),
                 "latency_ms": latency, "created_at": doc["scored_at"]}
        cosmos("alerts").upsert_item(scoring.clean(alert))
        send_alert(alert)
        doc["alert_latency_ms"] = latency
        logging.info("ALERT %s risk=%.3f latency=%dms", ship_id, risk, latency)

    cosmos("shipments").upsert_item(scoring.clean(doc))
    return doc
