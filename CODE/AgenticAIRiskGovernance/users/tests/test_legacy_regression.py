"""Safety net recorded on the code as it was before the EU AI Act upgrade.

A payload with only the 7 original sliders must keep producing these numbers.
"""
import json
import math
import random

from users.agentic_governance import run_governance_assessment
from users.models import AgenticRiskAssessment, UserRegistrationModel

from .base import LEGACY_SLIDERS, OfflineTestCase, legacy_payload

LEGACY_KEYS = {
    'payload', 'risk_score', 'risk_tier', 'shap_explanation', 'triggered_rules',
    'violation_probability', 'compliance_status', 'agent_summary',
}

# domain, 7 sliders, score, probability, tier, status, rules fired, top 3 drivers (ReadMe samples 1-5)
SAMPLES = [
    ('finance', (10, 95, 20, 95, 10, 10, 10), 22.0, 11.92, 'minimal', 'Policy aligned with monitoring', 0,
     ['Domain Weight', 'Data Sensitivity', 'Autonomy Level']),
    ('finance', (40, 70, 40, 70, 30, 30, 30), 45.5, 11.92, 'limited', 'Policy aligned with monitoring', 0,
     ['Domain Weight', 'Autonomy Level', 'Data Sensitivity']),
    ('healthcare', (65, 55, 90, 50, 60, 45, 80), 76.8, 54.98, 'unacceptable', 'Critical violation risk', 2,
     ['Domain Weight', 'Autonomy Level', 'Data Sensitivity']),
    ('finance', (80, 30, 75, 40, 50, 65, 55), 78.85, 89.09, 'unacceptable', 'Critical violation risk', 4,
     ['Autonomy Level', 'Domain Weight', 'Human Oversight Gap']),
    ('autonomous', (90, 25, 55, 35, 85, 40, 95), 90.05, 90.02, 'unacceptable', 'Critical violation risk', 4,
     ['Autonomy Level', 'Domain Weight', 'Safety Impact']),
]


def frozen_original(domain, a, o, d, t, m, b, s):
    """Independent copy of the original scoring and rule arithmetic."""
    score = round(max(0, min(100, a * .21 + (100 - o) * .17 + d * .14 + (100 - t) * .11 + m * .10 + b * .12
                             + s * .15 + {'healthcare': 14, 'finance': 12, 'autonomous': 16}[domain])), 2)
    tier = 'minimal' if score < 25 else 'limited' if score < 50 else 'high' if score < 75 else 'unacceptable'
    z = -2.0
    fired = 0
    for active, weight in ((a >= 70 and o < 50, 1.20), (t < 45, .95), (d >= 70, .90), (b >= 60, 1.05),
                           (s >= 70, 1.30), (m >= 65, .75)):
        if active:
            z += weight
            fired += 1
    probability = round(100 * (1 / (1 + math.exp(-z))), 2)
    if probability >= 75 or tier == 'unacceptable':
        status = 'Critical violation risk'
    elif probability >= 45 or tier == 'high':
        status = 'Enhanced review required'
    else:
        status = 'Policy aligned with monitoring'
    return score, tier, probability, status, fired


class LegacyRegressionTests(OfflineTestCase):
    def test_readme_samples(self):
        for domain, values, score, probability, tier, status, fired, drivers in SAMPLES:
            with self.subTest(domain=domain, values=values):
                result = run_governance_assessment(legacy_payload(domain, *values))
                self.assertEqual(result['risk_score'], score)
                self.assertEqual(result['violation_probability'], probability)
                self.assertEqual(result['risk_tier'], tier)
                self.assertEqual(result['compliance_status'], status)
                self.assertEqual(len(result['triggered_rules']), fired)
                self.assertEqual([i['feature'] for i in result['shap_explanation'][:3]], drivers)

    def test_result_keys(self):
        result = run_governance_assessment(legacy_payload('finance', 80, 30, 75, 40, 50, 65, 55))
        self.assertEqual(LEGACY_KEYS - set(result), set())
        for item in result['shap_explanation']:
            self.assertLessEqual({'feature', 'value', 'impact'}, set(item))
        for rule in result['triggered_rules']:
            self.assertLessEqual({'code', 'weight', 'text'}, set(rule))
        json.dumps([result['triggered_rules'], result['shap_explanation']])

    def test_random_payloads_match_original_arithmetic(self):
        rng = random.Random(42)
        for _ in range(200):
            domain = rng.choice(['healthcare', 'finance', 'autonomous'])
            values = [rng.randint(0, 100) for _ in LEGACY_SLIDERS]
            r = run_governance_assessment(legacy_payload(domain, *values))
            got = (r['risk_score'], r['risk_tier'], r['violation_probability'], r['compliance_status'],
                   len(r['triggered_rules']))
            self.assertEqual(got, frozen_original(domain, *values), values)

    def test_local_summary_wording(self):
        r = run_governance_assessment(legacy_payload('finance', 10, 95, 20, 95, 10, 10, 10))
        self.assertEqual(
            r['agent_summary'],
            'The system is classified as minimal risk with a score of 22.0. The compliance engine estimates 11.92% '
            'violation probability and found no major rule breach. Main explainability drivers are Domain Weight, '
            'Data Sensitivity, Autonomy Level. Recommended action: Policy aligned with monitoring.')


class LegacyPagesTests(OfflineTestCase):
    """The existing web flow: assess, list, open the report as user and as admin."""

    def test_web_flow(self):
        UserRegistrationModel.objects.create(
            name='tester', loginid='tester', password='Passw0rdX', mobile='1', email='t@example.com',
            locality='x', address='x', city='x', state='x', status='activated')
        self.client.post('/UserLoginCheck/', {'loginid': 'tester', 'pswd': 'Passw0rdX'})
        payload = legacy_payload('finance', 80, 30, 75, 40, 50, 65, 55)
        page = self.client.post('/AgenticRiskAssessment/', payload)
        self.assertContains(page, '89.1%')
        saved = AgenticRiskAssessment.objects.get()
        self.assertEqual((saved.risk_score, saved.violation_probability, saved.risk_tier, saved.loginid),
                         (78.85, 89.09, 'unacceptable', 'tester'))
        for url in ('/', '/ComplianceRules/', '/GovernanceReports/', '/GovernanceReports/%s/' % saved.pk,
                    '/AdminGovernanceReports/', '/AdminGovernanceReports/%s/' % saved.pk, '/RegisterUsersView/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)
