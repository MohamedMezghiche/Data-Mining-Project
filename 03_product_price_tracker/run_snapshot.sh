#!/usr/bin/env bash
# Hourly job: take one Ceneo snapshot, then refresh the processed data, the
# tracking figures and reports/daily_report.md. Model retraining (modeling.py,
# ~1 min) is deliberately not part of the hourly job - run it manually/weekly.
#   5 * * * * /path/to/repo/03_product_price_tracker/run_snapshot.sh
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$PROJECT_DIR")"
PYTHON="$REPO_DIR/.venv/bin/python"
LOG="$PROJECT_DIR/data/raw/cron.log"
mkdir -p "$PROJECT_DIR/data/raw"
{
  "$PYTHON" "$PROJECT_DIR/src/scraper.py" "$@"
  for step in cleaning features tracking report; do
    "$PYTHON" "$PROJECT_DIR/src/$step.py" > /dev/null
  done
  echo "$(date '+%Y-%m-%d %H:%M:%S') INFO processed data and reports refreshed"
} >> "$LOG" 2>&1
