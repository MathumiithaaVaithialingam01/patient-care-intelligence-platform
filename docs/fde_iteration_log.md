# Review loop: iteration log

All reviews here are SIMULATED by rules, on synthetic data. The numbers show that
the loop works (draft, review, log, measure, change, measure again). They are not
evidence about how real clinicians behave. Not for clinical use.
v3 is different: I reviewed 20 drafts myself. I am not a clinician. The picks
were suggested by an AI assistant and confirmed by me. So v3 cannot be compared
with v1 and v2. With 20 reviews, one decision moves a rate by 5 points, so read
the rates as rough. 2 of 20 were approved (10%).

Same 311 medium and high risk episodes in every version. Low-risk episodes (402)
get no draft: the risk gate.

| Version | What the draft looked like | Override rate | Reject rate | Top reject reasons | Next change |
|---|---|---|---|---|---|
| v1 | Generic template. No stated reasons, no citation. | 52.4% | 24.4% | too_generic 26, unsupported_claim 26 | State the model's top 3 reasons. Cite the discharge note. |
| v2 | States top 3 reasons (from SHAP). Cites the discharge note. | 28.0% | 10.6% | missing_context 16, too_generic 6, unsupported_claim 6 | Add chronic conditions and recent history from the note (v3). |
| v3 | Adds chronic conditions, recent history and the last discharge date from the note. | 90% (18 of 20) | 55% (11 of 20) | wrong_priority 9, missing_context 2 | Show only reasons that raise risk, fix display bugs, add the other-conditions line and reason for admission, spread the sample across more patients (v4). |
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
- All 311 v3 drafts come from only 19 patients. Six lung-cancer patients
  account for 76% of them. The 20 reviewed drafts are a small sample.