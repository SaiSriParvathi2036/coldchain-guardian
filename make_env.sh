#!/usr/bin/env bash
# Rebuilds the .env file (connection details) from your existing Azure resources.
# Use this after Cloud Shell was reset:   echo 951793 > .suffix ; bash make_env.sh
set -euo pipefail
cd "$(dirname "$0")"
RG="${RG:-coldchain-rg}"
SUFFIX="$(cat .suffix)"
NS="coldchain-ns-$SUFFIX"; ST="coldchainst$SUFFIX"; COSMOS="coldchain-cosmos-$SUFFIX"; FUNC="coldchain-func-$SUFFIX"
EH_CONN="$(az eventhubs namespace authorization-rule keys list -g "$RG" --namespace-name "$NS" --name RootManageSharedAccessKey --query primaryConnectionString -o tsv)"
ST_CONN="$(az storage account show-connection-string -g "$RG" -n "$ST" --query connectionString -o tsv)"
COSMOS_ENDPOINT="$(az cosmosdb show -g "$RG" -n "$COSMOS" --query documentEndpoint -o tsv)"
COSMOS_KEY="$(az cosmosdb keys list -g "$RG" -n "$COSMOS" --query primaryMasterKey -o tsv)"
cat > .env << ENVEOF
RG=$RG
FUNC=$FUNC
COSMOS=$COSMOS
EVENTHUB_CONN='$EH_CONN'
COSMOS_ENDPOINT=$COSMOS_ENDPOINT
COSMOS_KEY=$COSMOS_KEY
ST_CONN='$ST_CONN'
ENVEOF
echo ".env rebuilt for suffix $SUFFIX"
