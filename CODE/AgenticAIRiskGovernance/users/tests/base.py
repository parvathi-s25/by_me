"""Shared test helpers. Every test runs offline: no Groq key is ever visible to it."""
from pathlib import Path

from django.test import TestCase, override_settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASETS = PROJECT_ROOT / 'datasets' / 'EU_AI_Act_Governance_Datasets'

LEGACY_SLIDERS = [
    'autonomy_level', 'human_oversight', 'data_sensitivity', 'transparency_level',
    'temporal_adaptivity', 'bias_exposure', 'safety_impact',
]


@override_settings(GROQ_API_KEY='', GROG_API_KEY='')
class OfflineTestCase(TestCase):
    """TestCase with the optional LLM switched off."""


def legacy_payload(domain, *values, **extra):
    payload = {'system_name': 'Test system', 'domain': domain, 'use_case': 'test', 'policy_context': ''}
    payload.update(zip(LEGACY_SLIDERS, values))
    payload.update(extra)
    return payload
