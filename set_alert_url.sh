#!/usr/bin/env bash
# After creating the Logic App (README step 5), give its URL to the Function:
#   bash set_alert_url.sh "https://prod-xx.centralindia.logic.azure.com/workflows/....."
set -euo pipefail
cd "$(dirname "$0")"
source .env
az functionapp config appsettings set -g "$RG" -n "$FUNC" --settings "LOGICAPP_URL=$1" -o none
echo "Alert emails are now switched on."
