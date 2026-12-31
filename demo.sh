#!/usr/bin/env bash
set -euo pipefail
url=${FARM_URL:-http://127.0.0.1:8081}/tasks
id=$(curl -fsS "$url" -H 'Content-Type: application/json' -d '{
 "agent":"offer",
 "text":"Plusnet Full Fibre 500 offers 500 Mbps download and 75 Mbps upload for £27.99 a month on a 24-month contract. No activation fee. Monthly price increases by £3 every April."
}' | jq -er .id)
echo "$url/$id"
for i in $(seq 1 150); do
  result=$(curl -fsS "$url/$id")
  case $(echo "$result" | jq -r .status) in
    done) echo "$result" | jq .
          echo "$result" | jq -e '.result == {"provider":"Plusnet","download_mbps":500,"upload_mbps":75,"monthly_price_pence":2799,"contract_months":24,"activation_fee_pence":0,"annual_increase_pence":300}' >/dev/null || { echo 'Unexpected model output'; exit 1; }
          echo 'PASS 7/7'; exit 0 ;;
    failed) echo "$result"; exit 1 ;;
  esac
  sleep 1
done
echo 'Timed out. Check task URL above.'
exit 1
