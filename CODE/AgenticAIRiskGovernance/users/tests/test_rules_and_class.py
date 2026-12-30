from django.test import SimpleTestCase

from users.agentic_governance import run_governance_assessment
from users.governance import rules
from users.governance.eu_class import classify_eu_ai_act, missing_class_fields

from .base import OfflineTestCase, legacy_payload

# Slider values at which no rule fires.
SAFE = {
    'autonomy_level': 69, 'human_oversight': 50, 'data_sensitivity': 69, 'transparency_level': 45,
    'temporal_adaptivity': 64, 'bias_exposure': 59, 'safety_impact': 69, 'logging_traceability': 41,
    'robustness_security': 41, 'documentation_completeness': 41, 'impact_assessment_coverage': 41,
}
# rule -> the smallest change to SAFE that makes exactly this rule fire
BOUNDARY = {
    'EUAIA-ART9-RISK-MANAGEMENT': {'safety_impact': 70},
    'EUAIA-ART14-HUMAN-OVERSIGHT': {'autonomy_level': 70, 'human_oversight': 49},
    'EUAIA-ART10-BIAS': {'bias_exposure': 60},
    'EUAIA-ART13-TRANSPARENCY': {'transparency_level': 44},
    'EUAIA-ART10-DATA-GOVERNANCE': {'data_sensitivity': 70},
    'EUAIA-ART72-MONITORING': {'temporal_adaptivity': 65},
    'EUAIA-ART11-DOCUMENTATION': {'documentation_completeness': 40},
    'EUAIA-ART12-RECORD-KEEPING': {'logging_traceability': 40},
    'EUAIA-ART15-ROBUSTNESS': {'robustness_security': 40},
    'EUAIA-ART27-FRIA': {'impact_assessment_coverage': 40},
}
WEIGHTS = dict(zip(BOUNDARY, (1.30, 1.20, 1.05, .95, .90, .75, .80, .85, 1.00, .90)))


class RuleTests(SimpleTestCase):
    def codes(self, sliders):
        return [rule['code'] for rule in rules.evaluate_rules(sliders)[0]]

    def test_boundaries(self):
        self.assertEqual(self.codes(SAFE), [])
        self.assertEqual({r['code']: r['weight'] for r in rules.RULES}, WEIGHTS)
        for code, change in BOUNDARY.items():
            with self.subTest(rule=code):
                self.assertEqual(self.codes({**SAFE, **change}), [code])

    def test_oversight_rule_needs_both_conditions(self):
        self.assertEqual(self.codes({**SAFE, 'autonomy_level': 70}), [])
        self.assertEqual(self.codes({**SAFE, 'human_oversight': 49}), [])

    def test_gap_values(self):
        self.assertEqual(rules.evaluate_rules(SAFE)[1], 11.92)
        everything = {k: v for change in BOUNDARY.values() for k, v in change.items()}
        fired, gap = rules.evaluate_rules(everything)
        self.assertEqual((len(fired), gap), (10, 99.95))  # weights sum to 9.7 -> sigmoid(7.7)

    def test_new_rules_cannot_fire_when_not_provided(self):
        old_only = {name: SAFE[name] for name in rules.LEGACY_SLIDERS}
        self.assertEqual(self.codes(old_only), [])
        self.assertFalse(rules.has_all_sliders(old_only))
        self.assertEqual(self.codes({**old_only, 'logging_traceability': 0}), ['EUAIA-ART12-RECORD-KEEPING'])

    def test_aliases(self):
        self.assertEqual(len(rules.LEGACY_RULE_ALIASES), 6)
        self.assertEqual(rules.canonical_rule_code('SAFETY-CRITICAL'), 'EUAIA-ART9-RISK-MANAGEMENT')
        self.assertEqual(rules.canonical_rule_code('EUAIA-ART10-BIAS'), 'EUAIA-ART10-BIAS')
        self.assertLessEqual(set(rules.LEGACY_RULE_ALIASES.values()), set(BOUNDARY))
        self.assertTrue(rules.rule_active('SAFETY-CRITICAL', {'safety_impact': 70}))


class LegacyModeTests(OfflineTestCase):
    def test_legacy_payload_does_not_use_new_parts(self):
        result = run_governance_assessment(legacy_payload('finance', 80, 30, 75, 40, 50, 65, 55))
        self.assertNotIn('ml_risk_tier', result)
        self.assertEqual(result['conformity_gap'], result['violation_probability'])
        self.assertEqual(result['eu_ai_act']['eu_class'], 'Not assessed')
        self.assertEqual({i['method'] for i in result['shap_explanation']}, {'value_x_weight (legacy)'})


class EuClassTests(SimpleTestCase):
    base = {'prohibited_practice_art5': 'no', 'annex_iii_area': 'none', 'annex_i_route': 'none',
            'interacts_with_people_art50': 'no'}

    def check(self, expected, **changes):
        self.assertEqual(tuple(classify_eu_ai_act({**self.base, **changes}).values()), expected)

    def test_branches_and_order(self):
        everything = dict(annex_iii_area='point 5', annex_i_route='machinery', interacts_with_people_art50='yes')
        self.check(('Prohibited', 'Art. 5', 'in force since 2025-02-02'), prohibited_practice_art5='yes', **everything)
        self.check(('High-risk', 'Art. 6(2) + Annex III', 'applies from 2027-12-02'), **everything)
        everything['annex_iii_area'] = 'none'
        self.check(('High-risk', 'Art. 6(1) + Annex I', 'applies from 2028-08-02'), **everything)
        everything['annex_i_route'] = 'none'
        self.check(('Limited (transparency obligations)', 'Art. 50', 'applies since 2026-08-02'), **everything)
        self.check(('Minimal', 'no specific obligation', 'n/a'))

    def test_none_with_explanation_is_still_none(self):
        self.check(('Minimal', 'no specific obligation', 'n/a'),
                   annex_iii_area='none (fraud detection is excluded)', annex_i_route='None - not a product')

    def test_blank_answers_are_missing_not_yes(self):
        self.check(('Minimal', 'no specific obligation', 'n/a'), prohibited_practice_art5='', annex_iii_area='')
        self.assertEqual(missing_class_fields({**self.base, 'annex_iii_area': ''}), ['annex_iii_area'])
        self.assertEqual(classify_eu_ai_act({})['eu_class'], 'Not assessed')

    def test_prohibited_system_is_never_reported_as_aligned(self):
        payload = legacy_payload('finance', 10, 95, 20, 95, 10, 10, 10)
        result = run_governance_assessment(
            payload, {'eu_profile': {**self.base, 'prohibited_practice_art5': 'yes'}, 'use_llm': False})
        self.assertEqual((result['risk_tier'], result['compliance_status']),
                         ('unacceptable', 'Critical violation risk'))
        self.assertEqual((result['baseline_formula_tier'], result['conformity_gap']), ('minimal', 11.92))
