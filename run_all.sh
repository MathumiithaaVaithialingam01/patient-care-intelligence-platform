#!/bin/bash
# Runs the whole data pipeline in order and stops at the first failure.
#   bash run_all.sh             -> local Postgres only
#   bash run_all.sh snowflake   -> also loads and builds on Snowflake
set -eo pipefail
cd "$(dirname "$0")"
source env.sh

PY=.venv/bin/python
DBT=.venv/bin/dbt

step() { echo; echo "=== $1 ==="; }

step "1. Simulate vitals"
$PY data_gen/simulate_vitals.py

step "2. Load vitals into Postgres"
$PY data_gen/load_vitals.py

step "3. Build the star schema on Postgres (dbt run)"
$DBT run

step "4. Check it (dbt test)"
$DBT test

if [ "${1:-}" = "snowflake" ]; then
  step "5. Copy raw tables to Snowflake"
  $PY data_gen/load_to_snowflake.py

  step "6. Build the star schema on Snowflake"
  $DBT run --target snowflake

  step "7. Check it on Snowflake"
  $DBT test --target snowflake
fi

step "8. Build the notes search index"
$PY notes_assistant/build_index.py

step "9. Run the tests"
$PY -m pytest tests -v

echo
echo "All steps finished."