import json
import logging
import math
from typing import Dict, List, TypedDict

from django.conf import settings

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


DOMAIN_WEIGHT = {
    'healthcare': 14,
    'finance': 12,
    'autonomous': 16,
}

RULES = [
    {
        'code': 'EU-AI-HIGH-AUTONOMY',
        'weight': 1.20,
        'text': 'High autonomy with weak human oversight requires high-risk controls.',
    },
    {
        'code': 'TRANSPARENCY-LOW',
        'weight': 0.95,
        'text': 'Low explainability weakens transparency and accountability.',
    },
    {
        'code': 'SENSITIVE-DATA',
        'weight': 0.90,
        'text': 'Sensitive data processing requires stronger governance controls.',
    },
    {
        'code': 'BIAS-EXPOSURE',
        'weight': 1.05,
        'text': 'Bias exposure may create unfair or discriminatory outcomes.',
    },
    {
        'code': 'SAFETY-CRITICAL',
        'weight': 1.30,
        'text': 'Safety-critical impact requires human escalation and auditability.',
    },
    {
        'code': 'TEMPORAL-DRIFT',
        'weight': 0.75,
        'text': 'Adaptive behavior needs drift monitoring across time.',
    },
]


def _bounded(value):
    return max(0, min(100, int(value or 0)))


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
    return {
        **state,
        'risk_score': score,
        'risk_tier': tier,
        'shap_explanation': sorted(contributions, key=lambda item: item['impact'], reverse=True),
    }


def _rule_active(rule_code, payload):
    autonomy = _bounded(payload.get('autonomy_level'))
    oversight = _bounded(payload.get('human_oversight'))
    data = _bounded(payload.get('data_sensitivity'))
    transparency = _bounded(payload.get('transparency_level'))
    bias = _bounded(payload.get('bias_exposure'))
    safety = _bounded(payload.get('safety_impact'))
    temporal = _bounded(payload.get('temporal_adaptivity'))

    checks = {
        'EU-AI-HIGH-AUTONOMY': autonomy >= 70 and oversight < 50,
        'TRANSPARENCY-LOW': transparency < 45,
        'SENSITIVE-DATA': data >= 70,
        'BIAS-EXPOSURE': bias >= 60,
        'SAFETY-CRITICAL': safety >= 70,
        'TEMPORAL-DRIFT': temporal >= 65,
    }
    return checks.get(rule_code, False)


def _compliance_node(state: GovernanceState) -> GovernanceState:
    payload = state['payload']
    triggered = []
    weighted_sum = -2.0
    for rule in RULES:
        active = _rule_active(rule['code'], payload)
        if active:
            triggered.append(rule)
            weighted_sum += rule['weight']
    probability = 1 / (1 + math.exp(-weighted_sum))
    probability = round(probability * 100, 2)
    if probability >= 75 or state['risk_tier'] == 'unacceptable':
        status = 'Critical violation risk'
    elif probability >= 45 or state['risk_tier'] == 'high':
        status = 'Enhanced review required'
    else:
        status = 'Policy aligned with monitoring'
    logger.info(
        'Compliance check completed system=%s tier=%s violation_probability=%s triggered_rules=%s status=%s',
        payload.get('system_name'),
        state.get('risk_tier'),
        probability,
        [rule['code'] for rule in triggered],
        status,
    )
    return {
        **state,
        'triggered_rules': triggered,
        'violation_probability': probability,
        'compliance_status': status,
    }


def _local_summary(state: GovernanceState) -> str:
    rules = state.get('triggered_rules') or []
    rule_text = ', '.join([rule['code'] for rule in rules]) if rules else 'no major rule breach'
    top_features = ', '.join([item['feature'] for item in state.get('shap_explanation', [])[:3]])
    return (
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


def _agent_node(state: GovernanceState) -> GovernanceState:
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
        return {**state, 'agent_summary': _local_summary(state)}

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
    try:
        logger.info('Calling Groq governance explainer system=%s model=%s', state['payload'].get('system_name'), model)
        llm = ChatGroq(api_key=api_key, model=model, temperature=0.2)
        response = llm.invoke([
            SystemMessage(content='You are an Agentic AI risk governance analyst. Produce concise browser-ready DSS output aligned with EU AI Act style risk tiers and ISO/IEC 23894 risk management.'),
            HumanMessage(content='Create a clear governance assessment from this JSON:\n%s' % json.dumps(prompt)),
        ])
        logger.info('Groq governance explainer completed system=%s', state['payload'].get('system_name'))
        return {**state, 'agent_summary': response.content}
    except Exception as exc:
        logger.exception('Groq governance explainer failed system=%s', state['payload'].get('system_name'))
        return {**state, 'agent_summary': _local_summary(state) + ' Groq call failed: %s' % exc}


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


def run_governance_assessment(payload):
    logger.info('LangGraph assessment started system=%s domain=%s', payload.get('system_name'), payload.get('domain'))
    graph = _build_graph()
    initial_state = {'payload': payload}
    if graph is None:
        logger.warning('LangGraph unavailable; running direct assessment pipeline system=%s', payload.get('system_name'))
        state = _risk_node(initial_state)
        state = _compliance_node(state)
        return _agent_node(state)
    result = graph.invoke(initial_state)
    logger.info('LangGraph assessment completed system=%s tier=%s', payload.get('system_name'), result.get('risk_tier'))
    return result
