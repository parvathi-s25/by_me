"""Rule-based agents around the existing risk_classifier -> compliance_engine -> agentic_ai_explainer chain.

No LLM is needed. Every agent has run(state) -> state and records its decision in state['agent_trace'].
"""
import csv
import json
import logging
from pathlib import Path
from statistics import median

from .. import agentic_governance as pipeline
from .eu_class import missing_class_fields
from .infer import (
    ASSUMED, INFERRED, NOT_PROVIDED, PROVIDED, infer_profile, log_overview, supplied_profile, system_line,
)
from .logs import clean_events, parse_log
from .register import build_register_row
from .sliders import build_sliders
from .trace import AgentTrace

logger = logging.getLogger(__name__)

MIN_DECISIONS = 100
MAX_BAD_CONFIDENCE = 0.10
STOPPED, NEEDS_INPUT, COMPLETED = 'stopped', 'needs_input', 'completed'


def load_profiles(path):
    """{system_id: row} from a *_04b_System_Profile.csv style file. Every value stays text."""
    if not path:
        return {}
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        return {row['system_id'].strip().upper(): row for row in csv.DictReader(handle)}


def _traced(state, agent, step, decision, reason, inputs='', **changes):
    trace = AgentTrace(state.get('agent_trace')).add(agent, step, decision, reason, inputs)
    return {**state, **changes, 'agent_trace': trace.to_list()}


class DataQualityAgent:
    """Cleans the log and stops the run when a system's data is too thin or too damaged."""

    name = 'DataQualityAgent'

    def run(self, state):
        events, file_report = parse_log(state['log_path'])
        decisions, updates, window_days, reports = clean_events(events)
        system_id = state['system_id']
        inputs = '%s: %s' % (Path(state['log_path']).name,
                             ', '.join('%s=%s' % item for item in file_report.items()))
        if system_id not in reports:
            reason = 'system %s has no decisions in this log; found: %s' % (
                system_id, ', '.join(sorted(reports)) or 'none')
            return _traced(state, self.name, 'find system', 'stop', reason, inputs, status=STOPPED, stop_reason=reason)

        report = {**file_report, **reports[system_id]}
        count = report['decisions']
        bad_share = (report['confidence_missing'] + report['confidence_out_of_range']) / count
        reason = None
        if count < MIN_DECISIONS:
            reason = 'only %d valid decisions, at least %d are needed' % (count, MIN_DECISIONS)
        elif bad_share > MAX_BAD_CONFIDENCE:
            reason = '%.1f%% of decisions have missing or invalid confidence, the limit is %.0f%%' % (
                100 * bad_share, 100 * MAX_BAD_CONFIDENCE)
        if reason:
            return _traced(state, self.name, 'quality check', 'stop', reason, inputs, status=STOPPED,
                           stop_reason=reason, cleaning_report=report)
        fixes = ', '.join('%s=%s' % item for item in reports[system_id].items())
        return _traced(state, self.name, 'clean log', 'continue',
                       'bad confidence %.1f%%; %s' % (100 * bad_share, fixes), inputs, cleaning_report=report,
                       decisions=decisions, updates=updates, window_days=window_days)


class AssessmentAgent:
    """Turns the cleaned log and the profile into the register row and the 11 sliders.

    Without a profile it infers one from the log. A refinement brings profile_fields and the stored register.
    """

    name = 'AssessmentAgent'

    def run(self, state):
        system_id = state['system_id']
        source = 'refined in the report'
        if 'profile_fields' in state:
            profile = self._as_profile(state['profile_fields'], state.get('system_name'))
        else:
            profile = load_profiles(state.get('profile_path')).get(system_id)
            source = 'found'
            if profile:
                state = {**state, 'profile_fields': supplied_profile(profile, state['domain'])}
            else:
                state, profile = self._infer(state)
                source = 'inferred from the log'
        state = {**state, 'domain': state['profile_fields']['domain']['value']}
        if state['domain'] not in pipeline.DOMAIN_WEIGHT:
            reason = 'the domain could not be detected from the log and was not given'
            return _traced(state, self.name, 'find domain', 'stop', reason, status=STOPPED, stop_reason=reason)
        register = state.get('register') or build_register_row(
            system_id, state['decisions'], state['updates'], state['window_days'], profile)
        sliders, basis, needs_input = build_sliders(register, profile, state.get('bias_estimate'))
        for field in missing_class_fields(profile):
            needs_input.append({'field': field, 'value_used': None, 'basis': 'missing',
                                'reason': 'Needed for the EU AI Act class; not answered in the profile.'})
        return _traced(
            state, self.name, 'build register and sliders', 'ask' if needs_input else 'continue',
            'estimated or missing: %s' % ', '.join(i['field'] for i in needs_input) if needs_input
            else 'all sliders measured or taken from the checklist',
            '%d decisions, profile %s' % (register['decisions'], source),
            profile=profile, register=register, sliders=sliders, slider_basis=basis, needs_input=needs_input)


    @staticmethod
    def _as_profile(fields, system_name):
        return {**{name: field['value'] for name, field in fields.items()}, 'system_name': system_name}

    def _infer(self, state):
        """Infer the profile and record each value with its evidence in the trace."""
        overview = log_overview(state['decisions'])
        name, actions = overview[state['system_id']]
        fields = infer_profile(name, actions, [system_line(*item) for item in overview.values()])
        if state['domain']:
            fields['domain'] = {'value': state['domain'], 'basis': PROVIDED, 'evidence': 'given with the request'}
        unknown = [field for field, item in fields.items() if item['basis'] == NOT_PROVIDED]
        for field, item in fields.items():
            if item['basis'] in (INFERRED, ASSUMED):
                state = _traced(state, self.name, 'profile inference: %s' % field, item['basis'], '%s %s = %s (%s)' % (
                    item['basis'], field, item['value'], item['evidence']), 'system name and actions')
        if unknown:
            state = _traced(state, self.name, 'profile inference: open questions', 'ask',
                            'not provided: %s' % ', '.join(unknown), 'system name and actions')
        return {**state, 'profile_fields': fields}, self._as_profile(fields, name)


class ComplianceAgent:
    """Stand-alone wrapper for the pipeline's compliance_engine node (needs risk_tier in the state)."""

    name = 'compliance_engine'

    def run(self, state):
        return pipeline._compliance_node(state)


class ExplainerAgent:
    """Stand-alone wrapper for the pipeline's agentic_ai_explainer node."""

    name = 'agentic_ai_explainer'

    def run(self, state):
        return pipeline._agent_node(state)


class SupervisorAgent:
    """Runs all steps, retries a failed step once and decides: continue, ask or stop."""

    name = 'SupervisorAgent'
    # Working data that must not end up in the JSON-friendly result.
    _internal = ('decisions', 'updates', 'log_path', 'profile_path', 'request')

    def __init__(self, data_quality=None, assessment=None):
        self.agents = [data_quality or DataQualityAgent(), assessment or AssessmentAgent()]

    def run(self, state):
        state = _traced({'needs_input': [], **state}, self.name, 'start', 'continue',
                        state.get('request', 'assessment requested'),
                        'system=%s domain=%s' % (state['system_id'], state['domain'] or 'to be inferred'))
        if state['domain'] and state['domain'] not in pipeline.DOMAIN_WEIGHT:
            reason = 'unknown domain %s' % state['domain']
            return self._finish({**state, 'status': STOPPED, 'stop_reason': reason})
        for agent in self.agents:
            state = self._attempt(agent.name, agent.run, state)
            if state.get('status') == STOPPED:
                return self._finish(state)
        state = self._attempt('pipeline', self._run_pipeline, state)
        if state.get('status') != STOPPED:
            state['status'] = NEEDS_INPUT if state['needs_input'] else COMPLETED
        return self._finish(state)

    def _attempt(self, name, function, state):
        for attempt in (1, 2):
            try:
                return function(state)
            except Exception as exc:
                logger.exception('Agent step failed step=%s attempt=%s', name, attempt)
                reason = '%s failed: %s: %s' % (name, type(exc).__name__, exc)
                state = _traced(state, self.name, name, 'retry' if attempt == 1 else 'stop', reason)
        return {**state, 'status': STOPPED, 'stop_reason': reason}

    @staticmethod
    def _run_pipeline(state):
        payload = {
            'system_name': state['profile'].get('system_name') or state['system_id'],
            'domain': state['domain'],
            'use_case': 'Log-based assessment of %s (%d decisions)' % (
                state['system_id'], state['register']['decisions']),
            'policy_context': '',
            **state['sliders'],
        }
        context = {key: state.get(key) for key in ('needs_input', 'agent_trace', 'use_llm')}
        return {**state, **pipeline.run_governance_assessment(payload, {**context, 'eu_profile': state['profile']})}

    def _finish(self, state):
        decision = {STOPPED: 'stop', NEEDS_INPUT: 'ask', COMPLETED: 'continue'}[state['status']]
        reason = state.get('stop_reason') or (
            'finished, but %d inputs are estimated or missing' % len(state['needs_input'])
            if state['needs_input'] else 'finished, all inputs available')
        state = _traced(state, self.name, 'finish', decision, reason, 'status=%s' % state['status'])
        return {key: value for key, value in state.items() if key not in self._internal}


def run_log_assessment(log_path, profile_path, system_id, domain=None, bias_estimate=None, use_llm=True):
    """Assess one system from its raw log. The result always has a status and an agent_trace.

    Without a profile the Assessment Agent infers one; without a domain it infers that as well.
    """
    return SupervisorAgent().run({
        'log_path': str(log_path), 'profile_path': str(profile_path) if profile_path else None,
        'system_id': str(system_id).strip().upper(), 'domain': domain,
        'bias_estimate': bias_estimate, 'use_llm': use_llm,
    })


def run_refinement(system_id, system_name, register, profile_fields, cleaning_report, request):
    """Repeat an assessment from its stored register values with other profile answers. No log is needed."""
    supervisor = SupervisorAgent()
    supervisor.agents = [AssessmentAgent()]
    return supervisor.run({
        'system_id': system_id, 'system_name': system_name, 'domain': profile_fields['domain']['value'],
        'register': register, 'profile_fields': profile_fields, 'cleaning_report': cleaning_report,
        'request': request, 'use_llm': False})


def list_systems(log_path):
    """All system ids that have decisions in the log."""
    return sorted(clean_events(parse_log(log_path)[0])[3])


def measured_bias_median(log_path, profile_path):
    """Median bias slider of the systems whose bias can be measured, or None if there are none."""
    decisions, updates, window_days, reports = clean_events(parse_log(log_path)[0])
    profiles = load_profiles(profile_path)
    measured = []
    for system_id in reports:
        profile = profiles.get(system_id, {})
        sliders, basis, _ = build_sliders(
            build_register_row(system_id, decisions, updates, window_days, profile), profile)
        if basis['bias_exposure'] == 'measured':
            measured.append(sliders['bias_exposure'])
    return median(measured) if measured else None


def save_assessment(result, loginid='log-agent', user_name='Log assessment', **extra):
    """Store a finished result as an AgenticRiskAssessment. extra sets further model fields."""
    from ..models import AgenticRiskAssessment

    if result['status'] == STOPPED:
        raise ValueError('A stopped assessment has no result to save')
    payload = result['payload']
    data_quality = {**result['cleaning_report'], 'model_updates': result['register']['model_updates']}
    fields = dict(
        loginid=loginid, user_name=user_name, system_name=payload['system_name'], domain=payload['domain'],
        use_case=payload['use_case'], policy_context=payload['policy_context'],
        risk_tier=result['risk_tier'], risk_score=result['risk_score'],
        violation_probability=result['violation_probability'], compliance_status=result['compliance_status'],
        triggered_rules=json.dumps(result['triggered_rules']),
        shap_explanation=json.dumps(result['shap_explanation']),
        agent_summary=result['agent_summary'], eu_ai_act_class=result['eu_ai_act']['eu_class'],
        eu_legal_basis=result['eu_ai_act']['legal_basis'], eu_applies_from=result['eu_ai_act']['applies_from'],
        ml_risk_tier=result.get('ml_risk_tier', ''), ml_probabilities=result.get('ml_probabilities'),
        agent_trace=result['agent_trace'], needs_input=result['needs_input'],
        baseline_formula_tier=result['baseline_formula_tier'], data_quality=data_quality,
        slider_basis=result['slider_basis'], profile_values=result['profile_fields'],
        register_values=result['register'], source_line_count=data_quality['lines_read'], **result['sliders'])
    return AgenticRiskAssessment.objects.create(**{**fields, **extra})
