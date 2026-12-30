#!/usr/bin/env bash
# Deletes EVERYTHING created by deploy.sh (stops all charges). Run when the project is finished.
set -euo pipefail
cd "$(dirname "$0")"
RG="${RG:-coldchain-rg}"
read -r -p "Delete resource group '$RG' and everything in it? (yes/no) " ans
if [ "$ans" = "yes" ]; then az group delete -n "$RG" --yes --no-wait && echo "Deletion started."; else echo "Cancelled."; fi
