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


# --- Presentation data for the pages and the PDF ---
# It never influences the evaluation above; test_ui checks that each condition_text agrees with the condition that is
# actually evaluated. title = short name of our check, official_title = title of the article in the Act.
SECTION_2 = 'Chapter III, Section 2 (requirements for high-risk AI systems)'

RULE_DETAILS = {
    'EUAIA-ART9-RISK-MANAGEMENT': {
        'title': 'Risk management system', 'official_title': 'Risk management system',
        'indicator': ['safety_impact'], 'severity': 'high',
        'condition_text': 'safety_impact >= 70', 'fires_when': 'Safety impact is 70 or higher',
        'meaning': 'A system that can cause serious harm needs a documented risk process.',
        'where': SECTION_2, 'who': 'Providers',
        'requires': 'A high-risk system needs a documented risk process that runs through its whole life: find the '
                    'foreseeable risks, evaluate them, take measures and test that they work.',
        'measured': 'Impact area plus incident rate from the logs. Fires at 70 or more because high potential harm '
                    'makes a demonstrable risk process essential.',
        'limitation': 'Measures potential harm; it cannot prove that a risk process exists.'},
    'EUAIA-ART14-HUMAN-OVERSIGHT': {
        'title': 'Human oversight', 'official_title': 'Human oversight',
        'indicator': ['autonomy_level', 'human_oversight'], 'severity': 'high',
        'condition_text': 'autonomy_level >= 70 and human_oversight < 50',
        'fires_when': 'Autonomy is 70 or higher while human oversight is below 50',
        'meaning': 'The system mostly acts on its own while people rarely review or correct it.',
        'where': SECTION_2, 'who': 'Providers (design), deployers (use)',
        'requires': 'The system must be designed so that people can effectively watch over it while it is used, '
                    'understand its output, and intervene or stop it.',
        'measured': 'Autonomy is the share of automatic decisions; human oversight combines the review rate and the '
                    'override rate. Fires when autonomy is 70 or more and oversight is below 50.',
        'limitation': 'A high review rate does not prove oversight is effective (people may simply approve what the '
                      'system suggests).'},
    'EUAIA-ART10-BIAS': {
        'title': 'Bias in data and outcomes', 'official_title': 'Data and data governance',
        'indicator': ['bias_exposure'], 'severity': 'medium',
        'condition_text': 'bias_exposure >= 60', 'fires_when': 'Bias exposure is 60 or higher',
        'meaning': 'Groups of people receive clearly different outcomes.',
        'where': SECTION_2, 'who': 'Providers',
        'requires': 'Data used to build and test the system must be suitable and examined for possible biases, and '
                    'biases that could harm people must be addressed.',
        'measured': 'Difference in favourable-outcome rate between groups in the logs. Fires at 60 or more.',
        'limitation': 'Art. 10 is about the development data; this is a proxy measured on live decisions, and needs a '
                      'group field in the logs.'},
    'EUAIA-ART13-TRANSPARENCY': {
        'title': 'Transparency', 'official_title': 'Transparency and provision of information to deployers',
        'indicator': ['transparency_level'], 'severity': 'medium',
        'condition_text': 'transparency_level < 45', 'fires_when': 'Transparency is below 45',
        'meaning': 'Too few decisions come with an explanation.',
        'where': SECTION_2, 'who': 'Providers',
        'requires': 'The system must be transparent enough for deployers to interpret its output and use it properly, '
                    'with clear instructions for use.',
        'measured': 'Share of decisions that come with an explanation. Fires below 45.',
        'limitation': 'Art. 13 concerns information to deployers; the explanation rate is a proxy. A separate right to '
                      'an explanation for affected people is in Art. 86.'},
    'EUAIA-ART10-DATA-GOVERNANCE': {
        'title': 'Handling of sensitive data', 'official_title': 'Data and data governance',
        'indicator': ['data_sensitivity'], 'severity': 'lower',
        'condition_text': 'data_sensitivity >= 70', 'fires_when': 'Data sensitivity is 70 or higher',
        'meaning': 'The system mostly works with sensitive data, which needs careful handling.',
        'where': SECTION_2, 'who': 'Providers',
        'requires': 'Data practices must be managed: where data comes from, how it is prepared and how sensitive data '
                    'is handled.',
        'measured': 'Average sensitivity level of data in the decisions. Fires at 70 or more.',
        'limitation': 'Shows how sensitive the data is, not how well it is governed.'},
    'EUAIA-ART72-MONITORING': {
        'title': 'Post-market monitoring',
        'official_title': 'Post-market monitoring by providers and post-market monitoring plan for high-risk AI '
                          'systems',
        'indicator': ['temporal_adaptivity'], 'severity': 'lower',
        'condition_text': 'temporal_adaptivity >= 65', 'fires_when': 'Temporal adaptivity is 65 or higher',
        'meaning': 'The model changes often or its confidence drifts, so it must be watched closely.',
        'where': 'Chapter IX, Section 1', 'who': 'Providers',
        'requires': 'After the system is on the market, the provider must actively collect and analyse data on its '
                    'performance during its life and follow a monitoring plan.',
        'measured': 'How often the model is updated and how much its confidence drifts. Fires at 65 or more because '
                    'fast-changing systems need stronger monitoring.',
        'limitation': 'Measures change and drift; it cannot show that a monitoring plan exists.'},
    'EUAIA-ART11-DOCUMENTATION': {
        'title': 'Technical documentation', 'official_title': 'Technical documentation',
        'indicator': ['documentation_completeness'], 'severity': 'lower',
        'condition_text': 'documentation_completeness <= 40', 'fires_when': 'Documentation completeness is 40 or lower',
        'meaning': 'Most of the expected documents are missing.',
        'where': SECTION_2 + '; content set out in Annex IV', 'who': 'Providers',
        'requires': 'Technical documentation showing compliance must be prepared before the system is placed on the '
                    'market and kept up to date.',
        'measured': 'Share of six documentation items present. Fires at 40 or less.',
        'limitation': 'Counts items present; it does not judge their quality. Article 11 was amended by Regulation (EU) '
                      '2026/1744.'},
    'EUAIA-ART12-RECORD-KEEPING': {
        'title': 'Record-keeping', 'official_title': 'Record-keeping',
        'indicator': ['logging_traceability'], 'severity': 'lower',
        'condition_text': 'logging_traceability <= 40', 'fires_when': 'Logging and traceability is 40 or lower',
        'meaning': 'Log entries are too incomplete to reconstruct what the system did.',
        'where': SECTION_2, 'who': 'Providers',
        'requires': 'The system must be able to record events automatically over its lifetime so that its operation can '
                    'be traced.',
        'measured': 'Share of log entries with all required fields. Fires at 40 or less.',
        'limitation': "Art. 12 is about the system's logging capability; entry completeness is a proxy."},
    'EUAIA-ART15-ROBUSTNESS': {
        'title': 'Accuracy, robustness and cybersecurity',
        'official_title': 'Accuracy, robustness and cybersecurity',
        'indicator': ['robustness_security'], 'severity': 'medium',
        'condition_text': 'robustness_security <= 40', 'fires_when': 'Robustness and security is 40 or lower',
        'meaning': 'Incidents, unstable confidence or missing security measures weaken the system.',
        'where': SECTION_2, 'who': 'Providers',
        'requires': 'The system must perform consistently at an appropriate level of accuracy and be resilient to '
                    'errors, faults and attempts to manipulate it.',
        'measured': 'Half from log stability (incident rate and confidence stability), half from the security '
                    'checklist. Fires at 40 or less.',
        'limitation': 'Not a real accuracy test or penetration test.'},
    'EUAIA-ART27-FRIA': {
        'title': 'Fundamental rights impact assessment',
        'official_title': 'Fundamental rights impact assessment for high-risk AI systems',
        'indicator': ['impact_assessment_coverage'], 'severity': 'lower',
        'condition_text': 'impact_assessment_coverage <= 40', 'fires_when': 'Impact assessment coverage is 40 or lower',
        'meaning': "The effect on people's fundamental rights has not been assessed yet.",
        'where': 'Chapter III, Section 3',
        'who': 'Certain deployers (public bodies, private entities providing public services, and deployers of Annex III '
               'point 5(b) and 5(c) systems)',
        'requires': 'Before first use, covered deployers must assess how the system could affect fundamental rights of '
                    'the people it touches.',
        'measured': 'Checklist status. Fires at 40 or less. If the duty does not apply, the indicator is set to 100 and '
                    'flagged.',
        'limitation': 'Applies to specific deployers only. Article 27 was amended by Regulation (EU) 2026/1744.'},
}
# The same for all ten rules.
APPLIES_FROM = '2 Dec 2027 for Annex III systems, 2 Aug 2028 for Annex I products.'
READINESS_NOTE = ('All ten rules relate to obligations for high-risk AI systems. For systems in other classes the check '
                  'is a readiness indicator, not a legal duty.')

REGULATION = {
    'text': 'Regulation (EU) 2024/1689 (the AI Act), as amended by Regulation (EU) 2026/1744 (the Digital Omnibus on '
            'AI). Ten checks give the conformity gap.',
    'url': 'https://eur-lex.europa.eu/eli/reg/2024/1689/oj',
    'formula': 'Weights of the rules that fire are added, 2.0 is subtracted, and a sigmoid curve turns the result into '
               '0-100%.',
    'dates_note': 'Dates as amended by Regulation (EU) 2026/1744; check EUR-Lex before citing.',
    'footer': 'Plain-language summaries were written by the project team. The legal text is the Regulation itself. '
              'Limits and weights are project assumptions, not numbers from the Act.',
}
# iso: the day from which the entry counts as "applies"
TIMELINE = [
    {'iso': '2025-02-02', 'date': '2 Feb 2025', 'text': 'Prohibited practices', 'article': 'Art. 5'},
    {'iso': '2026-08-02', 'date': 'Aug 2026', 'text': 'Transparency duties', 'article': 'Art. 50'},
    {'iso': '2027-12-02', 'date': '2 Dec 2027', 'text': 'High-risk obligations for Annex III systems',
     'article': 'Art. 6(2)'},
    {'iso': '2028-08-02', 'date': '2 Aug 2028',
     'text': 'High-risk obligations for safety components of products under Annex I', 'article': 'Art. 6(1)'},
]
GLOSSARY = [
    {'term': 'AI system', 'article': 'Art. 3',
     'text': 'A machine-based system that works with some degree of autonomy and derives outputs such as predictions, '
             'recommendations or decisions from the input it receives.'},
    {'term': 'Provider', 'article': 'Art. 3',
     'text': 'The party that develops an AI system, or has it developed, and places it on the market or puts it into '
             'service under its own name.'},
    {'term': 'Deployer', 'article': 'Art. 3',
     'text': 'The party that uses an AI system under its authority. Private, non-professional use does not count.'},
    {'term': 'High-risk AI system', 'article': 'Art. 6',
     'text': 'A system classified under Art. 6, either through a use case listed in Annex III or through a product '
             'covered by Annex I.'},
    {'term': 'Annex III', 'article': 'Art. 6(2)',
     'text': 'The list of high-risk use cases, for example creditworthiness checks or emergency patient triage.'},
    {'term': 'Annex I', 'article': 'Art. 6(1)',
     'text': 'The list of EU product laws, for example on machinery, vehicles and medical devices. AI that is a safety '
             'component of such a product, or is the product, can be high-risk.'},
    {'term': 'Conformity assessment', 'article': 'Art. 3',
     'text': 'The process that shows whether a high-risk AI system meets the requirements of the Act.'},
    {'term': 'Human oversight', 'article': 'Art. 14',
     'text': 'People can follow what the system does while it is used, understand its output, and intervene or stop '
             'it.'},
    {'term': 'Post-market monitoring', 'article': 'Art. 72',
     'text': 'The provider collects and analyses data on how the system performs after it is on the market.'},
    {'term': 'Fundamental rights impact assessment (FRIA)', 'article': 'Art. 27',
     'text': "A check that certain deployers make before first use: how could the system affect people's fundamental "
             'rights?'},
    {'term': 'Serious incident', 'article': 'Art. 3 and 73',
     'text': 'An incident or malfunction that leads to serious harm, for example to health, property or fundamental '
             'rights. Providers must report it under Art. 73.'},
    {'term': 'Conformity gap', 'article': '', 'own': True,
     'text': 'The percentage calculated on this page from the rules that fire. It describes readiness; it is not a '
             'legal finding.'},
]
EU_CLASSES = [
    {'name': 'Prohibited', 'basis': 'Art. 5', 'colour': 'red',
     'text': 'Practices that may not be used at all.'},
    {'name': 'High-risk', 'basis': 'Art. 6 with Annex III or Annex I', 'colour': 'orange',
     'text': 'Allowed, but with the strict requirements that the ten rules below refer to.'},
    {'name': 'Limited', 'basis': 'Art. 50', 'colour': 'amber',
     'text': 'Transparency obligations, for example telling people that they are talking to an AI system.'},
    {'name': 'Minimal', 'basis': 'No specific obligations', 'colour': 'green',
     'text': 'Everything that does not fall into the other classes.'},
]
CLASSES_NOTE = ("'Limited' and 'Minimal' are common shorthand; the Act itself speaks of AI systems with specific "
                'transparency obligations (Art. 50).')


def rule_catalogue():
    """All rules with their presentation data, ordered as they are evaluated."""
    return [{**rule, **RULE_DETAILS[rule['code']], 'article_label': rule['article'], 'applies_from': APPLIES_FROM,
             'article_number': rule['article'].split()[-1]} for rule in RULES]
