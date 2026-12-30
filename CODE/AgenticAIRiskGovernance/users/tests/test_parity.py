"""Our port must reproduce the reference files of the dataset scripts for all 15 systems."""
import csv
import unittest

from users.agentic_governance import run_governance_assessment
from users.governance.agents import load_profiles, measured_bias_median
from users.governance.logs import clean_events, parse_log
from users.governance.register import build_register_row
from users.governance.rules import ALL_SLIDERS, LEGACY_SLIDERS, evaluate_rules
from users.governance.sliders import build_sliders
from users.governance.eu_class import classify_eu_ai_act

from .base import DATASETS, OfflineTestCase

DOMAINS = ('healthcare', 'finance', 'autonomous')
REGISTER_COLUMNS = [
    'decisions', 'auto_rate', 'review_rate', 'override_rate_of_reviewed', 'explanation_rate', 'mean_data_level',
    'model_updates', 'updates_per_year', 'confidence_shift', 'group_data_logged', 'favourable_rate_gap', 'incidents',
    'incident_severity_sum', 'incident_rate', 'log_complete_rate',
]


def reference(domain, stage):
    name = domain.title()
    with (DATASETS / name / ('%s_%s.csv' % (name, stage))).open(encoding='utf-8', newline='') as handle:
        return {row['system_id']: row for row in csv.DictReader(handle)}


@unittest.skipUnless(DATASETS.is_dir(), 'datasets/ is absent: parity with the reference files not checked')
class ParityTests(OfflineTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.systems = []
        for domain in DOMAINS:
            folder = DATASETS / domain.title()
            log = folder / ('%s_01_Raw_Logs.log' % domain.title())
            profile_path = folder / ('%s_04b_System_Profile.csv' % domain.title())
            decisions, updates, window, _ = clean_events(parse_log(log)[0])
            # The reference script uses the median of the measured systems, and 10 when a domain has none.
            estimate = measured_bias_median(log, profile_path)
            estimate = 10 if estimate is None else estimate
            for system_id, profile in load_profiles(profile_path).items():
                register = build_register_row(system_id, decisions, updates, window, profile)
                sliders, basis, _ = build_sliders(register, profile, estimate)
                cls.systems.append((domain, system_id, profile, register, sliders, basis))

    def test_all_systems_present(self):
        self.assertEqual(len(self.systems), 15)

    def test_register(self):
        files = {domain: reference(domain, '04_Register') for domain in DOMAINS}
        for domain, system_id, _, register, _, _ in self.systems:
            for column in REGISTER_COLUMNS:
                with self.subTest(system=system_id, column=column):
                    expected = files[domain][system_id][column]
                    if expected == '':
                        self.assertIsNone(register[column])
                    else:
                        self.assertAlmostEqual(register[column], float(expected), delta=1e-3)

    def test_sliders(self):
        files = {domain: reference(domain, '05_Sliders') for domain in DOMAINS}
        for domain, system_id, _, _, sliders, basis in self.systems:
            row = files[domain][system_id]
            with self.subTest(system=system_id):
                self.assertEqual(sliders, {name: int(row[name]) for name in ALL_SLIDERS})
                self.assertEqual(basis['bias_exposure'], row['bias_basis'])
                self.assertEqual(basis['impact_assessment_coverage'], row['impact_basis'])

    def test_results(self):
        files = {domain: reference(domain, '06_Results') for domain in DOMAINS}
        for domain, system_id, profile, _, sliders, _ in self.systems:
            row = files[domain][system_id]
            with self.subTest(system=system_id):
                eu = classify_eu_ai_act(profile)
                self.assertEqual((eu['eu_class'], eu['legal_basis'], eu['applies_from']),
                                 (row['eu_ai_act_class'], row['class_basis'], row['obligations_apply']))
                fired, gap = evaluate_rules(sliders)
                self.assertEqual('; '.join('%s (%s)' % (r['code'], r['article']) for r in fired) or 'NONE',
                                 row['rules_fired'])
                self.assertAlmostEqual(gap, float(row['conformity_gap_pct']), delta=0.01)
                baseline = run_governance_assessment(
                    {'domain': domain, **{name: sliders[name] for name in LEGACY_SLIDERS}}, {'use_llm': False})
                self.assertAlmostEqual(baseline['risk_score'], float(row['baseline_risk_score_existing_formula']),
                                       delta=0.01)
                self.assertEqual(baseline['risk_tier'].title(), row['baseline_tier_existing_formula'])
