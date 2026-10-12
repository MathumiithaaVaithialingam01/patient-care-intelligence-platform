"""Airflow DAG: the local pipeline, one task per step.

Trigger it by hand from the Airflow page. Each task retries twice.
Every task runs the project's own scripts with the project's .venv,
so Airflow's packages never touch the project's packages.
"""
import shlex
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT = Path(__file__).resolve().parent.parent


def run(command):
    """Go to the project folder, load env.sh (not in Git), then run the command."""
    return f"cd {shlex.quote(str(PROJECT))} && source env.sh && {command}"


with DAG(
    dag_id="care_pipeline",
    description="Vitals to Postgres, dbt star schema, checks, notes index, tests",
    start_date=datetime(2026, 10, 1),
    schedule=None,  # run by hand: a laptop is not on all day
    catchup=False,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=30)},
    tags=["patient-care"],
) as dag:
    simulate_vitals = BashOperator(
        task_id="simulate_vitals",
        bash_command=run(".venv/bin/python data_gen/simulate_vitals.py"),
    )
    load_vitals = BashOperator(
        task_id="load_vitals",
        bash_command=run(".venv/bin/python data_gen/load_vitals.py"),
    )
    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=run(".venv/bin/dbt run"),
    )
    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=run(".venv/bin/dbt test"),
    )
    build_notes_index = BashOperator(
        task_id="build_notes_index",
        bash_command=run(".venv/bin/python notes_assistant/build_index.py"),
    )
    run_tests = BashOperator(
        task_id="run_tests",
        bash_command=run(".venv/bin/python -m pytest tests -q"),
    )

    simulate_vitals >> load_vitals >> dbt_run >> dbt_test >> build_notes_index >> run_tests