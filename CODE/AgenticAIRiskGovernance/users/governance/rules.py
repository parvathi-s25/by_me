"""The 10 conformity rules (Regulation (EU) 2024/1689 as amended by Regulation (EU) 2026/1744).

The percentage computed here is a *conformity gap* (readiness), not a legal violation. Weights and
thresholds are assumptions of this project, not values taken from the Act.
"""
import math

LEGACY_SLIDERS = (
    'autonomy_level', 'human_oversight', 'data_sensitivity', 'transparency_level',
    'temporal_adaptivity', 'bias_exposure', 'safety_impact',
)
NEW_SLIDERS = (
    'logging_traceability', 'robustness_security', 'documentation_completeness', 'impact_assessment_coverage',
)
ALL_SLIDERS = LEGACY_SLIDERS + NEW_SLIDERS

BIAS_TERM = -2.0

RULES = [
    {'code': 'EUAIA-ART9-RISK-MANAGEMENT', 'article': 'Art. 9', 'weight': 1.30,
     'text': 'Safety-critical impact requires human escalation and auditability.'},
    {'code': 'EUAIA-ART14-HUMAN-OVERSIGHT', 'article': 'Art. 14', 'weight': 1.20,
     'text': 'High autonomy with weak human oversight requires high-risk controls.'},
    {'code': 'EUAIA-ART10-BIAS', 'article': 'Art. 10', 'weight': 1.05,
     'text': 'Bias exposure may create unfair or discriminatory outcomes.'},
    {'code': 'EUAIA-ART13-TRANSPARENCY', 'article': 'Art. 13', 'weight': 0.95,
     'text': 'Low explainability weakens transparency and accountability.'},
    {'code': 'EUAIA-ART10-DATA-GOVERNANCE', 'article': 'Art. 10', 'weight': 0.90,
     'text': 'Sensitive data processing requires stronger governance controls.'},
    {'code': 'EUAIA-ART72-MONITORING', 'article': 'Art. 72', 'weight': 0.75,
     'text': 'Adaptive behavior needs drift monitoring across time.'},
    {'code': 'EUAIA-ART11-DOCUMENTATION', 'article': 'Art. 11', 'weight': 0.80,
     'text': 'Incomplete technical documentation prevents a conformity assessment.'},
    {'code': 'EUAIA-ART12-RECORD-KEEPING', 'article': 'Art. 12', 'weight': 0.85,
     'text': 'Incomplete logs weaken record-keeping and traceability.'},
    {'code': 'EUAIA-ART15-ROBUSTNESS', 'article': 'Art. 15', 'weight': 1.00,
     'text': 'Weak accuracy, robustness or cybersecurity controls need remediation.'},
    {'code': 'EUAIA-ART27-FRIA', 'article': 'Art. 27', 'weight': 0.90,
     'text': 'The fundamental rights impact assessment is missing or incomplete.'},
]

# Each condition receives a dict with all 11 sliders (new ones may be None = not provided).
_CONDITIONS = {
    'EUAIA-ART9-RISK-MANAGEMENT': lambda s: s['safety_impact'] >= 70,
    'EUAIA-ART14-HUMAN-OVERSIGHT': lambda s: s['autonomy_level'] >= 70 and s['human_oversight'] < 50,
    'EUAIA-ART10-BIAS': lambda s: s['bias_exposure'] >= 60,
    'EUAIA-ART13-TRANSPARENCY': lambda s: s['transparency_level'] < 45,
    'EUAIA-ART10-DATA-GOVERNANCE': lambda s: s['data_sensitivity'] >= 70,
    'EUAIA-ART72-MONITORING': lambda s: s['temporal_adaptivity'] >= 65,
    'EUAIA-ART11-DOCUMENTATION': lambda s: _at_most(s['documentation_completeness'], 40),
    'EUAIA-ART12-RECORD-KEEPING': lambda s: _at_most(s['logging_traceability'], 40),
    'EUAIA-ART15-ROBUSTNESS': lambda s: _at_most(s['robustness_security'], 40),
    'EUAIA-ART27-FRIA': lambda s: _at_most(s['impact_assessment_coverage'], 40),
}

# Codes stored by assessments made before the upgrade.
LEGACY_RULE_ALIASES = {
    'EU-AI-HIGH-AUTONOMY': 'EUAIA-ART14-HUMAN-OVERSIGHT',
    'TRANSPARENCY-LOW': 'EUAIA-ART13-TRANSPARENCY',
    'SENSITIVE-DATA': 'EUAIA-ART10-DATA-GOVERNANCE',
    'BIAS-EXPOSURE': 'EUAIA-ART10-BIAS',
    'SAFETY-CRITICAL': 'EUAIA-ART9-RISK-MANAGEMENT',
    'TEMPORAL-DRIFT': 'EUAIA-ART72-MONITORING',
}


def _at_most(value, limit):
    return value is not None and value <= limit


def bounded(value):
    """Original clamping behaviour: missing counts as 0, result is an int in 0..100."""
    return max(0, min(100, int(value or 0)))


def normalise_sliders(values):
    """Original sliders keep their 'missing means 0' behaviour; new ones stay None when not provided."""
    sliders = {name: bounded(values.get(name)) for name in LEGACY_SLIDERS}
    for name in NEW_SLIDERS:
        value = values.get(name)
        sliders[name] = None if value is None or value == '' else bounded(value)
    return sliders


def has_all_sliders(values):
    """True when all 11 sliders were provided (otherwise the run is in legacy mode)."""
    return all(values.get(name) not in (None, '') for name in ALL_SLIDERS)


def canonical_rule_code(code):
    return LEGACY_RULE_ALIASES.get(code, code)


def rule_active(code, values):
    condition = _CONDITIONS.get(canonical_rule_code(code))
    return bool(condition and condition(normalise_sliders(values)))


def evaluate_rules(values):
    """Return (fired rules, conformity gap in percent rounded to 2 decimals)."""
    sliders = normalise_sliders(values)
    fired = [dict(rule) for rule in RULES if _CONDITIONS[rule['code']](sliders)]
    z = BIAS_TERM + sum(rule['weight'] for rule in fired)
    return fired, round(100 / (1 + math.exp(-z)), 2)

# Presentation data for the pages and the PDF. It never influences the evaluation above;
# test_ui checks that each condition_text agrees with the condition that is actually evaluated.
RULE_DETAILS = {
    'EUAIA-ART9-RISK-MANAGEMENT': {
        'title': 'Risk management system', 'indicator': ['safety_impact'], 'severity': 'high',
        'condition_text': 'safety_impact >= 70', 'fires_when': 'Safety impact is 70 or higher',
        'meaning': 'A system that can harm people needs a documented process that finds, reduces and keeps '
                   'reviewing its risks.'},
    'EUAIA-ART14-HUMAN-OVERSIGHT': {
        'title': 'Human oversight', 'indicator': ['autonomy_level', 'human_oversight'], 'severity': 'high',
        'condition_text': 'autonomy_level >= 70 and human_oversight < 50',
        'fires_when': 'Autonomy is 70 or higher while human oversight is below 50',
        'meaning': 'People must be able to follow, question and stop a system that mostly acts on its own.'},
    'EUAIA-ART10-BIAS': {
        'title': 'Bias in data and outcomes', 'indicator': ['bias_exposure'], 'severity': 'medium',
        'condition_text': 'bias_exposure >= 60', 'fires_when': 'Bias exposure is 60 or higher',
        'meaning': 'Groups of people receive clearly different outcomes. The cause should be found and corrected.'},
    'EUAIA-ART13-TRANSPARENCY': {
        'title': 'Transparency', 'indicator': ['transparency_level'], 'severity': 'medium',
        'condition_text': 'transparency_level < 45', 'fires_when': 'Transparency is below 45',
        'meaning': 'Too few decisions come with an explanation, so users cannot interpret the output properly.'},
    'EUAIA-ART10-DATA-GOVERNANCE': {
        'title': 'Data governance', 'indicator': ['data_sensitivity'], 'severity': 'lower',
        'condition_text': 'data_sensitivity >= 70', 'fires_when': 'Data sensitivity is 70 or higher',
        'meaning': 'The system mostly handles sensitive data, so data quality and handling need stronger controls.'},
    'EUAIA-ART72-MONITORING': {
        'title': 'Post-market monitoring', 'indicator': ['temporal_adaptivity'], 'severity': 'lower',
        'condition_text': 'temporal_adaptivity >= 65', 'fires_when': 'Temporal adaptivity is 65 or higher',
        'meaning': 'The model changes often or its confidence drifts, so it has to be watched after release.'},
    'EUAIA-ART11-DOCUMENTATION': {
        'title': 'Technical documentation', 'indicator': ['documentation_completeness'], 'severity': 'lower',
        'condition_text': 'documentation_completeness <= 40', 'fires_when': 'Documentation completeness is 40 or lower',
        'meaning': 'Most of the documents needed to show conformity are missing.'},
    'EUAIA-ART12-RECORD-KEEPING': {
        'title': 'Record-keeping', 'indicator': ['logging_traceability'], 'severity': 'lower',
        'condition_text': 'logging_traceability <= 40', 'fires_when': 'Logging and traceability is 40 or lower',
        'meaning': 'Log entries are too incomplete to reconstruct what the system did.'},
    'EUAIA-ART15-ROBUSTNESS': {
        'title': 'Accuracy, robustness and cybersecurity', 'indicator': ['robustness_security'], 'severity': 'medium',
        'condition_text': 'robustness_security <= 40', 'fires_when': 'Robustness and security is 40 or lower',
        'meaning': 'Incidents, unstable confidence or missing security controls make the system unreliable.'},
    'EUAIA-ART27-FRIA': {
        'title': 'Fundamental rights impact assessment', 'indicator': ['impact_assessment_coverage'],
        'severity': 'lower', 'condition_text': 'impact_assessment_coverage <= 40',
        'fires_when': 'Impact assessment coverage is 40 or lower',
        'meaning': 'The effect on people\'s fundamental rights has not been assessed yet.'},
}


def rule_catalogue():
    """All rules with their presentation data, ordered as they are evaluated."""
    return [{**rule, **RULE_DETAILS[rule['code']], 'article_label': rule['article'],
             'article_number': rule['article'].split()[-1]} for rule in RULES]
