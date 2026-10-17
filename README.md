# Patient Care Intelligence Platform

A readmission risk model feeds an AI that drafts care plans. A person approves, edits or rejects each draft and says why, and I measured how the drafts improved over four review rounds on the same 20 cases, then checked the final version on 20 new cases. It runs on **synthetic data** (Synthea): visit records and simulated wearable vitals flow into a star schema, and every decision is recorded and measured.

> Synthetic data only. Not for clinical use.

**Status: complete.** See "What is built" below.

Details: [how the drafts improved, round by round](docs/fde_iteration_log.md) · [24 known limitations](docs/limitations.md)

## The idea

Two loops in one project:

- **Human in the loop:** a person approves, edits or rejects each draft and says why.
- **Improvement loop:** measure how often drafts get changed, find the cause, fix it, measure again.

![Share of drafts a person had to change, by review round, and on 20 new cases](docs/results_chart.png)

On 20 new cases the result was weaker: 15 of 20 drafts needed a change (75%, against 55% on the first 20). Almost all were the same mistake, tests, treatments or services the note never mentions. The code check I built does not look for these, so that is the next fix. Details: [limitations, item 24](docs/limitations.md).

## Architecture

All boxes are built. The AWS parts (DynamoDB, Lambda, S3) are a small demo that is removed after use. The "Care agent" box is the agent part. The "HUMAN IN THE LOOP" box is where a person decides. The "FDE improvement loop" box is the measure-fix-measure part. The "Notes assistant" box answers questions from one patient's discharge notes and shows a warning when its checks fail. The "Airflow DAG" box runs the pipeline steps in order.

```mermaid
flowchart TD
    S1["Synthea synthetic data"] --> PG[("PostgreSQL")]
    S2["Vitals simulator (random)"] --> PG
    PG --> M["Risk model: XGBoost + SHAP (classic ML)"]
    M --> SC["Risk score, band, top reasons"]
    SC --> G

    subgraph AGENT["Care agent (LangGraph, agentic AI)"]
        G{"Risk gate"} -->|"enough reasons raise risk"| W["Draft writer: language model (GenAI)"]
        G -->|"skipped"| SK["No draft"]
        W --> H{"HUMAN IN THE LOOP: person approves, edits or rejects"}
        H --> SV["Save draft and decision"]
    end

    SV --> D[("Decisions recorded")]
    D --> L["FDE improvement loop: measure override rate, find cause, fix, measure again"]
    L -.->|"better writer or rules"| W

    subgraph NOTES["Notes assistant (retrieval + language model)"]
        N1["Discharge notes"] --> N2["Embeddings + FAISS index (on the laptop)"]
        N2 --> N3["Search one patient's notes"]
        N3 --> N4["Language model answers with citations"]
        N4 --> N5{"Guards: real citations, numbers found in the notes"}
        N5 -->|"pass"| N6["Cited answer + source notes for a person"]
        N5 -->|"fail"| N7["Warning: not verified"]
    end
    PG --> N1

    PG --> DBT["dbt star schema + 16 tests (runs on Postgres and Snowflake)"]
    PG -->|"load script with retries"| SF[("Snowflake")]
    SF --> DBT
    S2 --> DDB[("DynamoDB")]
    DDB --> LAM["Lambda export"]
    LAM --> S3[("S3")]
    S3 --> SF

    AF["Airflow DAG: 10 tasks, 2 retries each, optional Snowflake branch"]
    AF -.->|"runs: vitals load, dbt, Snowflake load, notes index, tests"| PG

    
    classDef human stroke-width: 4px
    class H human
```


## What is built

| Part | Status |
|---|---|
| Synthea data loaded into PostgreSQL (patients, providers, visits, conditions, notes) | Done |
| Readmission label checked and corrected (transfers merged into one stay: 30.9% to 25.1%) | Done |
| Risk model with point-in-time features, patient-grouped validation, SHAP reasons | Done |
| Risk bands (actual readmission rate: low 4.7%, medium 46.3%, high 58.3%) | Done |
| Review page in Streamlit (approve / edit / reject with a reason, and the corrected text) | Done |
| Review loop, rounds v1 to v6, with override rate per round | Done |
| Call log: every language-model call saved with its prompt, answer and check result | Done |
| Results page in Streamlit (override rate by round, reject reasons, what the code check caught) | Done |
| Export of reviewed drafts as a JSONL file (prompt, draft, decision, corrected text) | Done |
| Care agent in LangGraph: load, risk gate, draft, pause for a person, save | Done (first version) |
| Care agent page in Streamlit (approve / edit / reject on the page) | Done |
| Vitals simulator (random readings, to test the pipeline) | Done |
| Star schema in dbt on local Postgres, with 16 passing tests | Done |
| Snowflake: raw tables loaded, same star schema built there, same 16 tests pass | Done |
| Retries, a failure log and automatic tests for the loaders | Done |
| AWS demo (DynamoDB, Lambda, S3) | Built and tested once (14 Oct 2026). 2,000 simulated vitals readings went from a DynamoDB table through a Lambda export to a file in S3 and into Snowflake, with matching counts (2,000) at every step. It is a small demo run by hand, not a live stream, and the cloud resources are removed after the demo. RDS is optional and not built. Bedrock is dropped: Groq is the language model. |
| Notes assistant: per-patient FAISS search, cited answers, citation and number guards, Streamlit page | Done |
| Orchestration: Airflow DAG (10 tasks, 2 retries each, optional Snowflake branch) and a one-command `run_all.sh` | Done |

## What is AI here, honestly

- **Risk model:** classic machine learning (XGBoost), not generative AI.
- **Drafts v1 to v4:** written by a template.
- **Drafts v5 and v6:** written by a language model (gpt-oss-20b on Groq). v5 has a guard that blocks numbers not found in the note. v6 adds a guard for condition and time words that are not in the note, and retries a blocked draft with the reason it was rejected.
- **Agent:** a LangGraph workflow with a real pause for a human.
- **Notes assistant:** a language model (gpt-oss-20b on Groq) writes answers from one patient's discharge notes. The search that picks the notes is FAISS with a small embedding model: it finds similar text and writes nothing. The checks on the answer (real citations, numbers found in the notes) are plain code with tests, not AI.  Snowflake's built-in search (Cortex) is not available on a trial account, so the search runs on the laptop with FAISS instead.

## Review loop results

20 reviews per round, reviewed by the project author (not a clinician). The rates are rough.

| Round | Writer | Override rate (edited + rejected) |
|---|---|---|
| v3 | template | 90% |
| v4 | template, text fixed | 60% |
| v5 | language model | 60% |
| v6 | language model, word guard and retry | 55% |
| v6, 20 new cases | language model, word guard and retry (unchanged) | 75% |

v6 removed the invented condition words and time limits. The headline rate barely moved (60% to 55%), because what is left is invented care steps, such as a test the note never mentions. The full rounds, causes and fixes are in `docs/fde_iteration_log.md`.

v1 and v2 were simulated reviewers, so they only show that the pipeline works. The rounds are not independent evidence: the author set one of the reject rules. A fresh test with an independent reviewer is still needed.

## The risk gate

The agent drafts a plan only if at least two of the top three reasons raise risk. This skips 164 of 311 medium and high episodes (53%). The drafted group had a 58.5% real readmission rate and the skipped group 46.3%. So the gate **saves reviewer work, but it is not a safety filter**: 47% of the real readmissions were in the skipped group.

## Star schema (dbt)

- Dimensions: `dim_patient`, `dim_provider`
- Facts: `fact_encounters` (visits), `fact_episodes` (hospital stays with features, score and real outcome), `fact_vitals` (readings)

The same models and the same 16 tests run on local Postgres and on Snowflake. dbt picks the right raw schema from the target (`--target snowflake`).

## How to run (current setup)

```
source env.sh                          # database and Snowflake settings (not in Git)
read -s GROQ_API_KEY; export GROQ_API_KEY   # for v5 and v6 drafts and the notes assistant; type the key at the hidden prompt
python data_gen/simulate_vitals.py     # makes the random vitals file
python data_gen/load_vitals.py         # loads it into Postgres (retries, row check)
dbt run                                # builds the star schema on Postgres
dbt test                               # runs the 16 checks
python data_gen/load_to_snowflake.py   # copies raw tables to Snowflake (key file login)
dbt run --target snowflake             # builds the star schema on Snowflake
dbt test --target snowflake            # runs the 16 checks on Snowflake
python notes_assistant/build_index.py  # builds the FAISS search index from the notes (needed for the notes tests and page)
python -m streamlit run app/eval_page.py         # results page
python data_gen/export_dataset.py                # writes exports/review_dataset.jsonl
python -m pytest tests -v              # tests for the retry and failure log, and the notes assistant
python -m streamlit run app/review_queue.py      # review page
python -m streamlit run app/agent_page.py        # agent page with a human pause
python -m streamlit run app/notes_page.py        # notes assistant page
python agent/care_agent.py <episode id start>    # agent in the terminal
```

Failures from the loaders are written to `logs/failures.log` (not in Git). Snowflake login uses a key file kept outside the project folder; its path is set in `env.sh`.

On a fresh database, run `psql -p 5433 -d patientcare_test -f sql/add_call_log.sql` once to create the call-log table and the corrected-text column.

Setup details for the first data load will be added.

## Orchestration (Airflow)

The pipeline runs as an Airflow DAG (`dags/care_pipeline.py`) with 10 tasks: simulate vitals, load vitals, dbt run, dbt test, build the notes index, run the tests, and an optional Snowflake branch (load the raw tables, then dbt run and dbt test on Snowflake). The Snowflake branch runs only when the box `run_snowflake` is ticked on the Trigger form, so the DAG still works without the trial account. Each task retries twice. It runs when I trigger it from the Airflow page. There is no schedule, because it runs on a laptop that is not on all day.

Airflow lives in its own virtual environment outside the project, so its packages cannot break the project's packages. To start it, in a second terminal, from the project folder:

```
export PATH="$HOME/airflow-venv/bin:$PATH"
export AIRFLOW_HOME=~/airflow
export AIRFLOW__CORE__DAGS_FOLDER="$(pwd)/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__API__HOST=127.0.0.1
airflow standalone
```

Then open http://localhost:8080, log in (the first start generates a local login and stores it in `~/airflow`, outside Git), and trigger `care_pipeline`.

This is a single-machine development setup, not a production one (Airflow's own docs say `standalone` is for development only). `bash run_all.sh` runs the same steps in one command without Airflow.

## Limitations

The full list is in `docs/limitations.md`. The main ones:

- All data is synthetic, and a few patients dominate (10 patients account for 175 of 181 readmissions).
- The risk score is a ranking, not a probability.
- The vitals are random and carry no real signal.
- The review rounds are small and done by a non-clinician.
- The risk gate is a workload control, not a safety filter.
- Snowflake is a personal trial setup (high-privilege role, key file on the laptop), not how a company would run it.
- This is a portfolio project, not a medical product.
- On 20 new episodes (of the same patients) the final version scored worse: 75% edited or rejected, against 55% on the first 20.