# Methodology

How a raw decision log becomes an assessment, what is measured, what is assumed, and what the results cannot show.

**All data is synthetic.** The organisations and systems are fictional. Nothing here shows validity for real organisations.

## 1. Regulatory frame

Regulation (EU) 2024/1689 (AI Act), as amended by Regulation (EU) 2026/1744 (Digital Omnibus on AI).

| Obligation | Applies from |
|---|---|
| Prohibited practices (Art. 5) | 2 Feb 2025 |
| Transparency (Art. 50) | 2 Aug 2026 |
| High-risk, Annex III | 2 Dec 2027 |
| High-risk, Annex I | 2 Aug 2028 |

High-risk obligations do not apply yet, so the percentage is a **conformity gap** (readiness), not a legal violation.
The database field is still called `violation_probability` for compatibility.

## 2. Log to register

Lines are parsed as decisions, overrides or model updates. Every repair is counted in the agent trace.

- **Confidence** missing or outside 0..1: replaced by the system's median.
- **Version** missing: filled from the previous decision, else the next one.
- **Action** missing: `UNKNOWN`.
- **Exact duplicate lines:** dropped.
- **Overrides:** merged by decision id.
- An entry is *complete* only if version, decision id, action and timestamp were all in the raw line.

`updates_per_year = model updates * 365 / days in the log`. `confidence_shift` is the mean confidence of the last 15% of
decisions minus that of the first 15%.

## 3. Register to sliders

All sliders are clamped to 0..100 and rounded.

| Slider | Formula | Source |
|---|---|---|
| autonomy_level | 100 * auto_rate | log |
| human_oversight | 100 * (0.75 * review_rate + 0.25 * min(1, override_rate_of_reviewed / 0.10)) | log |
| data_sensitivity | 100 * mean_data_level / 2 (none 0, personal 1, sensitive 2) | log |
| transparency_level | 100 * explanation_rate | log |
| temporal_adaptivity | 60 * ln(1 + updates_per_year) / ln(53) + 40 * min(1, abs(confidence_shift) / 0.10) | log |
| bias_exposure | min(100, 500 * favourable_rate_gap), plus 10 for Financial or Health | log, or estimated |
| safety_impact | base + min(20, 5 * incident_rate * 200); base: Convenience 10, Financial 45, Health 80, Physical safety 95 | profile + log |
| logging_traceability | 100 * log_complete_rate | log |
| robustness_security | half log (incidents, confidence shift), half security checklist | log + checklist |
| documentation_completeness | share of 6 documents marked "yes" | checklist |
| impact_assessment_coverage | not done 0, partly done 50, done 100, not applicable 100 | checklist |

**Estimated values** are flagged in the slider basis and listed under `needs_input`:

- **Bias** without usable group data: 40, a neutral prior. If the system processes no personal data: 10, not applicable.
- **Checklist** answers missing: 50.

Checklist answers are self-declared and not verified.

### Profile inference (upload-only runs)

Without a profile, `users/governance/infer.py` guesses one from the system name and the action names. No LLM is used. The word lists are
in the dictionary `KEYWORDS` at the top of that file:

| Field | Words | Otherwise |
|---|---|---|
| Domain: finance | loan, credit, lend, mortgage, fraud, aml, payment, card, limit, bank | not provided |
| Domain: healthcare | patient, triage, clinic, sepsis, xray, radiolog, health, hospital, appointment, diagnos | |
| Domain: autonomous | lane, drive, vehicle, robot, drone, traffic, signal, warehouse, fleet, navigation | |
| Impact: Physical safety | lane, vehicle, robot, drone, traffic, emergency | not provided |
| Impact: Health | patient, sepsis, xray, triage | |
| Impact: Financial | loan, credit, lend, mortgage, fraud, aml, payment, card, bank | |
| Impact: Convenience | chatbot, faq, scheduler, information, maintenance | |
| Annex III 5(b) | loan; credit + limit; credit + scor | none, assumed |
| Annex III 5(d) | emergency + triage | |
| Annex III 2 | traffic + signal; road + traffic | |
| Annex I | vehicle, lane: motor vehicle. xray, radiolog, imaging, diagnos, sepsis: medical device. robot, machine: machinery | none, assumed |
| Art. 50 | chatbot, assistant, faq, bot, answered, escalated | no, assumed |
| Art. 5 | never looked for | no, assumed |

- **Domain vote:** a word in the system name gives 2 points, in an action 1 point. The winner needs a lead of 2 points. If a system's own
  words are unclear, the words of all systems in the same log are counted. If that is unclear too, the user is asked.
- **Impact area:** the table is checked from top to bottom; the first hit wins.
- **Matching:** words of up to 4 letters must match a whole word (`bot` is not found in `robot`), longer ones the start of a word. `triage`
  counts as a medical word only without a financial word next to it.
- **Never inferred:** documents, security and the impact assessment. Their indicators are 50, which is above every limit of 40, so Art. 11,
  15 and 27 cannot fire from an estimate. For Art. 15 this also hides the half that could be measured from the log.
- **Main risk:** names without a known word lead to "none, assumed" and so to a class that is too low. This happens for 2 of the 15 demo
  systems (see `INFERENCE_CHECK.md`). The report marks such a class as assumed.

A refinement uses the stored register values with the new answers, so it gives the same result as reading the log again.

## 4. Rules and conformity gap

`gap = 100 / (1 + exp(-(sum of fired weights - 2.0)))`

| Rule | Fires when | Weight |
|---|---|---|
| Art. 9 risk management | safety_impact >= 70 | 1.30 |
| Art. 14 human oversight | autonomy_level >= 70 and human_oversight < 50 | 1.20 |
| Art. 10 bias | bias_exposure >= 60 | 1.05 |
| Art. 15 robustness | robustness_security <= 40 | 1.00 |
| Art. 13 transparency | transparency_level < 45 | 0.95 |
| Art. 10 data governance | data_sensitivity >= 70 | 0.90 |
| Art. 27 FRIA | impact_assessment_coverage <= 40 | 0.90 |
| Art. 12 record-keeping | logging_traceability <= 40 | 0.85 |
| Art. 11 documentation | documentation_completeness <= 40 | 0.80 |
| Art. 72 monitoring | temporal_adaptivity >= 65 | 0.75 |

**Every threshold and weight is an assumption of this project.** The Act does not contain these numbers. With no rule
fired the gap is 11.92%, not 0%, because of the constant -2.0.

The rules are applied to every system, including those whose class carries no high-risk obligations. A "Minimal" system
can therefore show a large gap; read the gap together with the class.

## 5. EU AI Act class

The class comes from the profile, never from the sliders. First match wins: Art. 5 (Prohibited), Annex III (High-risk),
Annex I (High-risk), Art. 50 (Limited), else Minimal. Blank answers are reported as missing, not read as "yes". The class
assignments in the demo profiles are demo assumptions, not legal advice.

## 6. Models

- **Features:** 11 sliders and 3 domain columns. Rule flags, the risk score, the gap and the prohibited flag are excluded,
  because they are derived from, or used to build, the label.
- **Data:** 15,000 synthetic rows, split 70/15/15, stratified by tier and domain, seed 42.
- **Random Forest:** 5-fold grid search on the training split.
- **Tabular ResNet:** 3 residual blocks, AdamW, early stopping on the validation split.
- **Ensemble:** mean of both probability vectors.

Results on the 2,250 test rows, used once (`ml/artifacts/metrics.json`):

| Model | Accuracy | Macro-F1 |
|---|---|---|
| Majority class | 0.3564 | 0.1314 |
| Random Forest | 0.7342 | 0.7212 |
| ResNet | 0.8587 | 0.8585 |
| Ensemble | 0.8440 | 0.8423 |

**How to read this**

- The labels come from a formula. About 6% were shifted by one tier on purpose, and the underlying score also has noise.
  Accuracy shows how well the formula is recovered, not real-world validity.
- Without its noise, the formula itself matches its own labels in only about 86% of rows. The ResNet is at that ceiling.
- The ResNet alone beats the ensemble, because the weaker Random Forest pulls the average down. The equal-weight ensemble
  was fixed before the test results were known and was not changed afterwards.

## 7. SHAP

The explanation is the mean of TreeExplainer (Random Forest) and GradientExplainer (ResNet), in probability units of the
predicted tier. If GradientExplainer fails, KernelExplainer is used, then the Random Forest alone; the method is recorded
in every item. SHAP explains the model, not the law or the cause of a risk.

## 8. Agents

Supervisor, DataQuality and Assessment agents run before the existing chain
`risk_classifier -> compliance_engine -> agentic_ai_explainer`. They are fixed rules, not learned and not LLM-based. A
failed step is retried once. Groq, if configured, only writes the summary text. All stored numbers come from the code,
but the LLM text itself is not checked, so trust the numeric fields over it.

## 9. Limitations

- **The ML tier and the baseline formula often disagree:** they match for only 2 of the 15 demo systems. The training
  labels use different weights and a rescaled score. On all 15 systems the ensemble matches the label formula, so the
  difference lies in the two formulas, not in a model error.
- **The tier and the gap answer different questions.** The appointment bot has tier "minimal" and a gap of 88%.
- **The demo systems are unusual inputs:** 11 of 15 are further from their nearest training row than 99% of sampled training
  rows are from theirs. Class probabilities there may be overconfident.
- **Bias is an estimate** for 8 of the 15 systems, measured from two groups for 4, and not applicable for 3.
- **Few decisions:** about 1,000 per system over 6 months, 0 to 15 incidents each. Small rates are uncertain, and no
  confidence intervals are given.
- **Class assignments, thresholds and weights are assumptions** that need legal and domain review.

## 10. Web pages

The assessment page runs the same agents as `assess_logs`, always without an LLM. Unmeasured bias uses the neutral value 40. The four
extra indicators come from the log and, if given, the profile, so there are no sliders. The SHAP bars are relative to the predicted tier: a bar that
supports "minimal" points to lower risk. Colours of the conformity gap use the status limits (45 and 75).
