# Agentic AI Risk Governance

This is a Django-based Decision Support System (DSS) for the paper **"Agentic AI Risk Governance: A Policy-Driven Regulatory Framework"**.

The implementation is inside the `users` app and provides:

- Agentic AI risk classification
- Policy/rule-based compliance checking
- SHAP explanations for log assessments, value x weight drivers for form assessments
- LangGraph workflow orchestration
- Optional Groq-backed Agentic AI governance summary
- Saved user governance reports
- Admin-side report review
- Log-based assessment by rule-based agents (`assess_logs`)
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

| Part | Form (7 sliders) | `assess_logs` (11 sliders) |
|---|---|---|
| Risk tier | weighted formula | Random Forest + ResNet ensemble; the formula result is kept as a baseline |
| Explanation | value x weight, not SHAP | SHAP |
| Rules | 6 of 10 can fire | all 10 |
| EU AI Act class | not assessed | from the system profile |

All datasets are synthetic. See [METHODOLOGY.md](METHODOLOGY.md) for formulas, metrics and limitations.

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

This page accepts Agentic AI system details and runs the DSS workflow:

1. Risk classifier
2. Compliance rule engine
3. Groq/local Agentic AI governance explainer

Input fields:

```text
System Name
Domain
Use Case
Autonomy Level
Human Oversight
Data Sensitivity
Transparency Level
Temporal Adaptivity
Bias Exposure
Safety Impact
Policy Context
```

All numeric fields use a `0` to `100` scale.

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

The last four need the four new sliders. The form does not have them yet, so they never fire for form assessments.

It also shows the latest compliance result for the logged-in user.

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
Risk score
Violation probability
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

Admins can view all submitted governance reports.

## Sample Inputs And Outputs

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
Violation Probability
Compliance Status
Triggered Rules
```

## Notes

- This is a DSS implementation of the paper concept, not a certified regulatory tool.
- Form assessments still use the deterministic scoring model and value x weight drivers. Log assessments use trained models and SHAP. The paper's LSTM is not implemented; a tabular ResNet is used instead.
- The percentage is a conformity gap (readiness), not a legal violation. The page label "Violation Probability" stays until the UI phase.
- Groq is used only for the final natural-language governance explanation.
- Without Groq, the local rule-based explanation is used automatically.
