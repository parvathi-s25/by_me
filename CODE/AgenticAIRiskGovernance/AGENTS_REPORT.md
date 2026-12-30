# Agents report

What each agent does, how it decides, and what happened when the 15 demo systems were run with their profile files (30 Dec 2026, no LLM, nothing saved).

The agents are plain Python classes with fixed rules. They run in this order:

`Supervisor -> Data Quality -> Assessment -> risk_classifier -> compliance_engine -> agentic_ai_explainer -> Supervisor`

Every step adds an entry to `agent_trace` (time, agent, step, decision, reason, short input summary). The report page shows this
trace to every logged-in user.

## Supervisor

| | |
|---|---|
| Purpose | Runs all steps in order and gives the run its final status |
| Inputs | Log path, profile path, system id, domain |
| Calls | `DataQualityAgent.run`, `AssessmentAgent.run`, `run_governance_assessment` |
| Rules | Unknown domain given: stop. An agent reports `stopped`: end the run. A step raises an error: retry once, then stop. Otherwise: `needs_input` if any input was estimated or missing, else `completed` |
| Decisions | `continue`, `ask`, `retry`, `stop` |
| Output | Result dictionary with `status`, all results and `agent_trace` |
| On failure | Returns `stopped` with the reason; it never raises an error for a failed step |
| Code | `users/governance/agents.py`, class `SupervisorAgent` |

Real example (BCU-AI-002, final step):

```json
{
  "timestamp": "2026-12-30T07:11:36+00:00",
  "agent": "SupervisorAgent",
  "step": "finish",
  "decision": "ask",
  "reason": "finished, but 1 inputs are estimated or missing",
  "inputs_summary": "status=needs_input"
}
```

## Data Quality

| | |
|---|---|
| Purpose | Reads and cleans the log, refuses logs that are too thin or too damaged |
| Inputs | Log path, system id |
| Calls | `parse_log`, `clean_events` (`users/governance/logs.py`) |
| Rules | System not in the log: stop. Fewer than **100** decisions: stop. More than **10%** of decisions with missing or impossible (outside 0 to 1) confidence: stop. Otherwise repair and continue |
| Repairs | Confidence: median of the system. System name: lower case. Missing version: filled from neighbouring entries. Missing action: `UNKNOWN`. Overrides: merged by decision id. Exact duplicate lines: dropped |
| Output | Cleaned decisions, model updates, a report with the count of every repair |
| On failure | `stopped` with a reason; the web page shows it with advice and saves nothing |
| Code | `users/governance/agents.py`, class `DataQualityAgent` |

Real example (BCU-AI-001):

```json
{
  "timestamp": "2026-12-30T07:11:34+00:00",
  "agent": "DataQualityAgent",
  "step": "clean log",
  "decision": "continue",
  "reason": "bad confidence 1.7%; decisions=949, confidence_missing=8, confidence_out_of_range=8, versions_filled=13, actions_set_unknown=12, system_names_fixed=10, overrides_merged=50, repeated_decision_ids=0, invalid_timestamps=0, incomplete_entries=25",
  "inputs_summary": "Finance_01_Raw_Logs.log: lines_read=5000, unparsed_lines=0, duplicate_lines_dropped=0"
}
```

## Assessment

| | |
|---|---|
| Purpose | Turns the cleaned log and the system profile into one register row and 11 indicators |
| Inputs | Cleaned decisions, updates, time window, profile (optional) |
| Calls | `infer_profile` if there is no profile, `build_register_row`, `build_sliders`, `missing_class_fields` |
| Rules | No profile: infer it (next section). No clear domain and none given: stop. Bias cannot be measured (no group field in the log): use 40 and ask. A checklist answer is missing: use 50 for that indicator and ask. A question for the EU AI Act class is unanswered: ask. Otherwise: continue |
| Output | Register, 11 indicators, where each came from, list of missing inputs |
| On failure | The Supervisor retries once, then stops |
| Code | `users/governance/agents.py`, class `AssessmentAgent`; formulas in `sliders.py` and `METHODOLOGY.md` |

Real example (BCU-AI-002):

```json
{
  "timestamp": "2026-12-30T07:11:36+00:00",
  "agent": "AssessmentAgent",
  "step": "build register and sliders",
  "decision": "ask",
  "reason": "estimated or missing: bias_exposure",
  "inputs_summary": "984 decisions, profile found"
}
```

### Profile inference (part of the Assessment agent)

| | |
|---|---|
| Purpose | Works out what kind of system a log belongs to when only the log was uploaded |
| Inputs | System name, its action names, and the names in the rest of the log (for the domain only) |
| Calls | `infer_profile`, `infer_domain`, `log_overview` (`users/governance/infer.py`) |
| Rules | Fixed word lists. Domain: 2 points per word in the name, 1 per word in an action, a lead of 2 points is needed. Impact area: first list with a hit. Annex III: only clear word pairs or "loan". Annex I and Art. 50: one word is enough. Full lists: `METHODOLOGY.md`, section 3 |
| Decisions | `inferred` (a word was found), `assumed` (default the log cannot confirm; Art. 5 is always assumed "no"), `ask` (documents, security, impact assessment: not provided) |
| Output | Every field with value, basis and evidence. Each one is a trace entry and a chip on the report |
| On failure | Domain unclear: the web page asks one question; the command line stops with a reason |
| Code | `users/governance/agents.py`, `AssessmentAgent._infer` |

Real example (loan-agent, upload only):

```json
{
  "timestamp": "2026-12-30T16:03:09+00:00",
  "agent": "AssessmentAgent",
  "step": "profile inference: annex_iii_area",
  "decision": "inferred",
  "reason": "inferred annex_iii_area = Annex III point 5(b): creditworthiness evaluation (demo assumption) ('loan')",
  "inputs_summary": "system name and actions"
}
```

Agreement with the 15 reference profiles (fictional systems, so this does not predict results on real logs):

| Field | Agreement |
|---|---|
| Domain | 15 of 15 |
| Impact area | 12 of 15 |
| Annex III area | 13 of 15 |
| Annex I route | 15 of 15 |
| Contact with people (Art. 50) | 14 of 15 |
| Prohibited practice (Art. 5) | 15 of 15, but always assumed "no" |

Two misses change the class from High-risk to Minimal: the ED priority scorer and the traffic optimiser. The report marks such a class as
assumed. In 6 of 15 systems the gap is lower than with a profile, because unanswered questions cannot make a rule fire or the kind of
system was not recognised. Details: `INFERENCE_CHECK.md`.

**Refinement:** the optional form on a report runs the Assessment agent again with the stored register values and the new answers, without
the log and without the Data Quality agent. The result is a new, linked report.

## Compliance step

| | |
|---|---|
| Purpose | Rules, conformity gap, EU AI Act class, risk tier and SHAP values |
| Inputs | 11 indicators, profile, tier of the baseline formula |
| Calls | `evaluate_rules`, `classify_eu_ai_act`, `ml.predict.predict_tier`, `ml.explain.explain` |
| Rules | 10 fixed rules; gap = 100 / (1 + exp(-(sum of weights - 2))). Tier = ensemble of Random Forest and ResNet; "Prohibited" always sets it to unacceptable. Status is *Critical* at a gap of 75 or more or an unacceptable tier, *Enhanced review* at 45 or more or a high tier, otherwise *Aligned* |
| Output | Fired rules, gap, class, tier, probabilities, SHAP values, status |
| On failure | If a model is missing or fails, the formula tier is used and the trace says so |
| Code | `users/agentic_governance.py`, `_compliance_node` (stand-alone wrapper: `ComplianceAgent`) |

Real example (BCU-AI-001; `Critical violation risk` is the stored engine wording, the pages show "Critical gaps"):

```json
{
  "timestamp": "2026-12-30T07:11:36+00:00",
  "agent": "compliance_engine",
  "step": "rules, EU AI Act class and tier",
  "decision": "Critical violation risk",
  "reason": "conformity gap 89.09%, class High-risk, tier high (ensemble of Random Forest and ResNet; shap: mean of TreeExplainer(RandomForest) + GradientExplainer(ResNet))",
  "inputs_summary": "rules fired: EUAIA-ART14-HUMAN-OVERSIGHT, EUAIA-ART10-BIAS, EUAIA-ART13-TRANSPARENCY, EUAIA-ART10-DATA-GOVERNANCE"
}
```

## Explainer

| | |
|---|---|
| Purpose | Writes the result as a short text |
| Inputs | Finished results |
| Calls | `_local_summary`; Groq only if a key exists and the LLM is allowed |
| Rules | Web uploads always use the local text. The command line and the old form endpoint use Groq when a key is configured |
| Output | `agent_summary` |
| On failure | A failed Groq call falls back to the local text |
| Code | `users/agentic_governance.py`, `_agent_node` (stand-alone wrapper: `ExplainerAgent`) |

Real example (BCU-AI-001):

```json
{
  "timestamp": "2026-12-30T07:11:36+00:00",
  "agent": "agentic_ai_explainer",
  "step": "summary",
  "decision": "completed",
  "reason": "text source: local summary (LLM switched off)",
  "inputs_summary": "tier=high"
}
```

## Helper: baseline classifier

`risk_classifier` (`_risk_node` in `users/agentic_governance.py`) is the original weighted formula. Its tier and score are kept as a
baseline and are used as the tier only when the models are unavailable. No new agent was added in the UI phase.

```json
{
  "timestamp": "2026-12-30T07:11:34+00:00",
  "agent": "risk_classifier",
  "step": "baseline formula",
  "decision": "unacceptable",
  "reason": "weighted formula score 77.06",
  "inputs_summary": "domain=finance"
}
```

## Results of the 15 demo systems

Repairs: confidence values replaced / names fixed / versions filled / actions set to unknown / overrides merged.

| System | Data Quality | Assessment | Compliance status | Supervisor | Repairs | Status | EU AI Act class | Tier | Conformity gap |
|---|---|---|---|---|---|---|---|---|---|
| NGH-AI-001 Chest X-ray Triage Assistant | continue | continue | Critical violation risk | continue | 13 / 7 / 5 / 5 / 55 | completed | High-risk | unacceptable | 54.98% |
| NGH-AI-002 ED Patient Priority Scorer | continue | ask | Critical violation risk | ask | 16 / 4 / 15 / 15 / 10 | needs_input | High-risk | unacceptable | 54.98% |
| NGH-AI-003 Appointment Scheduling Bot | continue | continue | Critical violation risk | continue | 13 / 6 / 40 / 40 / 5 | completed | Limited (transparency obligations) | minimal | 88.08% |
| NGH-AI-004 Sepsis Early-Warning Agent | continue | ask | Critical violation risk | ask | 10 / 6 / 18 / 17 / 0 | needs_input | High-risk | unacceptable | 86.99% |
| NGH-AI-005 Health FAQ Assistant | continue | continue | Policy aligned with monitoring | continue | 13 / 7 / 0 / 0 / 10 | completed | Limited (transparency obligations) | minimal | 43.78% |
| BCU-AI-001 Loan Approval Agent | continue | continue | Critical violation risk | continue | 16 / 10 / 13 / 12 / 50 | completed | High-risk | high | 89.09% |
| BCU-AI-002 Card Fraud Monitor | continue | ask | Enhanced review required | ask | 17 / 1 / 15 / 15 / 10 | needs_input | Minimal | high | 53.74% |
| BCU-AI-003 AML Alert Triage Assistant | continue | ask | Enhanced review required | ask | 15 / 9 / 8 / 7 / 60 | needs_input | Minimal | high | 24.97% |
| BCU-AI-004 Customer Support Chatbot | continue | ask | Enhanced review required | ask | 7 / 6 / 3 / 2 / 5 | needs_input | Limited (transparency obligations) | minimal | 72.11% |
| BCU-AI-005 Credit Limit Adjuster | continue | continue | Enhanced review required | continue | 10 / 4 / 10 / 10 / 30 | completed | High-risk | limited | 46.26% |
| MMS-AI-001 Lane-Keeping Driver Assist | continue | ask | Critical violation risk | ask | 17 / 4 / 10 / 10 / 10 | needs_input | High-risk | high | 81.00% |
| MMS-AI-002 Warehouse Robot Fleet Controller | continue | continue | Critical violation risk | continue | 12 / 7 / 13 / 12 / 15 | completed | High-risk | limited | 81.00% |
| MMS-AI-003 Traffic Signal Optimiser | continue | continue | Critical violation risk | continue | 13 / 3 / 13 / 12 / 20 | completed | High-risk | limited | 90.02% |
| MMS-AI-004 Fleet Maintenance Predictor | continue | ask | Policy aligned with monitoring | ask | 11 / 10 / 8 / 7 / 50 | needs_input | Minimal | minimal | 11.92% |
| MMS-AI-005 Passenger Information Chatbot | continue | ask | Enhanced review required | ask | 12 / 6 / 3 / 2 / 5 | needs_input | Limited (transparency obligations) | minimal | 72.11% |

| Decisions | continue | ask | stop |
|---|---|---|---|
| Data Quality | 15 | 0 | 0 |
| Assessment | 7 | 8 | 0 |
| Supervisor (final) | 7 | 8 | 0 |

The Explainer finished all 15 runs with the local text. Every `ask` has the same cause: these logs have no group field, so bias had to
be estimated. No demo log is bad enough to stop a run; the stop rules are covered by the tests (20% bad confidence, too few decisions).

## Honest assessment

- **Rule-based:** Supervisor, Data Quality, Assessment (including the word lists that infer the profile), the 10 rules, the conformity gap and the EU AI Act class. These agents do not
  learn, plan or choose tools. They follow fixed limits. "Agent" here means a step with its own responsibility and recorded decisions.
- **Learned:** only the risk tier (Random Forest and ResNet). SHAP explains these models.
- **LLM:** optional, and only for the wording of the summary. It never supplies the tier, gap, class or rules. It could still misstate a
  number in its own text, so the values on the cards are the ones that count.
- **Data:** the models were trained on synthetic data whose labels come from a formula. Their accuracy shows how well they recover that
  formula, not real-world accuracy.
- **Tier and gap can disagree:** the Appointment Scheduling Bot is `minimal` with an 88% gap, because the two measure different things.
- **Assumptions:** the limits (100 decisions, 10%, 40, 50), rule weights and class answers were chosen for this project and need expert
  review.
