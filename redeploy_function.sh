#!/usr/bin/env bash
# Re-uploads the Function code only (about 3 minutes) and restarts it.
set -euo pipefail
cd "$(dirname "$0")"
source .env
rm -f function.zip
(cd function_app && zip -rq ../function.zip . -x '*__pycache__*' -x 'tests/*')
az functionapp deployment source config-zip -g "$RG" -n "$FUNC" --src function.zip --build-remote true -o none
az functionapp restart -g "$RG" -n "$FUNC"
echo "Function redeployed and restarted. Wait 2 minutes, then run: python diagnose.py"
