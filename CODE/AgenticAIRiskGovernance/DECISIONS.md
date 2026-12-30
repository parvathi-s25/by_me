# Decisions

- Python 3.11 is not installed on this PC; the work was built and tested on 3.14. The requirements were resolved for 3.11 (Windows, dry run), but nothing was executed on 3.11.
- The virtual environment is outside OneDrive (`C:\Users\<you>\.venvs\agentic-ai`), so that OneDrive does not sync thousands of package files.
- The untouched code was already committed on `main`; the `baseline` commit is an empty marker on the feature branch.
- `users/tests.py` (empty Django stub) was removed because it conflicts with the `users/tests/` package.
- `DEFAULT_AUTO_FIELD = AutoField` was added: Django 6 would otherwise change the existing id columns in migration 0003.
- `scikit-learn` is pinned to 1.9.1 so that the saved Random Forest loads on Python 3.11 and 3.14.
- Migration 0003 was applied to the real `db.sqlite3`, because the pages fail without the columns. Backup: `db.backup-before-0003.sqlite3` (ignored by git, contains personal data).
- Legacy mode means that at least one of the 11 sliders is missing: formula tier, value x weight drivers, unchanged numbers.
- "Same keys as today" is read as: all old keys are present. New keys such as `conformity_gap` are added, as section 3 asks.
- SHAP items keep the old `impact` key because the templates read it.
- The status label uses the final tier (the ensemble tier when available) with the unchanged thresholds. `risk_score` stays the formula score.
- A prohibited practice (Art. 5) sets the tier to unacceptable, so the status can never say "Policy aligned". The gap is not altered.
- Blank profile answers count as missing and are reported in `needs_input`. A literal `!= "no"` check would classify a blank as Prohibited.
- If any checklist answer behind a slider is missing, the whole slider is 50, as specified, including the log half of robustness.
- `run_governance_assessment` got an optional second argument `context`; calls with one argument behave as before.
- Bias in the Autonomous domain: no system has measured bias, so there is no domain median. The parity test uses 10, as the reference script does.
- `assess_logs` uses the neutral 40 for unmeasured bias in every mode, so one system gets the same result alone or in a batch. `--bias-estimate domain-median` changes that.
- Extra options were added: `--no-llm`, `--loginid`, `--bias-estimate`, and for training `--output-dir`, `--datasets-dir`, `--quick` (tests only).
- The equal-weight ensemble was kept as specified, although the ResNet alone scored higher on the test split.
- The trained artifacts (about 11 MB) are committed, because a fresh clone has no datasets to train on.
- The hard-coded Groq key had already been moved from `settings.py` to `local_settings.py` before this task. The key was not used.

## UI phase

- Bootstrap 5.3.3 and Font Awesome 6.5.2 are stored in `assets/static/vendor/`, so every page works offline. The admin base template uses the same local copies; its Logout link now ends the session.
- SHAP bars say "supports" or "speaks against" the predicted tier instead of "increases/reduces risk": the values explain that tier's probability, so "increases risk" would be wrong for a system predicted as minimal.
- Web uploads never call Groq, so nothing derived from a log leaves the computer. The old form endpoint behaves as before.
- Cleaned `.csv` logs are not accepted, because the backend only reads the raw format.
- Quick checklist answers apply to all selected systems. Unanswered questions stay blank and are reported as missing; a switch that is off counts as "no".
- An optional "favourable action" field was added; without it bias cannot be measured for logs other than the demo ones.
- At most 20 systems per run, because the work is done inside one request.
- Stopped systems are shown once from the session and never saved.
- The engine keeps its stored wording ("Critical violation risk"); it is translated to readiness wording only for display.
- Unknown reports and reports of other users return 404 (before: a server error). An admin session may open every report.
- "Start assessment" leads logged-out visitors to the login page, because all guests share one report list.
- The list page replaces the Risk Score column with the EU AI Act class; the score is on the report page.
- Fallback system ids (logs without ids like `BCU001-000104`) are now upper case, because the agents look them up in upper case and did not find them.
- The test that compared all UI files with the baseline now covers only files outside this phase: forms, login, registration, admin pages and `style.css`.
- Migration 0004 is applied to the real `db.sqlite3`. Backup: `db.backup-before-ui.sqlite3` (ignored by git, contains personal data).

## Upload-only phase

- "Try a sample" is a fold-out list with radio buttons, not a `<select>`, because the domain question must be the only dropdown.
- The domain vote falls back to all systems in the same log, because names such as `support-chatbot` say nothing about the domain.
- "triage" is no medical word next to a financial one. Otherwise `aml-triage` would be a health system.
- The other mismatches with the reference profiles were left as they are (see `INFERENCE_CHECK.md`).
- Annex III, Annex I and Art. 50 without a matching word are "assumed", not "inferred". A class below High-risk that rests on this is marked.
- A domain chosen by the user is used only for systems whose domain is unclear.
- The page asks the server whether the domain is clear and sends only system and action names for this (`AssessmentPreview/`). Without
  JavaScript the page asks after the upload, and the file has to be chosen again.
- Robustness stays 50 when the security answers are missing, as before, although its log half could be measured.
- The refinement form has three-state answers (not answered, yes, no), so an unanswered question is not counted as "no".
- The register now stores how often groups A and B get each action. The refinement can then measure bias once the favourable action is known.
- The old checklist and profile file fields still work in the backend, but no page links to them.
- "Measured + checklist" is now called "Measured + profile", because the impact area can be inferred.
- Migration 0005 is applied to the real `db.sqlite3`. All rows are intact.

### Legal texts to verify (added beyond the supplied table)

- **Art. 72 title:** the official title ends with "for high-risk AI systems". The full title is used.
- **Glossary:** all definitions except the parts taken from the table were written for this project after Art. 3, 5, 6 and 73.
- **Class cards:** the short descriptions, and Art. 50 "telling people that they are talking to an AI system" as an example.
- **Timeline:** the 2027 and 2028 dates were confirmed by a web search in law firm publications. The number 2026/1744 and the changes to
  Art. 11 and 27 were not confirmed there. The search also found that some systems that generate content and were on the market before
  2 Aug 2026 have until 2 Dec 2026 for Art. 50(2); the page does not mention this.
- **"In short" sentences** on the rule cards (`meaning` in `rules.py`) are the project's own.
