# Data

The dataset is **not included**. It is a public Kaggle shipment sensor dataset (`shipment-sensor-dataset.csv`, 8,000 shipments, 24 columns).

1. Download it from Kaggle and save it here as `data/shipment-sensor-dataset.csv`.
2. Run `python train.py`. It trains the models and creates `data/stream_sample.csv` and `data/demo_shipments.csv`, which `replay_shipments.py` streams to Azure.
