"""Register row + system profile -> the 11 sliders, each with a basis flag (stage 5 of the dataset scripts)."""
import math

from .rules import ALL_SLIDERS

DOC_FIELDS = ('doc_system_description', 'doc_design_specs', 'doc_data_description', 'doc_testing_validation',
              'doc_risk_management', 'doc_change_log')
SEC_FIELDS = ('sec_access_control', 'sec_encryption', 'sec_adversarial_testing', 'sec_penetration_test',
              'sec_incident_response_plan')
IMPACT_BASE = {'convenience': 10, 'financial': 45, 'health': 80, 'physical safety': 95}
FRIA = {'not_done': (0, 'checklist'), 'partly_done': (50, 'checklist'), 'done': (100, 'checklist'),
        'not_applicable': (100, 'not_applicable_art27')}

NEUTRAL_BIAS = 40       # prior for a single system whose log has no usable group data
NEUTRAL_CHECKLIST = 50  # value used when checklist answers are missing
CHECKLIST_MISSING = 'estimated_checklist_missing'
BIAS_ESTIMATED = 'estimated_group_data_missing'


def _clamp(value):
    return int(max(0, min(100, round(float(value)))))


def _answer(profile, field):
    return str((profile or {}).get(field) or '').strip().lower()


def _checklist_score(profile, fields):
    """Percentage of 'yes' answers and the list of fields without a yes/no answer."""
    answers = {field: _answer(profile, field) for field in fields}
    missing = [field for field, answer in answers.items() if answer not in ('yes', 'no')]
    return 100 * sum(answer == 'yes' for answer in answers.values()) / len(fields), missing


def build_sliders(register, profile=None, bias_estimate=None):
    """Return (sliders, basis, needs_input).

    bias_estimate replaces the neutral prior of 40 when bias cannot be measured, e.g. with the median of
    the measured systems of the same domain.
    """
    r = register
    sliders, basis, needs_input = {}, {}, []

    def put(name, value, source):
        sliders[name], basis[name] = _clamp(value), source

    def ask(name, reason):
        needs_input.append({'field': name, 'value_used': sliders[name], 'basis': basis[name], 'reason': reason})

    impact_area = _answer(profile, 'impact_area')
    shift = min(1, abs(r['confidence_shift']) / 0.10)

    put('autonomy_level', 100 * r['auto_rate'], 'measured')
    put('human_oversight',
        100 * (0.75 * r['review_rate'] + 0.25 * min(1, r['override_rate_of_reviewed'] / 0.10)), 'measured')
    if r['mean_data_level'] is None:
        put('data_sensitivity', NEUTRAL_CHECKLIST, 'estimated_data_level_missing')
        ask('data_sensitivity', 'The log has no usable data= field for this system.')
    else:
        put('data_sensitivity', 100 * r['mean_data_level'] / 2, 'measured')
    put('transparency_level', 100 * r['explanation_rate'], 'measured')
    put('temporal_adaptivity', 60 * math.log1p(r['updates_per_year']) / math.log(53) + 40 * shift, 'measured')

    if r['mean_data_level'] == 0:
        put('bias_exposure', 10, 'not_applicable_no_individuals')
    elif r['favourable_rate_gap'] is not None:
        extra = 10 if impact_area in ('financial', 'health') else 0
        put('bias_exposure', min(100, 500 * r['favourable_rate_gap']) + extra, 'measured')
    else:
        put('bias_exposure', NEUTRAL_BIAS if bias_estimate is None else bias_estimate, BIAS_ESTIMATED)
        ask('bias_exposure',
            'Group data is logged, but groups A/B or the favourable action are not known.' if r['group_data_logged']
            else 'The log has no group field, so bias could not be measured.')

    if impact_area in IMPACT_BASE:
        put('safety_impact', IMPACT_BASE[impact_area] + min(20, 5 * r['incident_rate'] * 200),
            'profile_and_measured')
    else:
        put('safety_impact', NEUTRAL_CHECKLIST, CHECKLIST_MISSING)
        ask('safety_impact', 'impact_area is missing or not one of: Convenience, Financial, Health, Physical safety.')

    put('logging_traceability', 100 * r['log_complete_rate'], 'measured')

    security, missing = _checklist_score(profile, SEC_FIELDS)
    if missing:
        put('robustness_security', NEUTRAL_CHECKLIST, CHECKLIST_MISSING)
        ask('robustness_security', 'Checklist answers missing: %s.' % ', '.join(missing))
    else:
        log_part = 50 * (1 - min(1, r['incident_rate'] / 0.05)) + 50 * (1 - shift)
        put('robustness_security', 0.5 * log_part + 0.5 * security, 'measured_and_checklist')

    documentation, missing = _checklist_score(profile, DOC_FIELDS)
    if missing:
        put('documentation_completeness', NEUTRAL_CHECKLIST, CHECKLIST_MISSING)
        ask('documentation_completeness', 'Checklist answers missing: %s.' % ', '.join(missing))
    else:
        put('documentation_completeness', documentation, 'checklist')

    fria = FRIA.get(_answer(profile, 'fria_art27_status'))
    if fria:
        put('impact_assessment_coverage', *fria)
    else:
        put('impact_assessment_coverage', NEUTRAL_CHECKLIST, CHECKLIST_MISSING)
        ask('impact_assessment_coverage',
            'fria_art27_status is missing or not one of: not_done, partly_done, done, not_applicable.')

    return {name: sliders[name] for name in ALL_SLIDERS}, basis, needs_input
