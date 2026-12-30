import json
import logging
from typing import Dict, List, TypedDict

from django.conf import settings

from .governance.eu_class import classify_eu_ai_act
from .governance.rules import RULES, bounded as _bounded, evaluate_rules, has_all_sliders, rule_active as _rule_active
from .governance.trace import AgentTrace

try:
    from langchain_groq import ChatGroq
    from langchain_core.messages import HumanMessage, SystemMessage
    from langgraph.graph import END, StateGraph
except Exception:
    ChatGroq = None
    HumanMessage = None
    SystemMessage = None
    StateGraph = None
    END = None

logger = logging.getLogger(__name__)


class GovernanceState(TypedDict, total=False):
    payload: Dict
    risk_score: float
    risk_tier: str
    shap_explanation: List[Dict]
    triggered_rules: List[Dict]
    violation_probability: float
    compliance_status: str
    agent_summary: str
    # Added by the EU AI Act upgrade
    conformity_gap: float
    baseline_formula_tier: str
    baseline_risk_score: float
    ml_risk_tier: str
    ml_probabilities: Dict
    eu_profile: Dict
    eu_ai_act: Dict
    needs_input: List[Dict]
    agent_trace: List[Dict]
    use_llm: bool


DOMAIN_WEIGHT = {
    'healthcare': 14,
    'finance': 12,
    'autonomous': 16,
}


def _risk_node(state: GovernanceState) -> GovernanceState:
    payload = state['payload']
    features = {
        'autonomy_level': _bounded(payload.get('autonomy_level')),
        'human_oversight_gap': 100 - _bounded(payload.get('human_oversight')),
        'data_sensitivity': _bounded(payload.get('data_sensitivity')),
        'transparency_gap': 100 - _bounded(payload.get('transparency_level')),
        'temporal_adaptivity': _bounded(payload.get('temporal_adaptivity')),
        'bias_exposure': _bounded(payload.get('bias_exposure')),
        'safety_impact': _bounded(payload.get('safety_impact')),
        'domain_weight': DOMAIN_WEIGHT.get(payload.get('domain'), 10),
    }
    weights = {
        'autonomy_level': 0.21,
        'human_oversight_gap': 0.17,
        'data_sensitivity': 0.14,
        'transparency_gap': 0.11,
        'temporal_adaptivity': 0.10,
        'bias_exposure': 0.12,
        'safety_impact': 0.15,
        'domain_weight': 1.00,
    }
    contributions = []
    score = 0
    for key, value in features.items():
        contribution = value * weights[key]
        score += contribution
        contributions.append({
            'feature': key.replace('_', ' ').title(),
            'value': value,
            'impact': round(contribution, 2),
            'contribution': round(contribution, 2),
            'direction': 'increases' if contribution > 0 else 'neutral',
            'method': 'value_x_weight (legacy)',
        })
    score = round(max(0, min(100, score)), 2)
    if score < 25:
        tier = 'minimal'
    elif score < 50:
        tier = 'limited'
    elif score < 75:
        tier = 'high'
    else:
        tier = 'unacceptable'
    logger.info(
        'Risk classification completed system=%s domain=%s tier=%s score=%s',
        payload.get('system_name'),
        payload.get('domain'),
        tier,
        score,
    )
    trace = AgentTrace(state.get('agent_trace')).add(
        'risk_classifier', 'baseline formula', tier, 'weighted formula score %s' % score,
        'domain=%s' % payload.get('domain'))
    return {
        **state,
        'agent_trace': trace.to_list(),
        'risk_score': score,
        'risk_tier': tier,
        'shap_explanation': sorted(contributions, key=lambda item: item['impact'], reverse=True),
    }


def _ml_assessment(payload):
    """Return (prediction, SHAP items, reason). The first two are None when the models were not used."""
    if not has_all_sliders(payload):
        return None, None, 'legacy mode: not all 11 sliders were provided'
    try:
        from ml.explain import explain
        from ml.predict import predict_tier

        prediction = predict_tier(payload, payload.get('domain'))
        if prediction is None:
            return None, None, 'no usable model artifacts (run train_models)'
        explanation = explain(payload, payload.get('domain'), prediction['tier'])
        return prediction, explanation, 'ensemble of Random Forest and ResNet; ' + explanation[0]['method']
    except Exception as exc:
        logger.exception('ML assessment failed system=%s', payload.get('system_name'))
        return None, None, 'ML step failed (%s)' % type(exc).__name__


def _compliance_node(state: GovernanceState) -> GovernanceState:
    payload = state['payload']
    triggered, probability = evaluate_rules(payload)
    eu_ai_act = classify_eu_ai_act(state.get('eu_profile'))
    formula_tier = risk_tier = state['risk_tier']
    update = {}

    prediction, explanation, reason = _ml_assessment(payload)
    if prediction:
        risk_tier = prediction['tier_name']
        update = {
            'ml_risk_tier': prediction['tier_name'],
            'ml_probabilities': prediction['probabilities'],
            'shap_explanation': explanation,
        }
    else:
        reason = 'formula tier used, ' + reason
    if eu_ai_act['eu_class'] == 'Prohibited':
        risk_tier = 'unacceptable'
        reason += '; prohibited practice (Art. 5) sets the tier to unacceptable'

    if probability >= 75 or risk_tier == 'unacceptable':
        status = 'Critical violation risk'
    elif probability >= 45 or risk_tier == 'high':
        status = 'Enhanced review required'
    else:
        status = 'Policy aligned with monitoring'
    codes = [rule['code'] for rule in triggered]
    logger.info(
        'Compliance check completed system=%s tier=%s violation_probability=%s triggered_rules=%s status=%s',
        payload.get('system_name'),
        risk_tier,
        probability,
        codes,
        status,
    )
    trace = AgentTrace(state.get('agent_trace')).add(
        'compliance_engine', 'rules, EU AI Act class and tier', status,
        'conformity gap %s%%, class %s, tier %s (%s)' % (probability, eu_ai_act['eu_class'], risk_tier, reason),
        'rules fired: %s' % (', '.join(codes) or 'none'))
    return {
        **state,
        'triggered_rules': triggered,
        'violation_probability': probability,
        'conformity_gap': probability,
        'compliance_status': status,
        'risk_tier': risk_tier,
        'baseline_formula_tier': formula_tier,
        'baseline_risk_score': state.get('risk_score'),
        'eu_ai_act': eu_ai_act,
        **update,
        'agent_trace': trace.to_list(),
    }


def _local_summary(state: GovernanceState) -> str:
    rules = state.get('triggered_rules') or []
    rule_text = ', '.join([rule['code'] for rule in rules]) if rules else 'no major rule breach'
    top_features = ', '.join([item['feature'] for item in state.get('shap_explanation', [])[:3]])
    summary = (
        'The system is classified as {tier} risk with a score of {score}. '
        'The compliance engine estimates {prob}% violation probability and found {rules}. '
        'Main explainability drivers are {features}. Recommended action: {action}.'
    ).format(
        tier=state.get('risk_tier'),
        score=state.get('risk_score'),
        prob=state.get('violation_probability'),
        rules=rule_text,
        features=top_features or 'not available',
        action=state.get('compliance_status'),
    )
    return summary + _eu_ai_act_summary(state)


def _eu_ai_act_summary(state: GovernanceState) -> str:
    """Extra sentences for assessments with a system profile or an ML result; empty for legacy runs."""
    lines = []
    eu_ai_act = state.get('eu_ai_act') or {}
    if state.get('eu_profile'):
        lines.append('EU AI Act class: {eu_class} ({legal_basis}; {applies_from}).'.format(**eu_ai_act))
        lines.append('The percentage is a conformity gap (readiness), not a legal violation.')
    if state.get('ml_risk_tier'):
        rules = ['%s (%s)' % (rule['code'], rule['article']) for rule in state.get('triggered_rules') or []]
        lines.append('Rules fired: %s.' % (', '.join(rules) or 'none'))
        lines.append('Top SHAP factors for the predicted tier %s: %s.' % (state['ml_risk_tier'], ', '.join(
            '%s=%s (%+.3f)' % (item['feature'], item['value'], item['contribution'])
            for item in state['shap_explanation'][:5])))
    if state.get('needs_input'):
        lines.append('Estimated or missing inputs: %s.' % ', '.join(
            item['field'] for item in state['needs_input']))
    return ''.join('\n' + line for line in lines)


def _with_summary(state, summary, source):
    trace = AgentTrace(state.get('agent_trace')).add(
        'agentic_ai_explainer', 'summary', 'completed', 'text source: ' + source,
        'tier=%s' % state.get('risk_tier'))
    return {**state, 'agent_summary': summary, 'agent_trace': trace.to_list()}


def _agent_node(state: GovernanceState) -> GovernanceState:
    if state.get('use_llm') is False:
        return _with_summary(state, _local_summary(state), 'local summary (LLM switched off)')
    api_key = ''
    model = 'llama-3.1-8b-instant'
    if settings.configured:
        api_key = getattr(settings, 'GROQ_API_KEY', '') or getattr(settings, 'GROG_API_KEY', '')
        model = getattr(settings, 'GROQ_MODEL', model)
    if not api_key or ChatGroq is None:
        logger.info(
            'Using local governance summary system=%s reason=%s',
            state['payload'].get('system_name'),
            'missing_api_key' if not api_key else 'groq_import_unavailable',
        )
        return _with_summary(state, _local_summary(state), 'local summary')

    prompt = {
        'system': state['payload'].get('system_name'),
        'domain': state['payload'].get('domain'),
        'use_case': state['payload'].get('use_case'),
        'risk_tier': state.get('risk_tier'),
        'risk_score': state.get('risk_score'),
        'violation_probability': state.get('violation_probability'),
        'compliance_status': state.get('compliance_status'),
        'triggered_rules': state.get('triggered_rules'),
        'explainability': state.get('shap_explanation')[:5],
        'policy_context': state['payload'].get('policy_context'),
    }
    if state.get('eu_profile') or state.get('ml_risk_tier'):
        prompt['eu_ai_act'] = state.get('eu_ai_act')
        prompt['conformity_gap_percent'] = state.get('conformity_gap')
        prompt['estimated_or_missing_inputs'] = state.get('needs_input') or []
    try:
        logger.info('Calling Groq governance explainer system=%s model=%s', state['payload'].get('system_name'), model)
        llm = ChatGroq(api_key=api_key, model=model, temperature=0.2)
        response = llm.invoke([
            SystemMessage(content='You are an Agentic AI risk governance analyst. Produce concise browser-ready DSS output aligned with EU AI Act style risk tiers and ISO/IEC 23894 risk management. Repeat every number exactly as given and never recalculate or add one.'),
            HumanMessage(content='Create a clear governance assessment from this JSON:\n%s' % json.dumps(prompt)),
        ])
        logger.info('Groq governance explainer completed system=%s', state['payload'].get('system_name'))
        return _with_summary(state, response.content, 'Groq ' + model)
    except Exception as exc:
        logger.exception('Groq governance explainer failed system=%s', state['payload'].get('system_name'))
        return _with_summary(
            state, _local_summary(state) + ' Groq call failed: %s' % exc, 'local summary (Groq call failed)')


def _build_graph():
    if StateGraph is None:
        return None
    graph = StateGraph(GovernanceState)
    graph.add_node('risk_classifier', _risk_node)
    graph.add_node('compliance_engine', _compliance_node)
    graph.add_node('agentic_ai_explainer', _agent_node)
    graph.set_entry_point('risk_classifier')
    graph.add_edge('risk_classifier', 'compliance_engine')
    graph.add_edge('compliance_engine', 'agentic_ai_explainer')
    graph.add_edge('agentic_ai_explainer', END)
    return graph.compile()


def run_governance_assessment(payload, context=None):
    """Run the three-step pipeline. The optional context adds state from the log agents: eu_profile,
    needs_input, agent_trace and use_llm."""
    logger.info('LangGraph assessment started system=%s domain=%s', payload.get('system_name'), payload.get('domain'))
    graph = _build_graph()
    initial_state = {**(context or {}), 'payload': payload}
    if graph is None:
        logger.warning('LangGraph unavailable; running direct assessment pipeline system=%s', payload.get('system_name'))
        state = _risk_node(initial_state)
        state = _compliance_node(state)
        return _agent_node(state)
    result = graph.invoke(initial_state)
    logger.info('LangGraph assessment completed system=%s tier=%s', payload.get('system_name'), result.get('risk_tier'))
    return result
