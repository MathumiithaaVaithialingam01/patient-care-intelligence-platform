# Review loop: iteration log

All reviews here are SIMULATED by rules, on synthetic data. The numbers show that
the loop works (draft, review, log, measure, change, measure again). They are not
evidence about how real clinicians behave. Not for clinical use.

Same 311 medium and high risk episodes in every version. Low-risk episodes (402)
get no draft: the risk gate.

| Version | What the draft looked like | Override rate | Reject rate | Top reject reasons | Next change |
|---|---|---|---|---|---|
| v1 | Generic template. No stated reasons, no citation. | 52.4% | 24.4% | too_generic 26, unsupported_claim 26 | State the model's top 3 reasons. Cite the discharge note. |
| v2 | States top 3 reasons (from SHAP). Cites the discharge note. | 28.0% | 10.6% | missing_context 16, too_generic 6, unsupported_claim 6 | Add chronic conditions and recent history from the note (v3). |

Override rate = share of drafts edited or rejected (not approved as written).

## How it is measured
- Every draft is stored in `draft_plans` with its version, risk score and citations.
- Every clinician action is stored in `review_decisions`: approve, edit, or reject
  with a required reason.
- `data_gen/plot_override_rate.py <version>` draws the chart for any version.

## Known limits
- Reviewer behaviour is a set of rules written by me, so the size of the drop
  reflects those rules.
- Risk scores are a ranking, not probabilities. Out-of-fold, patient-grouped.
- About 10 patients hold most readmissions in this synthetic data.