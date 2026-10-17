# Review loop: iteration log

All reviews here are SIMULATED by rules, on synthetic data. The numbers show that
the loop works (draft, review, log, measure, change, measure again). They are not
evidence about how real clinicians behave. Not for clinical use.
v3 is different: I reviewed 20 drafts myself. I am not a clinician. The picks
were suggested by an AI assistant and confirmed by me. So v3 cannot be compared
with v1 and v2. With 20 reviews, one decision moves a rate by 5 points, so read
the rates as rough. 2 of 20 were approved (10%).
v4 was reviewed the same way as v3 (20 drafts, mostly the same episodes). 8 of 20
were approved (40%), 2 edited, 10 rejected. The wording fixes raised approvals
from 10% to 40%. Rejects stayed near half, and 9 of 10 are wrong_priority: the
model's own top reasons mostly lower risk for those patients. That is a queue
problem, not a wording problem. The wrong_priority rejects follow a rule I set
(reject when two of the three top reasons lower risk), so they show where the
queue disagrees with its own reasons, not what a clinician would do.
v5 was reviewed the same way, on the same 20 episodes. The totals match v4: 8
approved, 2 edited, 10 rejected, all 10 for wrong_priority. Under the totals, four
drafts changed. The language model fixed two that the template could not: the
abuse admission now has a safety plan, and the 12-versus-1-day conflict is gone.
It also made two new mistakes: it invented "suspected recurrence" for lung cancer
patients (twice in 20 drafts), and for a colon tumor stay it left out the action
for the tumor itself. It also broke two rules in small ways ("3 days after
discharge" and "within the next month"). The number guard missed both, because it
checks digits only and the 3 appears elsewhere in the note. The 10 rejects are
the same 10 episodes where at most one of the top three reasons raises risk. That
is the rule I set, so it is not independent proof. Next: put that rule in the
agent's risk gate and test it with a reviewer who did not write the rule.

Same 311 medium and high risk episodes in every version. Low-risk episodes (402)
get no draft: the risk gate.

| Version | What the draft looked like | Override rate | Reject rate | Top reject reasons | Next change |
|---|---|---|---|---|---|
| v1 | Generic template. No stated reasons, no citation. | 52.4% | 24.4% | too_generic 26, unsupported_claim 26 | State the model's top 3 reasons. Cite the discharge note. |
| v2 | States top 3 reasons (from SHAP). Cites the discharge note. | 28.0% | 10.6% | missing_context 16, too_generic 6, unsupported_claim 6 | Add chronic conditions and recent history from the note (v3). |
| v3 | Adds chronic conditions, recent history and the last discharge date from the note. | 90% (18 of 20) | 55% (11 of 20) | wrong_priority 9, missing_context 2 | Show only reasons that raise risk, fix display bugs, add the other-conditions line and reason for admission, spread the sample across more patients (v4). |
Override rate = share of drafts edited or rejected (not approved as written).
| v4 | Plan states only the reasons that raise risk. Adds the reason for admission and other active conditions when the note has them. | 60% (12 of 20) | 50% (10 of 20) | wrong_priority 9, missing_context 1 | A language model writes the plan so the actions fit the stay (for example COVID pneumonia). Decide whether the queue should only include episodes where at least two reasons raise risk (v5). |
| v5 | A language model (gpt-oss-20b on Groq) writes the plan from the discharge note, with rules and a guard against numbers that are not in the note. | 60% (12 of 20) | 50% (10 of 20) | wrong_priority 10 | Stop review rounds here. Move the priority rule into the agent's risk gate and test it with an independent reviewer. Fix: invented claims, time limits written as words, history line left out. |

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

  ## Notes assistant: first improvement loop (11 Oct 2026)

Same loop as above, applied to the notes assistant. Test case: one patient with 46 notes, question "Summarize the last 3 visits." I checked every answer against the real notes in the database, not only against the guard.

| Round | Instruction change | Result | Next change |
|---|---|---|---|
| 1 | First version: use only the notes, cite [n], say "The notes do not say." if the answer is missing. | Guard passed. Two of three visits were correct. Visit 1 said the admission was "related to" breast cancer, but the note said the reason was "not recorded" (the cancer was only listed as a chronic condition). | Take the admission reason only from the "Reason for admission" line. |
| 2 | Added the reason rule. | The reason was now correct, but the model dropped all citations. The guard flagged it: "no citation in the answer". | Require a [n] at the end of every bullet and sentence. |
| 3 | Strengthened the citation rule. | All three visits correct, cited, guard passed. | Wider check on 10 patients (done, see Round 4 below).


What this showed:
- The guard checks form (real citations, numbers found in the notes). It cannot check meaning. The wrong "related to" claim passed it.
- A fix for one problem can cause another. Round 2 fixed the reason and broke the citations, and the guard caught that.
- Checking against the real rows found the problem, not the guard.
- This is one patient and one run, so it is a first result, not a measured rate.

### Round 4: wider check on 10 patients

Same question, "Summarize the last 3 visits", on 10 patients picked at random with a fixed seed (30 visit summaries). The script `notes_assistant/check_many.py` writes each answer next to its source notes so they can be compared.

| Step | Result | Next change |
|---|---|---|
| First run | Guard passed 9 of 10. The one flag was a false alarm: the model labelled bullets "Visit 1, Visit 2, Visit 3" and the guard did not find "2" in the notes. Compared with the notes by an AI assistant: no invented claims in all 30 summaries. | Ignore "Visit N" labels in the number guard. Add two tests (labels ignored, a wrong count still rejected). |
| Second run | Guard passed 10 of 10. 11 tests pass. | Record the limits. |

Limits found: one answer left out an active condition the notes listed ("Shock"), and one used a discharge date next to the word "admission". The comparison was not done by an independent person, and 10 patients on one run is a small sample, so this is not a measured error rate.

## Care-plan drafts: sixth round, v6 (13 Oct 2026)

Same loop, same 20 episodes as v4 and v5, so the comparison is fair. The aim was to remove the problems the v5 review round showed.

Baseline before the fix (v5, 20 drafts): 4 had a condition word the note never used (for example "recurrence"), 2 wrote a time limit in words.

| Step | What I changed | Result |
|---|---|---|
| Try 1 | Told the model not to use a list of banned words. | Worse. The listed words ("worsen", "one day", "two days") appeared more. Naming a word in the prompt primed the model. |
| Try 2 | Removed the example words. Wrote positive rules: the only time limit is "within 7 days"; name conditions as the note lists them; take the admission reason only from the "Reason for admission" line. Added a code guard that blocks watch-words and time phrases not in the note. | The guard blocked 7 of 20 drafts on the first pass (13 of 20 saved). |
| Try 3 | Added retry with feedback: a blocked draft is sent back with the reason it was rejected, up to 3 tries. | 20 of 20 saved. 0 "None", 0 time words, 0 invented condition words. |
| Check | Compared every watch-word in the 20 drafts with its note. | One miss: "progresses" got past the guard because my stem was "progressi". Fixed the stem to "progress", regenerated that draft, checked again: 20 drafts, 0 bad words. |

Person review (v6, 20 drafts): 9 approved, 2 edited, 9 rejected, so 55% overridden. v5 was 60% (8 approved, 2 edited, 10 rejected). That is one draft of difference, so I do not claim an improvement in the headline number.

What changed is the kind of failure. All 9 v6 rejects are unsupported_claim. All 10 v5 rejects were wrong_priority. The invented words and time limits are gone. What is left is invented care steps that the note never mentions: a colonoscopy, a repeat echocardiogram, a blood count check, a laboratory panel, a pharmacy check, a wound check, a home health visit, medication reconciliation.

What this showed:
- A prompt rule is a request. A code check is a guarantee. The words and time limits were fixed by the code guard, not by the prompt.
- Naming banned words in a prompt makes them more likely. Say the rule in positive words.
- Retry with feedback raised how many drafts passed the guard from 13 of 20 to 20 of 20.
- The guard checks words, not meaning. It cannot see an invented test or treatment. Same limit as the notes assistant (limitation 18).
- When a note has few facts, the model fills the gap with a standard plan for the condition. Two heart failure drafts came out almost word for word the same.
- Two drafts said "reason for admission not recorded" when the note did record it. The model mixed up "Reason for admission" with "Diagnoses recorded this stay: none recorded". The v6 rule may have been over-applied.
- Several drafts explained the risk with the conditions and ignored the model's top reasons, or said "the high risk score" as if it were a reason.

Side findings, not about the drafts:
- The review page shows "days_since_last_discharge = None", which is confusing. It should say there was no earlier inpatient stay.
- The notes generator joins one entry wrongly: "Severe anxiety (panic) (finding; Sprain of ankle".
- To verify: in one episode (8530af29) the note says the last earlier discharge was 1 day before, while the model feature says 12 days. Not yet checked.

Limits:
- I am the reviewer, and I am not a clinician.
- This round, an AI assistant suggested a decision for each draft and I made the final choice, so the reject reasons are not an independent measure. The change in reason between v5 and v6 is a lead, not proof.
- Six of the 20 cases were used while tuning the prompt, so they are not a fair test. 14 were not tuned.
- 20 drafts is a small sample, and model output varies from run to run.

Where I stop, and what v7 would be:
- I stop at v6. The remaining failures need a clinician's judgement about what care is reasonable, and each further round gives smaller gains.
- v7 (planned, not built): a code check for named tests and services that are not in the note (echocardiogram, colonoscopy, blood count, pharmacy and so on); a check that "not recorded" matches the real "Reason for admission" line; shorter drafts when the note has few facts; an independent reviewer.

## Check on 20 new cases (16 Oct 2026)

After v6, I ran the final version once, with no changes to the prompt or the code, on 20 episodes it had not been tuned on. The aim was to see whether the fixes held on new cases.

How the 20 were picked (`data_gen/pick_new_cases.py`): at random with a fixed seed, from the 147 episodes that pass the risk gate and were not in the first 20 (139 were left). Same mix of risk bands as v6 (9 high, 11 medium), at most 3 episodes per patient. All 311 episodes come from only 19 patients, and the first 20 already covered them, so these are new episodes of the same patients, not new patients. They come from 9 of the 19.

| Step | Result |
|---|---|
| Drafts written | 20 of 20 saved, 0 failed. |
| Code check | Blocked the first draft in 7 of 20 (13 passed first time). The retry with feedback fixed all 7. None needed a third try. |
| Person review | 5 approved, 3 edited, 12 rejected, so 75% overridden. The first 20 were 55%. |

What the review showed:
- All 12 rejects were the same kind of mistake as in v6: tests, treatments or services the note never mentions (chest imaging, iron studies, physical therapy, oxygen needs, a home health assessment, contraception, diabetes education). One reject also said the reason for admission was "not recorded" when the note recorded it.
- The 3 edits were small: a stay-length remark ("short stay"), "advanced age" where the note gives no age description, and "being evaluated" for a condition the note only lists as suspected.
- The code check did its job. It stopped a wrong word or number in 7 first drafts. But it does not look for tests or treatments, so it could not stop the 12.

What this showed:
- The failure the check does not cover is still the main one (12 of 20 here, 9 of 20 in v6). It is the same problem, not a new one, and v7 above is still the right next step.
- I cannot say that 75% against 55% is a real difference. It is 20 cases, from the same patients, and a stricter or looser reading of one rule could move it. What I can say is that most drafts still needed a change.
- A result on cases the prompt was not tuned on is more honest than the first 20, which were used while tuning.

Built for this check:
- `llm_calls` table: every model call is saved with its prompt, raw answer, check flags and whether it passed.
- The review page now saves the corrected text of an edited draft, not only a summary.
- Results page (`app/eval_page.py`): override rate by round, reject reasons, what the code check caught.
- Dataset export (`data_gen/export_dataset.py`): one line per reviewed draft with prompt, draft, decision and corrected text. It wrote 20 lines for this set (5 approved, 3 edited, 12 rejected). It is too small, and reviewed by one non-clinician, to train a model on.

Limits:
- Same reviewer process as the first rounds: I am not a clinician, an AI assistant suggested each decision, and I confirmed them without changing any.
- New episodes of the same patients, so chronic conditions repeat.
- 20 drafts is a small sample, and model output varies from run to run.

I did not change the prompt or the code after seeing this result, and I am not building another version. The next step is the v7 check above, with an independent reviewer.
