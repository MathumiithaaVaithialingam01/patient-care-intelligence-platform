# Patient Care Intelligence Platform

I'm building this to learn data engineering and applied AI by taking one project all the way from raw data to a decision that a person signs off on. It's a work in progress, so this page will keep changing.

A patient care platform built on **synthetic data** (Synthea). It brings visit records and wearable vitals into a warehouse, predicts 30-day readmission risk, drafts a care plan that cites its sources, and pauses for a clinician to approve, edit or reject it. Every decision is recorded.

> Synthetic data only. Not for clinical use.

**Status:** work in progress.

## Goal

Build a complete data-to-decision loop with a human in it:
1. Collect and clean patient data (data engineering)
2. Predict readmission risk and explain it (ML)
3. Draft a care plan with sources that can be checked (GenAI, RAG)
4. Run the steps in one workflow that pauses for a person (agentic AI, human-in-the-loop)
5. Record every decision and measure how people use it (forward deployed engineering)

## Planned stack

Python, PostgreSQL (AWS RDS), DynamoDB, S3, Snowflake, dbt, XGBoost, SHAP, AWS Bedrock, Pydantic, LangGraph, Streamlit, pytest.

## How to run

Coming soon.

## Limitations

- All data is synthetic.
- Any clinician reviews are simulated.
- This is a learning and portfolio project, not a medical product.