#!/usr/bin/env bash
# ColdChain Guardian - one-command Azure deployment
# Run in Azure Cloud Shell (Bash):   bash deploy.sh
# Optional: choose another region:   LOC=southindia bash deploy.sh
set -euo pipefail
cd "$(dirname "$0")"

LOC="${LOC:-centralindia}"
RG="${RG:-coldchain-rg}"
if [ -f .suffix ]; then SUFFIX="$(cat .suffix)"; else SUFFIX="$(printf '%06d' $(( (RANDOM * 32768 + RANDOM) % 1000000 )))"; echo "$SUFFIX" > .suffix; fi
NS="coldchain-ns-$SUFFIX"
ST="coldchainst$SUFFIX"
COSMOS="coldchain-cosmos-$SUFFIX"
FUNC="coldchain-func-$SUFFIX"
ML="coldchain-ml"

say() { echo; echo "==> $*"; }

say "Registering resource providers (first-time students only, safe to repeat)"
for p in Microsoft.EventHub Microsoft.DocumentDB Microsoft.Web Microsoft.Storage Microsoft.MachineLearningServices Microsoft.Insights Microsoft.OperationalInsights; do
  az provider register --namespace "$p" --only-show-errors -o none || true
done

say "1/7 Resource group ($RG in $LOC)"
az group create -n "$RG" -l "$LOC" -o none

say "2/7 Event Hubs (receives the shipment stream)"
az eventhubs namespace create -g "$RG" -n "$NS" -l "$LOC" --sku Basic -o none
az eventhubs eventhub create -g "$RG" --namespace-name "$NS" -n shipments --partition-count 2 --retention-time-in-hours 1 --cleanup-policy Delete -o none
EH_CONN="$(az eventhubs namespace authorization-rule keys list -g "$RG" --namespace-name "$NS" --name RootManageSharedAccessKey --query primaryConnectionString -o tsv)"

say "3/7 Storage account + raw-data container (data lake)"
az storage account create -g "$RG" -n "$ST" -l "$LOC" --sku Standard_LRS --allow-blob-public-access false -o none
ST_CONN="$(az storage account show-connection-string -g "$RG" -n "$ST" --query connectionString -o tsv)"
az storage container create --connection-string "$ST_CONN" -n raw-data -o none

say "4/7 Cosmos DB serverless (takes 5-10 minutes, please wait)"
az cosmosdb create -g "$RG" -n "$COSMOS" --capabilities EnableServerless --locations regionName="$LOC" failoverPriority=0 isZoneRedundant=False -o none
az cosmosdb sql database create -g "$RG" -a "$COSMOS" -n coldchain -o none
for c in shipments alerts; do
  az cosmosdb sql container create -g "$RG" -a "$COSMOS" -d coldchain -n "$c" -p /shipment_id -o none
done
COSMOS_ENDPOINT="$(az cosmosdb show -g "$RG" -n "$COSMOS" --query documentEndpoint -o tsv)"
COSMOS_KEY="$(az cosmosdb keys list -g "$RG" -n "$COSMOS" --query primaryMasterKey -o tsv)"

say "5/7 Function App"
az functionapp create -g "$RG" -n "$FUNC" -s "$ST" --consumption-plan-location "$LOC" \
  --runtime python --runtime-version 3.11 --functions-version 4 --os-type linux -o none
az functionapp config appsettings set -g "$RG" -n "$FUNC" -o none --settings \
  "EventHubConnection=$EH_CONN" "STORAGE_CONN=$ST_CONN" "COSMOS_ENDPOINT=$COSMOS_ENDPOINT" "COSMOS_KEY=$COSMOS_KEY"

say "6/7 Deploying the Function code (model is bundled inside)"
rm -f function.zip
(cd function_app && zip -rq ../function.zip . -x '*__pycache__*' -x 'tests/*')
az functionapp deployment source config-zip -g "$RG" -n "$FUNC" --src function.zip --build-remote true -o none

say "7/7 Azure Machine Learning workspace (for training + model registry)"
az extension add -n ml -y --only-show-errors >/dev/null 2>&1 || true
az ml workspace create -n "$ML" -g "$RG" -l "$LOC" -o none || echo "   (ML workspace step failed - you can create it in the portal instead)"

cat > .env << ENVEOF
RG=$RG
FUNC=$FUNC
COSMOS=$COSMOS
EVENTHUB_CONN='$EH_CONN'
COSMOS_ENDPOINT=$COSMOS_ENDPOINT
COSMOS_KEY=$COSMOS_KEY
ST_CONN='$ST_CONN'
ENVEOF

echo
echo "=========================================================="
echo " DONE. Resource group: $RG   Function app: $FUNC"
echo " Connection details were saved to .env (keep it private!)"
echo
echo " NEXT:"
echo "   pip install --user azure-eventhub azure-cosmos"
echo "   python replay_shipments.py        # starts the live stream"
echo "   (press ENTER while it runs to inject a BAD shipment)"
echo "=========================================================="
