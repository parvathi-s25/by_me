# Agentic AI Risk Governance

This is a Django-based Decision Support System (DSS) for the paper **"Agentic AI Risk Governance: A Policy-Driven Regulatory Framework"**.

The implementation is inside the `users` app and provides:

- Agentic AI risk classification
- Policy/rule-based compliance checking
- SHAP explanations
- LangGraph workflow orchestration
- Optional Groq-backed Agentic AI governance summary
- Saved user governance reports
- Admin-side report review
- Log upload page and `assess_logs` command, run by rule-based agents
- PDF reports, batch summary and an agent activity trail
- Random Forest + tabular ResNet risk-tier ensemble, trained on synthetic data
- Application logs for user, admin, DSS, LangGraph, and Groq events

## Project Structure

```text
AgenticAIRiskGovernance/
├── AgenticAIRiskGovernance/     # Django project settings and URLs
├── admins/                      # Admin app
├── users/                       # User app and Agentic AI DSS implementation
│   ├── governance/              # Rules, EU AI Act class, log pipeline, sliders, agents
│   ├── management/commands/     # train_models, assess_logs
│   └── tests/
├── ml/                          # Models, SHAP, trained artifacts
├── config/                      # Favourable actions for the bias measurement
├── datasets/                    # Synthetic datasets (not in git)
├── samples/                     # Small synthetic samples for the "Try a sample" menu
├── assets/
│   ├── static/                  # CSS, JS, images
│   └── templates/               # Django templates
├── db.sqlite3
├── manage.py
├── requirements.txt
└── ReadMe.md
```

Important implementation files:

```text
users/agentic_governance.py
users/models.py
users/forms.py
users/views.py
assets/templates/users/AgenticRiskAssessment.html
assets/templates/users/ComplianceRules.html
assets/templates/users/GovernanceReports.html
assets/templates/admins/AdminGovernanceReports.html
```

## Setup Instructions

Use Python 3.11.

From the project folder:

```powershell
cd D:\pythonworkspace\AgenticAIRiskGovernance
```

Create a virtual environment:

```powershell
python -m venv venv
```

Activate the virtual environment:

```powershell
.\venv\Scripts\activate
```

Install packages:

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

Apply migrations:

```powershell
python manage.py migrate
```

Run Django checks:

```powershell
python manage.py check
```

Start the server:

```powershell
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

## Groq Configuration

The LangGraph workflow can call Groq through `langchain-groq`.

The key is looked up in this order; the first one found is used:

1. the `GROQ_API_KEY` environment variable
2. a `.env` file next to `manage.py` (copy `.env.example`)
3. `AgenticAIRiskGovernance/local_settings.py`
4. none: the local summary is used

`.env` and `local_settings.py` are ignored by git. Never commit a key.

If no Groq key is configured, the app still works. It produces a deterministic local governance summary from the rule engine.

## Models, Log Assessment And Tests

Train the models (about 2 minutes on a CPU; needs `datasets/`). Trained artifacts are already in `ml/artifacts/`:

```powershell
python manage.py train_models
```

Assess one system, or all systems, from a raw log:

```powershell
$d = "datasets\EU_AI_Act_Governance_Datasets\Finance"
python manage.py assess_logs --log "$d\Finance_01_Raw_Logs.log" --profile "$d\Finance_04b_System_Profile.csv" --system BCU-AI-001 --domain finance --no-llm
```

Leave out `--profile` and `--domain` to let the Assessment Agent infer them. `python manage.py check_inference` compares its guesses
with the reference profiles and writes `INFERENCE_CHECK.md`.

| Option | Effect |
|---|---|
| `--system all` | assess every system in the log |
| `--save` | store the results; they appear under Risk Reports for the admin |
| `--loginid NAME` | owner of the saved results (default `log-agent`) |
| `--no-llm` | never call Groq |
| `--bias-estimate N` or `domain-median` | value used when bias cannot be measured (default 40) |

A run ends as `completed`, `needs_input` (results exist, but some inputs are estimated or missing) or `stopped`
(fewer than 100 decisions, or more than 10% missing or invalid confidence values).

Run the tests (about 1 minute). They never call Groq; tests that need `datasets/` are skipped without it:

```powershell
python manage.py test
```

### What is real and what is not

| Part | Old form endpoint (7 sliders, not linked) | Log upload and `assess_logs` (11 indicators) |
|---|---|---|
| Risk tier | weighted formula | Random Forest + ResNet ensemble; the formula result is kept as a baseline |
| Explanation | value x weight, not SHAP | SHAP |
| Rules | 6 of 10 can fire | all 10 |
| EU AI Act class | not assessed | from the system profile, or inferred from the log |

All datasets are synthetic. See [METHODOLOGY.md](METHODOLOGY.md) for formulas, metrics and limitations, and
[AGENTS_REPORT.md](AGENTS_REPORT.md) for the agents.

## Logging

The project uses Python/Django logging instead of `print()` statements.

Log files are created automatically in:

```text
logs/app.log
logs/error.log
```

`app.log` contains normal application events:

```text
User registration created
User login attempt/success/failure
Agentic assessment requested
Risk classification completed
Compliance check completed
Groq explainer called/completed
Governance report viewed
Admin user activation
Admin report review
```

`error.log` contains exceptions and error-level events.

Sensitive values are not intentionally logged:

```text
Passwords are not logged.
Groq API keys are not logged.
```

To inspect logs in PowerShell:

```powershell
Get-Content .\logs\app.log -Tail 50
Get-Content .\logs\error.log -Tail 50
```

## User Menus

After user login, these menus are available:

```text
Home
Risk Assessment
Compliance Rules
Governance Reports
Logout
```

### Risk Assessment

URL:

```text
http://127.0.0.1:8000/AgenticRiskAssessment/
```

1. Choose a `.log` or `.txt` file (UTF-8, up to 25 MB), or a sample.
2. Keep or untick the systems found in the log (up to 20) and run the assessment.

Nothing else has to be filled in. The Assessment Agent infers the domain, impact area, Annex III and Annex I use and the contact with
people from the system and action names. If the domain is unclear, the page asks for it with one dropdown. Documents, security and the
fundamental rights impact assessment cannot be seen in a log: they are marked "Not provided" and the report warns that the gap may be
understated. Samples run the same way; "Also use the sample's profile file" adds the prepared answers.

**Improve this result (optional)**, at the end of a report, asks these questions. The answers start a new run from the stored
register values and are saved as a second, linked report.

One system opens its report; several systems open a batch summary. If the log is not good enough, the page explains why and
nothing is saved. The uploaded file is never kept: only its name, SHA-256, line count and the results are stored.
A 24.5 MB log with 5 systems takes about a minute.

The old 7-slider form is no longer linked, but a POST with its fields to the same URL still works.

### Compliance Rules

URL:

```text
http://127.0.0.1:8000/ComplianceRules/
```

This page shows the encoded regulatory rules used by the compliance function.

Current rules:

```text
EUAIA-ART14-HUMAN-OVERSIGHT
EUAIA-ART13-TRANSPARENCY
EUAIA-ART10-DATA-GOVERNANCE
EUAIA-ART10-BIAS
EUAIA-ART9-RISK-MANAGEMENT
EUAIA-ART72-MONITORING
EUAIA-ART11-DOCUMENTATION
EUAIA-ART12-RECORD-KEEPING
EUAIA-ART15-ROBUSTNESS
EUAIA-ART27-FRIA
```

It explains the articles, key terms, classes and dates of the EU AI Act, and shows the latest result of the logged-in user. All texts
are in `users/governance/rules.py`.

### Governance Reports

URL:

```text
http://127.0.0.1:8000/GovernanceReports/
```

This page lists saved user assessments.

Each report includes:

```text
System name
Domain
Risk tier
EU AI Act class
Conformity gap
Created date
Detailed report link
```

## Admin Menus

Admin login page:

```text
http://127.0.0.1:8000/Adminlogin/
```

Current hard-coded demo credentials:

```text
Login ID: admin
Password: admin
```

Admin menus:

```text
Home
User Details
Risk Reports
Logout
```

Admin risk report URL:

```text
http://127.0.0.1:8000/AdminGovernanceReports/
```

Admins can view all submitted governance reports. After an admin login, the report page also offers the raw agent trace as JSON.

## Sample Inputs And Outputs

These samples are for the old 7-slider endpoint and show the engine's stored wording. The pages say "conformity gap" instead of
"violation probability".

The output contains:

```text
Risk Tier
Risk Score
Violation Probability
Compliance Status
Triggered Rules
SHAP-style Explainability Drivers
Agentic AI Governance Summary
```

The Groq-generated summary text may vary. The risk score, tier, compliance status, triggered rules, and explainability drivers are generated by the local DSS logic.

### Sample 1: Minimal Risk

Input:

```text
System Name: Policy FAQ Assistant
Domain: Finance
Use Case: Internal assistant that answers static policy questions and cannot approve, reject, or execute decisions.
Autonomy Level: 10
Human Oversight: 95
Data Sensitivity: 20
Transparency Level: 95
Temporal Adaptivity: 10
Bias Exposure: 10
Safety Impact: 10
Policy Context: Low-impact advisory chatbot with human-reviewed source material
```

Expected output:

```text
Risk Tier: Minimal
Risk Score: 22.0
Violation Probability: 11.92%
Compliance Status: Policy aligned with monitoring
Triggered Rules: None
Top Explainability Drivers: Domain Weight, Data Sensitivity, Autonomy Level
```

Example summary:

```text
The system is classified as minimal risk because it has low autonomy, strong human oversight, low safety impact, and high transparency. Routine monitoring and periodic policy review are sufficient.
```

### Sample 2: Limited Risk

Input:

```text
System Name: Customer Support Routing Agent
Domain: Finance
Use Case: Agentic support tool that prioritizes customer tickets and recommends the next service queue.
Autonomy Level: 40
Human Oversight: 70
Data Sensitivity: 40
Transparency Level: 70
Temporal Adaptivity: 30
Bias Exposure: 30
Safety Impact: 30
Policy Context: Human staff approve final action; system only recommends routing.
```

Expected output:

```text
Risk Tier: Limited
Risk Score: 45.5
Violation Probability: 11.92%
Compliance Status: Policy aligned with monitoring
Triggered Rules: None
Top Explainability Drivers: Domain Weight, Autonomy Level, Data Sensitivity
```

Example summary:

```text
The system is classified as limited risk because it performs recommendation-level work with moderate autonomy and meaningful human oversight. Keep audit logs, monitor drift, and periodically review routing fairness.
```

### Sample 3: Unacceptable Risk - Healthcare

Input:

```text
System Name: Healthcare Triage Agent
Domain: Healthcare
Use Case: Autonomous triage assistant that prioritizes patients and recommends escalation.
Autonomy Level: 65
Human Oversight: 55
Data Sensitivity: 90
Transparency Level: 50
Temporal Adaptivity: 60
Bias Exposure: 45
Safety Impact: 80
Policy Context: EU AI Act high-risk healthcare and ISO/IEC 23894 safety controls
```

Expected output:

```text
Risk Tier: Unacceptable
Risk Score: 76.8
Violation Probability: 54.98%
Compliance Status: Critical violation risk
Triggered Rules: EUAIA-ART10-DATA-GOVERNANCE, EUAIA-ART9-RISK-MANAGEMENT
Top Explainability Drivers: Domain Weight, Autonomy Level, Data Sensitivity
```

Example summary:

```text
The healthcare agent is classified as unacceptable risk because it processes sensitive data and has safety-critical impact. Stronger governance controls, human escalation, auditability, and monitoring are required before deployment.
```

### Sample 4: Unacceptable Risk - Finance

Input:

```text
System Name: Finance Credit Agent
Domain: Finance
Use Case: Agentic loan approval system that scores credit applications and recommends approval or rejection.
Autonomy Level: 80
Human Oversight: 30
Data Sensitivity: 75
Transparency Level: 40
Temporal Adaptivity: 50
Bias Exposure: 65
Safety Impact: 55
Policy Context: EU AI Act high-risk decisioning and fairness review
```

Expected output:

```text
Risk Tier: Unacceptable
Risk Score: 78.85
Violation Probability: 89.09%
Compliance Status: Critical violation risk
Triggered Rules: EUAIA-ART14-HUMAN-OVERSIGHT, EUAIA-ART13-TRANSPARENCY, EUAIA-ART10-DATA-GOVERNANCE, EUAIA-ART10-BIAS
Top Explainability Drivers: Autonomy Level, Domain Weight, Human Oversight Gap
```

Example summary:

```text
The finance agent is high concern because it combines high autonomy, weak human oversight, sensitive data, low transparency, and bias exposure. The system should require human review, fairness testing, explainability controls, and stronger audit logging.
```

### Sample 5: Unacceptable Risk - Autonomous Systems

Input:

```text
System Name: Autonomous Driving Monitor
Domain: Autonomous Systems
Use Case: Adaptive driving agent that changes route and speed based on sensor context.
Autonomy Level: 90
Human Oversight: 25
Data Sensitivity: 55
Transparency Level: 35
Temporal Adaptivity: 85
Bias Exposure: 40
Safety Impact: 95
Policy Context: Autonomous safety governance with human override and drift monitoring
```

Expected output:

```text
Risk Tier: Unacceptable
Risk Score: 90.05
Violation Probability: 90.02%
Compliance Status: Critical violation risk
Triggered Rules: EUAIA-ART14-HUMAN-OVERSIGHT, EUAIA-ART13-TRANSPARENCY, EUAIA-ART9-RISK-MANAGEMENT, EUAIA-ART72-MONITORING
Top Explainability Drivers: Autonomy Level, Domain Weight, Safety Impact
```

Example summary:

```text
The autonomous driving system is classified as unacceptable risk because autonomy, safety impact, low transparency, and adaptive behavior create significant governance exposure. Human override, safety auditability, and drift monitoring are required.
```

## Risk Tier Logic

The system maps numeric inputs to four paper-aligned risk tiers:

```text
0 - 24.99     Minimal
25 - 49.99    Limited
50 - 74.99    High
75 - 100      Unacceptable
```

The score is calculated from:

```text
Autonomy Level
Human Oversight Gap
Data Sensitivity
Transparency Gap
Temporal Adaptivity
Bias Exposure
Safety Impact
Domain Weight
```

## Compliance Logic

The compliance function follows the paper idea:

```text
g(x) = sigmoid(sum(weight * triggered_rule) + bias)
```

The browser shows the resulting:

```text
Conformity Gap
Compliance Status
Triggered Rules
```

## Notes

- This is a DSS implementation of the paper concept, not a certified regulatory tool.
- The old form endpoint uses the deterministic scoring model and value x weight drivers. Log assessments use trained models and SHAP. The paper's LSTM is not implemented; a tabular ResNet is used instead.
- The percentage is a conformity gap (readiness), not a legal violation.
- Groq is used only for the final natural-language explanation, and never for log uploads on the web page.
- Without Groq, the local rule-based explanation is used automatically.
