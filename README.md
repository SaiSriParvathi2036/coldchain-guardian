# ColdChain Guardian ❄️

## Predicting Silent Failures in Vaccine Shipments Using Machine Learning on Microsoft Azure

*Cloud Computing case study · MSc Data Science (Year 1) · Damasani Naga Venkata Sai Sri Parvathi*

🔗 **Live dashboard:** https://saisriparvathi2036.github.io/coldchain-guardian/

The dashboard is shown below and runs live at the link at the top of this page.

![Dashboard](docs/images/dashboard.png)

**Contents:** [I. Abstract](#i-abstract) · [II. Introduction](#ii-introduction) · [III. Case Study](#iii-case-study) · [IV. Screenshots](#iv-screenshots) · [V. Conclusion](#v-conclusion) · [VI. References](#vi-references) · [Repository and how to run it](#repository-and-how-to-run-it)

---

## I. Abstract

Vaccines must stay within 2 to 8 °C, yet some shipments are damaged without any alarm being raised, a problem known as silent failure. This case study presents ColdChain Guardian, a cloud platform on Microsoft Azure that predicts silent failure in vaccine shipments from sensor summaries so that staff can be alerted before a shipment is released.

A public Kaggle dataset of 8,000 shipments with 15 temperature, humidity, door-opening, transit and sensor-quality features was used; 19.7% of the shipments were silent failures. Logistic Regression, Random Forest and Gradient Boosting models were trained and tracked in Azure Machine Learning, with class weights for the imbalance and an alert threshold chosen on validation data to keep recall above 90%. Gradient Boosting performed best: on unseen test data it reached a ROC-AUC of 0.919 and a recall of 92.4%, with a precision of 48.4%.

Shipment events stream through Azure Event Hubs to an Azure Function, which stores raw data in Blob Storage, scores each shipment, and saves results and alerts in Cosmos DB. A dashboard hosted on Azure Static Web Apps presents shipment risk. With the Function warm, alerts were created in a median of 72 ms, and all 1,600 test shipments were processed.

**Keywords:** Microsoft Azure, Machine Learning, Cold Chain

---

## II. Introduction

Vaccines and many biological medicines must be kept between 2 and 8 °C from the factory to the patient. When this cold chain is broken, the product can lose potency, which wastes money and leaves patients with ineffective doses. Distributors normally rely on temperature alarms, but alarms miss shipments that are damaged although no limit was clearly crossed. This project uses cloud computing and machine learning to find such shipments automatically.

### Cloud Platform Used: Microsoft Azure

Microsoft Azure was chosen as the cloud platform. It is a public cloud that offers infrastructure, platform and software services on a pay-as-you-go model, so resources can be created in minutes and deleted when they are no longer needed. The features of Azure that were important for this project are listed below.

- **Serverless computing:** Azure Functions runs code only when events arrive and is billed per execution.
- **Managed streaming and storage:** Event Hubs, Blob Storage and Cosmos DB are managed services that scale without server administration.
- **Integrated machine learning:** Azure Machine Learning provides notebook compute, experiment tracking and a model registry in one workspace.
- **Elasticity and pay-per-use pricing:** capacity grows with the workload and idle resources can be stopped, which suits a student budget.
- **Security and governance:** encrypted connections, private blob storage by default, role-based access control and cost tracking.

| Azure service | How it was used in this project |
|---|---|
| Resource group | `coldchain-rg` in the Central India region holds every resource, so the project can be deleted in one step. |
| Event Hubs (Basic tier) | Receives the stream of shipment events and keeps them for 1 day, so no event is lost if processing is delayed. |
| Azure Functions (Python 3.11) | Triggered by each batch of events: stores raw data, scores each shipment with the model and writes results and alerts. |
| Blob Storage | Data lake container `raw-data` keeps every raw event as a JSON-lines file organised by date and hour. |
| Cosmos DB (serverless) | Container `shipments` holds the latest score and status of each shipment; container `alerts` holds one record per alert, with alert latency. |
| Azure Machine Learning | Workspace `coldchain-ml` with a compute instance and notebook for training, MLflow experiment tracking and model registration. |
| Azure Static Web Apps (Free) | Hosts the risk dashboard on a public HTTPS address. |
| Azure Cloud Shell and CLI | Used to create and deploy the whole environment with one script. |

### Setup of the Cloud Environment

1. An Azure free account was created, which gives free credit for new users.
2. Azure Cloud Shell (Bash) was opened in the portal and the project folder was uploaded to it.
3. One deployment script (`deploy.sh`, using the Azure CLI) created the resource group, Event Hubs namespace and hub, storage account and container, Cosmos DB account with its database and containers, the Function App, and the Azure Machine Learning workspace, and then deployed the Function code.
4. A shipment replay program sent shipment records to Event Hubs; the Function scored them and stored the results in Cosmos DB.
5. In Azure Machine Learning Studio a compute instance was created, the project was uploaded and a notebook was run to train, track and register the model.
6. The dashboard was deployed to Azure Static Web Apps with the Static Web Apps command-line tool.

The deployment script is safe to run again, because existing resources are reused. This was useful: the first runs stopped on small configuration errors (for example the Basic tier of Event Hubs only allows one day of retention), and after each fix the script was simply run again. Idle shutdown was enabled on the compute instance and the remaining credit was checked regularly to control cost.

### Dataset Used

The data is a public shipment sensor dataset from Kaggle (not included in this repository). Each row describes one shipment with summary statistics of its temperature and humidity sensors together with transit and packaging information. The target column `silent_failure` is 1 when the shipment was damaged without an alarm.

| Property | Value |
|---|---|
| Shipments (rows) | 8,000 |
| Columns | 24 (23 input columns and the target) |
| Silent failures (class 1) | 1,574 shipments (19.7%) |
| Missing values | `rh_max`: 334 rows (4.2%); `temp_recovery_rate`: 64 rows (0.8%) |
| Clipped values | `rh_max` capped at 0.99 (179 rows); `fill_ratio` capped at 1.0 (233 rows) |
| Features used | 15 numeric features: `transit_days`, `door_opens`, `temp_mean_c`, `temp_max_c`, `temp_min_c`, `temp_std_c`, `temp_recovery_rate`, `rh_mean`, `rh_std`, `rh_max`, `product_volume_l`, `fill_ratio`, `leg_count`, `sensor_gap_hours`, `vibration_index` |
| Features dropped | `shipment_id`; the category codes `package_type`, `carrier_id`, `origin_zone` and `dest_zone`; the anonymous columns `feature_x1` to `feature_x3`. They showed no benefit in 5-fold cross-validation (PR-AUC 0.737 with and without them). |

### Analysis Tools Used

| Tool | Purpose |
|---|---|
| Python 3 | Programming language for data preparation, modelling, the replay program and the Function. |
| pandas and NumPy | Loading, cleaning and summarising the dataset. |
| scikit-learn | Logistic Regression, Random Forest and Gradient Boosting models, imputation, scaling, metrics and permutation importance. |
| Matplotlib | Charts for exploratory analysis and results. |
| MLflow (in Azure ML) | Tracks each training run, its parameters and metrics. |
| Azure ML notebooks | Runs the training code on cloud compute. |
| Cosmos DB Data Explorer | Inspects and queries the stored results and alerts. |
| HTML, JavaScript and SVG | Builds the interactive dashboard, hosted on Azure Static Web Apps and GitHub Pages. |

---

## III. Case Study

### Topic and Why It Was Chosen

**Topic:** predicting silent failures in vaccine shipments, using machine learning and a streaming cloud pipeline on Microsoft Azure.

This topic was chosen for five reasons.

- **Real-world impact.** Spoiled vaccines waste money and put patients at risk. A system that warns before a bad shipment is used has a clear social and economic value.
- **Fits cloud computing.** The problem naturally needs streaming ingestion, serverless processing, scalable storage, model hosting and alerts, so many cloud concepts can be shown in one project.
- **Fits data science.** It is an imbalanced classification problem where the decision threshold matters more than accuracy, which allows a real discussion of precision, recall and cost of errors.
- **Measurable results.** Model recall, alert latency and the number of shipments processed can all be measured and reported honestly.
- **Uncommon topic.** It is different from the usual web application or data warehouse projects.

### Problem Statement and Objectives

A distributor ships vaccines to many clinics. Spoilage is usually found only after delivery, and threshold alarms cannot detect silent failures. The distributor needs a system that receives shipment sensor data as it arrives, estimates the risk of silent failure, raises an alert when the risk is high, and keeps a record of every decision.

1. Build a cloud pipeline that ingests a stream of shipment records.
2. Train and compare machine learning models and register the best one.
3. Choose an alert threshold that catches at least 90% of failures.
4. Store raw data, scores and alerts, and measure how fast an alert is created.
5. Present shipment risk in a dashboard.

### Solution Architecture

![Architecture](docs/images/architecture.png)

*Figure 1. ColdChain Guardian architecture on Microsoft Azure.*

**Data flow:** a replay program sends shipment records to Event Hubs; the Azure Function is triggered, writes the raw batch to Blob Storage, scores each shipment with the trained model and gives it a status of OK, WARNING or CRITICAL; the result is saved in Cosmos DB and a CRITICAL shipment also creates an alert record. The model is trained, tracked and registered in Azure Machine Learning and a copy is bundled with the Function, so scoring needs no separate endpoint. The dashboard is hosted on Azure Static Web Apps.

### Methodology

#### Data preparation and splitting

The 8,000 shipments were split with stratified sampling into training (60%, 4,800), validation (20%, 1,600) and test (20%, 1,600) sets, so each keeps the same 19.7% failure rate. Missing values are filled with the training median inside the model pipeline, so no information from validation or test data leaks into training. The test set was used only once, for the final result.

![Class balance and correlation](docs/images/class_balance.png)

*Figure 2. Class balance of the target and correlation of each feature with silent failure.*

Transit time (correlation 0.45), peak temperature (0.44), number of door openings (0.40), temperature variability (0.39) and humidity variability (0.38) show the strongest relationship with failure: long, unstable and frequently opened shipments fail more often.

![Key features by class](docs/images/features_by_class.png)

*Figure 3. Distribution of four key features for healthy and failed shipments.*

#### Models, imbalance and threshold

Three models were compared: Logistic Regression (with feature scaling), Random Forest (300 trees) and Gradient Boosting (histogram-based, depth 4). All three use balanced class weights so that missing a failure is penalised more than a false alarm. The best model was selected by PR-AUC on the validation set. The alert threshold was then chosen on the validation set as the highest-precision threshold that still catches at least 90% of failures, because a missed silent failure costs more than an unnecessary inspection.

### Model Results

| Model | ROC-AUC | PR-AUC | Recall | Precision | F1 |
|---|---|---|---|---|---|
| Logistic Regression | 0.892 | 0.670 | 91.8% | 44.1% | 0.596 |
| Random Forest | 0.919 | 0.724 | 90.2% | 51.1% | 0.652 |
| **Gradient Boosting** | **0.919** | **0.744** | **92.4%** | **48.4%** | **0.635** |

*Table 1. Test-set performance of the three models (each at its validation-chosen threshold).*

Gradient Boosting was selected. At the chosen threshold of 0.30 it caught 291 of the 315 silent failures (recall 92.4%) and missed 24. The price is 310 false alarms among 1,285 healthy shipments (24.1%), so precision is 48.4%, roughly one false alarm for every true alarm. At the default threshold of 0.5 the same model has a precision of 55.9% but a recall of only 84.1%, which is why the threshold was tuned.

![ROC and precision-recall curves](docs/images/roc_pr_curves.png)

*Figure 4. ROC and precision-recall curves of the three models on the test set.*

<img src="docs/images/confusion_matrix.png" alt="Confusion matrix" width="380">

*Figure 5. Confusion matrix of the selected model on the test set.*

The most important features, measured by how much the PR-AUC drops when a feature is shuffled, are `temp_recovery_rate`, `rh_std`, `transit_days`, `temp_max_c` and `door_opens`. The temperature recovery rate is the single most important feature even though its simple correlation with failure is low (0.10). This points to a non-linear effect that a simple alarm threshold cannot capture.

<img src="docs/images/feature_importance.png" alt="Feature importance" width="520">

*Figure 6. Permutation feature importance of the selected model.*

### Cloud Pipeline Results

The 1,600 test shipments were streamed into Event Hubs and all 1,600 were scored and stored in Cosmos DB: 878 OK, 121 WARNING and 601 CRITICAL, which equals the 291 true and 310 false alarms of the model test. Each CRITICAL shipment created one alert record with the risk score, plain-language reasons and the alert latency (time from sending the event to creating the alert).

| Run | Latency range | Median | Alerts | Under 10 s |
|---|---|---|---|---|
| 1. After idle period (cold start) | 28.3 to 41.1 s | 36.5 s | 14 | 0 of 14 |
| 2. Function warm | 42 to 744 ms | 77 ms | 14 | 14 of 14 |
| 3. Function warm (batched reads) | 42 ms to 9.1 s | 4.4 s | 14 | 14 of 14 |
| 4. Function warm | 41 to 628 ms | 47 ms | 14 | 14 of 14 |
| **Runs 2 to 4 together** | 41 ms to 9.1 s | **72 ms** | 42 | 42 of 42 |

*Table 2. Alert latency measured from Cosmos DB records of four short test runs (live alerts only).*

With the Function warm, every alert was created in under 10 seconds and the median was 72 ms. After an idle period the first batch took 28 to 41 seconds because of the serverless cold start. During the first full run events waited for several minutes in Event Hubs before the Function consumed them; they were retained and then processed, and none were lost, which shows the value of the Event Hubs buffer. That first run is not used for the latency figures because its delay measures the waiting time, not the processing time.

### Discussion

- The model catches 92.4% of silent failures, which is far more than a threshold alarm can do, but about half of the alerts are false alarms. The system is therefore best used to decide which shipments get an extra inspection, not to reject shipments automatically.
- Serverless services made the pipeline cheap and quick to build, but the cold start adds delay after idle periods. An always-ready instance (Flex Consumption or Premium plan) would remove it at a higher cost.
- The latency is measured from the clock of the sending program to the clock of the Function, so it includes a small clock difference.
- The dataset is public and shipment-level, and the demo replays held-out shipments instead of reading live sensors.
- Secrets are kept in Function app settings. A production system should use Azure Key Vault with managed identities, and could send alert e-mails through Azure Logic Apps, which the Function already supports through a webhook setting.

---

## IV. Screenshots

The Azure portal screenshots (account setup, resource group, Function deployment, Cosmos DB alerts and latency query, Azure Machine Learning compute and notebook, Static Web Apps deployment) are in the written project report. The dashboard is shown below and runs live at the link at the top of this page.

![Dashboard](docs/images/dashboard.png)

*Figure 7. Risk dashboard: shipments scored, critical alerts, failures caught, false alarms, status chart and risk distribution.*

<img src="docs/images/risk_distribution.png" alt="Risk distribution" width="520">

*Figure 8. Distribution of the predicted risk for healthy and failed shipments, with the alert threshold.*

---

## V. Conclusion

ColdChain Guardian shows how cloud services and machine learning can turn cold chain monitoring from reactive to proactive. A Gradient Boosting model trained in Azure Machine Learning identified 92.4% of silent failures on unseen shipments, a group that threshold alarms cannot detect. The Azure pipeline of Event Hubs, Azure Functions, Blob Storage and Cosmos DB processed all 1,600 test shipments without loss, created alerts in a median of 72 ms when warm, and made the results available in a dashboard hosted on Azure Static Web Apps.

The project also gave practical lessons about the cloud: serverless services are cheap and quick to deploy but have a cold start; a managed event buffer protects data when processing is delayed; and a repeatable deployment script saves time when errors occur. The main limitation is that about half of the alerts are false alarms, so the system should guide extra inspections rather than reject shipments automatically.

### Future Scope

Future work includes alert e-mails through Azure Logic Apps, secrets in Azure Key Vault, scoring shipments while they are still in transit using time-series readings, explaining each alert with SHAP values, retraining when the data changes, and connecting real IoT devices through IoT Hub.

---

## VI. References

1. Kaggle shipment sensor dataset (file `shipment-sensor-dataset.csv`).
2. Microsoft. Azure for Students and Azure free account. azure.microsoft.com/free (accessed November 2026).
3. Microsoft Learn. Azure Event Hubs documentation. learn.microsoft.com/azure/event-hubs (accessed November 2026).
4. Microsoft Learn. Azure Functions documentation, Python developer guide. learn.microsoft.com/azure/azure-functions (accessed November 2026).
5. Microsoft Learn. Azure Cosmos DB documentation. learn.microsoft.com/azure/cosmos-db (accessed November 2026).
6. Microsoft Learn. Azure Machine Learning documentation (notebooks, MLflow tracking, model registry). learn.microsoft.com/azure/machine-learning (accessed November 2026).
7. Microsoft Learn. Azure Static Web Apps documentation. learn.microsoft.com/azure/static-web-apps (accessed November 2026).
8. Microsoft Learn. Azure CLI and Azure Cloud Shell documentation. learn.microsoft.com/cli/azure (accessed November 2026).
9. Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. Journal of Machine Learning Research, 12, 2825-2830. scikit-learn.org.
10. MLflow documentation. mlflow.org (accessed November 2026).
11. McKinney, W. (2010). Data Structures for Statistical Computing in Python. Proceedings of the 9th Python in Science Conference, 56-61.
12. Hunter, J. D. (2007). Matplotlib: A 2D Graphics Environment. Computing in Science and Engineering, 9(3), 90-95.

---

## Repository and how to run it

```
├── README.md                     # this case study
├── train.py                      # trains and compares the models, saves the model and results
├── replay_shipments.py           # streams shipments to Event Hubs (press Enter to inject a bad shipment)
├── function_app/                 # Azure Function (scoring.py, function_app.py) and the bundled model
├── azureml/                      # Azure ML notebook (train, track, register) and scoring script
├── deploy.sh                     # one-command Azure deployment (Cloud Shell)
├── redeploy_function.sh, make_env.sh, set_alert_url.sh, diagnose.py, export_from_cosmos.py
├── cleanup.sh                    # deletes everything that deploy.sh created
├── results/                      # metrics, model comparison, feature importance
└── docs/                         # dashboard (GitHub Pages) and images
```

**Train locally:** `pip install -r requirements.txt`, save the Kaggle file as `data/shipment-sensor-dataset.csv`, then `python train.py`.

**Deploy to Azure (Cloud Shell, with an Azure subscription):** `bash deploy.sh`, then `python replay_shipments.py --limit 30` (press Enter to inject a bad shipment), `python export_from_cosmos.py`, and `bash cleanup.sh` when finished.

The cloud environment was built on an Azure free account, so it may no longer be running. It can be recreated with `bash deploy.sh`. The code is released under the MIT license; the dataset is not included.
