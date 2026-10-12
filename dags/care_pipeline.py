"""Airflow DAG: the pipeline, one task per step.

Trigger it by hand from the Airflow page. Each task retries twice.
Every task runs the project's own scripts with the project's .venv,
so Airflow's packages never touch the project's packages.

The Snowflake steps are a side branch. They run only when the box
"run_snowflake" is ticked on the Trigger form (default: off), so the
DAG still works when the Snowflake trial is not available.
"""
import shlex
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.python import ShortCircuitOperator
from airflow.sdk import DAG, Param

PROJECT = Path(__file__).resolve().parent.parent


def run(command):
    """Go to the project folder, load env.sh (not in Git), then run the command."""
    return f"cd {shlex.quote(str(PROJECT))} && source env.sh && {command}"


def snowflake_wanted(params, **_):
    """True only when the Trigger form's run_snowflake box is ticked."""
    return bool(params["run_snowflake"])


with DAG(
    dag_id="care_pipeline",
    description="Vitals to Postgres, dbt star schema, notes index, tests; optional Snowflake branch",
    start_date=datetime(2026, 10, 1),
    schedule=None,  # run by hand: a laptop is not on all day
    catchup=False,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=30)},
    params={
        "run_snowflake": Param(
            False,
            type="boolean",
            description="Also copy the raw tables to Snowflake and build the star schema there",
        )
    },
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

    # optional side branch: Snowflake
    snowflake_gate = ShortCircuitOperator(
        task_id="snowflake_gate",
        python_callable=snowflake_wanted,
    )
    load_to_snowflake = BashOperator(
        task_id="load_to_snowflake",
        bash_command=run(".venv/bin/python data_gen/load_to_snowflake.py"),
    )
    dbt_run_snowflake = BashOperator(
        task_id="dbt_run_snowflake",
        bash_command=run(".venv/bin/dbt run --target snowflake"),
    )
    dbt_test_snowflake = BashOperator(
        task_id="dbt_test_snowflake",
        bash_command=run(".venv/bin/dbt test --target snowflake"),
    )

    simulate_vitals >> load_vitals >> dbt_run >> dbt_test
    dbt_test >> build_notes_index >> run_tests
    dbt_test >> snowflake_gate >> load_to_snowflake >> dbt_run_snowflake >> dbt_test_snowflake