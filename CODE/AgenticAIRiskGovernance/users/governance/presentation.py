"""View data for the pages and the PDF. Nothing here changes a stored number."""
import json
import re
from datetime import date
from pathlib import Path

from . import rules as rule_data
from . import uploads
from .rules import ALL_SLIDERS, canonical_rule_code, rule_catalogue
from .sliders import CHECKLIST_MISSING, DOC_FIELDS, SEC_FIELDS

METRICS_FILE = Path(__file__).resolve().parents[2] / 'ml' / 'artifacts' / 'metrics.json'

DOMAIN_LABELS = {'healthcare': 'Healthcare', 'finance': 'Finance', 'autonomous': 'Autonomous systems'}
TIERS = ('minimal', 'limited', 'high', 'unacceptable')

# label, and what a high value means
INDICATORS = {
    'autonomy_level': ('Autonomy', 'exposure'),
    'human_oversight': ('Human oversight', 'readiness'),
    'data_sensitivity': ('Data sensitivity', 'exposure'),
    'transparency_level': ('Transparency', 'readiness'),
    'temporal_adaptivity': ('Temporal adaptivity', 'exposure'),
    'bias_exposure': ('Bias exposure', 'exposure'),
    'safety_impact': ('Safety impact', 'exposure'),
    'logging_traceability': ('Logging and traceability', 'readiness'),
    'robustness_security': ('Robustness and security', 'readiness'),
    'documentation_completeness': ('Documentation', 'readiness'),
    'impact_assessment_coverage': ('Impact assessment', 'readiness'),
}
OTHER_FIELDS = {
    'annex_iii_area': 'Annex III area', 'annex_i_route': 'Annex I product route',
    'prohibited_practice_art5': 'Prohibited practice (Art. 5)',
    'interacts_with_people_art50': 'Interaction with people (Art. 50)',
    'domain': 'Domain', 'impact_area': 'Impact area',
    'fria_art27_status': 'Fundamental rights impact assessment (Art. 27)',
    **uploads.CHECKLIST_LABELS,
}
PROFILE_BASIS = {'inferred': ('Inferred', 'inferred'), 'assumed': ('Assumed', 'estimated'),
                 'not_provided': ('Not provided', 'na'), 'provided': ('Provided', 'checklist')}
CHECKLIST_WARNING = ('This result used inferred or estimated values. The conformity gap may be understated because '
                     'documentation, security and impact-assessment answers were not provided.')
STATUS = {
    'Critical violation risk': ('Critical gaps', 'red', 'Close the gaps below before relying on this system.'),
    'Enhanced review required': ('Enhanced review required', 'amber', 'An expert should review the points below.'),
    'Policy aligned with monitoring': ('Aligned, keep monitoring', 'green', 'No urgent gap was found.'),
}
AGENTS = {
    'SupervisorAgent': ('Supervisor', 'fa-sitemap'), 'DataQualityAgent': ('Data Quality', 'fa-broom'),
    'AssessmentAgent': ('Assessment', 'fa-gauge-high'), 'risk_classifier': ('Baseline classifier', 'fa-calculator'),
    'compliance_engine': ('Compliance', 'fa-scale-balanced'), 'agentic_ai_explainer': ('Explainer', 'fa-comment-dots'),
}
REPAIRS = (
    ('confidence_missing', 'Missing confidence replaced by the median'),
    ('confidence_out_of_range', 'Impossible confidence replaced by the median'),
    ('system_names_fixed', 'System names with wrong case fixed'),
    ('versions_filled', 'Missing versions filled'),
    ('actions_set_unknown', 'Missing actions marked as unknown'),
    ('duplicate_lines_dropped', 'Duplicate lines dropped (whole file)'),
    ('unparsed_lines', 'Unreadable lines skipped (whole file)'),
    ('incomplete_entries', 'Incomplete entries found'),
    ('repeated_decision_ids', 'Repeated decision ids found'),
    ('invalid_timestamps', 'Invalid timestamps found'),
)


def _json_list(value):
    try:
        data = json.loads(value or '[]')
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def readiness_wording(text):
    """The engine keeps its original wording; the pages speak of a conformity gap (readiness)."""
    text = re.sub(r'estimates ([\d.]+%) violation probability', r'estimates a conformity gap of \1', text or '')
    text = re.sub('violation probability', 'conformity gap', text, flags=re.I)
    text = text.replace('Recommended action:', 'Status:')
    text = text.replace('**', '')  # old Groq summaries contain Markdown
    return re.sub('critical violation risk', 'Critical gaps', text, flags=re.I)


def status_view(status):
    label, colour, advice = STATUS.get(status, (status, 'amber', ''))
    return {'label': label, 'colour': colour, 'advice': advice}


def gap_colour(gap):
    """Same limits as the status thresholds of the pipeline."""
    return 'red' if gap >= 75 else 'amber' if gap >= 45 else 'green'


def tier_colour(tier):
    return {'minimal': 'green', 'limited': 'amber', 'high': 'orange', 'unacceptable': 'red'}.get(tier, 'amber')


def field_label(name):
    return INDICATORS[name][0] if name in INDICATORS else OTHER_FIELDS.get(name, name.replace('_', ' ').capitalize())


def basis_view(basis):
    if basis is None:
        return {'label': 'Entered manually', 'kind': 'manual'}
    if basis.startswith('estimated'):
        return {'label': 'Estimated', 'kind': 'estimated'}
    if basis.startswith('not_applicable'):
        return {'label': 'Not applicable', 'kind': 'na'}
    if basis == 'checklist':
        return {'label': 'From checklist', 'kind': 'checklist'}
    if basis in ('profile_and_measured', 'measured_and_checklist'):
        return {'label': 'Measured + profile', 'kind': 'measured'}
    return {'label': 'Measured', 'kind': 'measured'}


def _profile_value(name, value):
    if name == 'domain':
        return DOMAIN_LABELS.get(value, value)
    if name == 'fria_art27_status':
        return uploads.FRIA.get(value, value)
    return value.capitalize() if value in ('yes', 'no', 'none') else value


def profile_view(profile):
    """One line per question; the two checklists are shown as one line each."""
    rows = []
    for name, item in (profile or {}).items():
        if name in DOC_FIELDS + SEC_FIELDS:
            continue
        label, kind = PROFILE_BASIS[item['basis']]
        rows.append({'label': field_label(name), 'value': _profile_value(name, item['value']), 'basis': label,
                     'kind': kind, 'evidence': item['evidence']})
    for title, fields in (('Documentation checklist', DOC_FIELDS), ('Security checklist', SEC_FIELDS)):
        answers = [(profile or {}).get(name, {}).get('value') for name in fields]
        known = sum(answer in ('yes', 'no') for answer in answers)
        if rows:
            label, kind = PROFILE_BASIS['provided' if known == len(fields) else 'not_provided']
            rows.append({'label': title, 'value': '%d of %d in place' % (answers.count('yes'), len(fields)) if known
                         else '', 'basis': label, 'kind': kind,
                         'evidence': '%d of %d questions answered' % (known, len(fields))})
    return rows


def class_uncertain(a):
    """A class below High-risk can be wrong when nothing in the log pointed to Annex III or Annex I."""
    return a.eu_ai_act_class not in ('High-risk', 'Prohibited') and any(
        (a.profile_values or {}).get(name, {}).get('basis') == 'assumed' for name in ('annex_iii_area', 'annex_i_route'))


def _estimate_warning(a):
    """Text of the amber card, or None when every input was measured or provided."""
    if CHECKLIST_MISSING in [(a.slider_basis or {}).get(name) for name in (
            'documentation_completeness', 'robustness_security', 'impact_assessment_coverage')]:
        return CHECKLIST_WARNING
    guessed = any(item['basis'] in ('inferred', 'assumed') for item in (a.profile_values or {}).values())
    return 'This result used inferred or estimated values.' if guessed or a.needs_input else None


def _readable(reason):
    reason = re.sub(r' or not one of: .*', '.', reason)
    reason = reason.replace('fria_art27_status', 'The impact assessment status').replace('impact_area', 'The impact area')
    for name in DOC_FIELDS + SEC_FIELDS:
        reason = reason.replace(name, field_label(name).lower())
    return reason


def refine_form(assessment):
    """Questions of the optional 'Improve this result' form, or None if the report cannot be refined."""
    if not uploads.can_refine(assessment):
        return None
    groups = []
    for title, names in uploads.REFINE_GROUPS:
        fields = []
        for name in names:
            item = assessment.profile_values.get(name) or {'value': '', 'basis': 'not_provided'}
            current = _profile_value(name, item['value'])
            fields.append({'name': name, 'label': field_label(name), 'options': uploads.REFINE_OPTIONS[name],
                           'keep': 'Keep: %s (%s)' % (current, PROFILE_BASIS[item['basis']][0].lower()) if current
                           else 'Not answered'})
        groups.append({'title': title, 'fields': fields})
    return {'groups': groups, 'actions': uploads.bias_actions(assessment)}


def rules_page_context():
    """Everything on the compliance rules page; all texts come from rules.py."""
    rules = rule_catalogue()
    heaviest = max(rule['weight'] for rule in rules)
    for rule in rules:
        rule['weight_percent'] = round(100 * rule['weight'] / heaviest)
        # Two rules share Art. 10, so they need a second name.
        shared = sum(other['official_title'] == rule['official_title'] for other in rules) > 1
        rule['check_name'] = rule['title'] if shared else ''
        rule['indicator_labels'] = [INDICATORS[name][0] for name in rule['indicator']]
    today = date.today().isoformat()
    return {
        'rules': rules,
        'articles': sorted({rule['article_number'] for rule in rules}, key=int),
        'regulation': rule_data.REGULATION,
        'readiness_note': rule_data.READINESS_NOTE,
        'timeline': [{**entry, 'applies': entry['iso'] <= today} for entry in rule_data.TIMELINE],
        'glossary': rule_data.GLOSSARY,
        'classes': rule_data.EU_CLASSES,
        'classes_note': rule_data.CLASSES_NOTE,
        'article_map': [{'label': INDICATORS[name][0], 'name': name,
                         'rules': [rule for rule in rules if name in rule['indicator']]} for name in ALL_SLIDERS],
    }


def fired_and_passed(stored_rules):
    """Stored rules (old or new codes) joined with today's titles, and the rules that did not fire."""
    catalogue = {rule['code']: rule for rule in rule_catalogue()}
    fired = []
    for rule in stored_rules:
        code = canonical_rule_code(rule.get('code', ''))
        fired.append({'title': code, 'article_label': 'Rule', 'severity': 'medium', **catalogue.get(code, {}),
                      'text': rule.get('text', ''), 'weight': rule.get('weight'), 'code': code})
    codes = {rule['code'] for rule in fired}
    return fired, [rule for rule in catalogue.values() if rule['code'] not in codes]


def _drivers(items):
    """The 8 strongest SHAP values as signed bar widths, or None for old value x weight records."""
    if not items or not str(items[0].get('method', '')).startswith('shap'):
        return None
    top = items[:8]
    largest = max(abs(item['contribution']) for item in top) or 1
    return [{**item, 'supports': item['contribution'] >= 0,
             'width': round(100 * abs(item['contribution']) / largest)} for item in top]


def report_context(assessment):
    a = assessment
    items = _json_list(a.shap_explanation)
    fired, passed = fired_and_passed(_json_list(a.triggered_rules))
    flagged = {name for rule in fired for name in rule.get('indicator', [])}
    basis = a.slider_basis or {}
    indicators = [{
        'name': name, 'label': INDICATORS[name][0], 'value': max(0, min(100, getattr(a, name))),
        'meaning': INDICATORS[name][1], 'basis': basis_view(basis.get(name)), 'flagged': name in flagged,
    } for name in ALL_SLIDERS if getattr(a, name) is not None]

    probabilities = [{'tier': tier, 'percent': round(100 * (a.ml_probabilities or {}).get(tier, 0), 1),
                      'colour': tier_colour(tier)} for tier in TIERS] if a.ml_probabilities else None
    quality = a.data_quality or None
    trace = [{
        'agent': AGENTS.get(entry.get('agent'), (entry.get('agent'), 'fa-gear'))[0],
        'icon': AGENTS.get(entry.get('agent'), ('', 'fa-gear'))[1],
        'step': entry.get('step', ''), 'decision': readiness_wording(entry.get('decision', '')),
        'colour': {'stop': 'red', 'ask': 'amber', 'retry': 'amber'}.get(entry.get('decision'), 'blue'),
        'reason': readiness_wording(entry.get('reason', '')), 'inputs': entry.get('inputs_summary', ''),
        'time': str(entry.get('timestamp', ''))[11:19],
    } for entry in a.agent_trace or []]
    gap = a.violation_probability
    return {
        'assessment': a,
        'legacy': not a.ml_risk_tier and not a.slider_basis,
        'domain': DOMAIN_LABELS.get(a.domain, a.domain),
        'status': status_view(a.compliance_status),
        'tier_colour': tier_colour(a.risk_tier),
        'probabilities': probabilities,
        'gap_colour': gap_colour(gap), 'gap_int': round(gap),
        'summary': readiness_wording(a.agent_summary),
        'fired': fired, 'passed': passed, 'rule_total': len(fired) + len(passed),
        'drivers': _drivers(items), 'driver_method': items[0].get('method', '') if items else '',
        'driver_tier': a.ml_risk_tier or a.risk_tier,
        'legacy_drivers': items,
        'indicators': indicators,
        'quality': quality,
        'repairs': [{'label': label, 'count': quality.get(key, 0)} for key, label in REPAIRS] if quality else [],
        'warnings': [{'label': field_label(item.get('field', '')), 'reason': _readable(item.get('reason', '')),
                      'value': item.get('value_used')} for item in a.needs_input or []],
        'trace': trace,
        'estimate_warning': _estimate_warning(a),
        'profile': profile_view(a.profile_values),
        'class_uncertain': class_uncertain(a),
        'refined_from': a.refined_from_id,
        'refinements': list(a.refinements.order_by('id').values_list('pk', flat=True)),
    }


def stopped_view(result):
    """A stopped agent run in plain words."""
    from .agents import MAX_BAD_CONFIDENCE, MIN_DECISIONS

    report = result.get('cleaning_report') or {}
    decisions = report.get('decisions')
    if decisions is None:
        advice = 'Check that the log contains decisions of this system and try again.'
    elif decisions < MIN_DECISIONS:
        advice = 'Export a longer period so that the log has at least %d decisions for this system.' % MIN_DECISIONS
    else:
        advice = ('Correct the confidence values at the source (a number from 0 to 1 in every decision line) so that '
                  'at most %d%% are missing or invalid, then upload the log again.' % (100 * MAX_BAD_CONFIDENCE))
    return {
        'system_id': result['system_id'], 'reason': result.get('stop_reason', ''), 'advice': advice,
        'decisions': decisions, 'confidence_missing': report.get('confidence_missing'),
        'confidence_out_of_range': report.get('confidence_out_of_range'),
    }


def home_context():
    """Live model metrics for the home page; a missing or broken file shows a dash."""
    try:
        metrics = json.loads(METRICS_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        metrics = {}

    def percent(model, key):
        value = (metrics.get(model) or {}).get(key)
        return '%.1f%%' % (100 * value) if isinstance(value, (int, float)) else '\N{EM DASH}'

    return {
        'metrics': [
            {'value': percent('ensemble', 'accuracy'), 'label': 'Ensemble accuracy'},
            {'value': percent('resnet', 'accuracy'), 'label': 'ResNet accuracy'},
            {'value': percent('random_forest', 'accuracy'), 'label': 'Random Forest accuracy'},
            {'value': percent('ensemble', 'macro_f1'), 'label': 'Ensemble macro-F1'},
        ],
        'counts': [{'value': len(rule_catalogue()), 'label': 'EU AI Act rules'},
                   {'value': len(ALL_SLIDERS), 'label': 'governance indicators'},
                   {'value': len(DOMAIN_LABELS), 'label': 'domains'}],
    }
