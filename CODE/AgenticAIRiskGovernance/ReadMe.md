# Agentic AI Risk Governance

This is a Django-based Decision Support System (DSS) for the paper **"Agentic AI Risk Governance: A Policy-Driven Regulatory Framework"**.

The implementation is inside the `users` app and provides:

- Agentic AI risk classification
- Policy/rule-based compliance checking
- SHAP-style explainability output
- LangGraph workflow orchestration
- Optional Groq-backed Agentic AI governance summary
- Saved user governance reports
- Admin-side report review
- Application logs for user, admin, DSS, LangGraph, and Groq events

## Project Structure

```text
AgenticAIRiskGovernance/
├── AgenticAIRiskGovernance/     # Django project settings and URLs
├── admins/                      # Admin app
├── users/                       # User app and Agentic AI DSS implementation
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

Set the `GROQ_API_KEY` environment variable, or create this file (it is ignored by git, never commit it):

```text
AgenticAIRiskGovernance/local_settings.py
```

```python
GROQ_API_KEY = 'your_groq_key_here'
GROQ_MODEL = 'llama-3.1-8b-instant'
```

The code also accepts this spelling:

```python
GROG_API_KEY = 'your_groq_key_here'
```

If no Groq key is configured, the app still works. It produces a deterministic local governance summary from the rule engine.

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
EU-AI-HIGH-AUTONOMY
TRANSPARENCY-LOW
SENSITIVE-DATA
BIAS-EXPOSURE
SAFETY-CRITICAL
TEMPORAL-DRIFT
```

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
Triggered Rules: SENSITIVE-DATA, SAFETY-CRITICAL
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
Triggered Rules: EU-AI-HIGH-AUTONOMY, TRANSPARENCY-LOW, SENSITIVE-DATA, BIAS-EXPOSURE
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
Triggered Rules: EU-AI-HIGH-AUTONOMY, TRANSPARENCY-LOW, SAFETY-CRITICAL, TEMPORAL-DRIFT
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
- The Random Forest/LSTM part from the paper is represented as a deterministic scoring model for this Django implementation.
- SHAP is represented as feature contribution/explainability drivers for browser display.
- Groq is used only for the final natural-language governance explanation.
- Without Groq, the local rule-based explanation is used automatically.
