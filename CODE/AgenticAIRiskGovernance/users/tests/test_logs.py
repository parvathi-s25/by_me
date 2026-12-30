from django.test import SimpleTestCase

from users.governance.logs import clean_events, parse_line, parse_lines, system_id_from_decision
from users.governance.register import build_register_row
from users.governance.sliders import build_sliders

LOG = '''
2026-07-01 08:00:00 INFO  loan-agent decision_id=BCU001-000001 action=APPROVE confidence=0.90 data=personal executed=auto human_review=no explanation=yes group=A
2026-07-01 09:00:00 INFO  LOAN-AGENT v2.1 decision_id=BCU001-000002 action=DECLINE confidence=0.80 data=sensitive executed=auto human_review=yes explanation=no group=B reviewer=off_a12
2026-07-01 09:10:00 INFO  loan-agent v2.1 decision_id=BCU001-000002 human_override=yes final_action=APPROVE reason="officer disagreed"
2026-07-02 00:00:01 INFO  loan-agent MODEL_UPDATE v2.1 -> v2.2 trigger=yearly_retrain
2026-07-02 10:00:00 INFO  loan-agent decision_id=BCU001-000003 action=APPROVE data=none executed=manual human_review=no explanation=no group=A
2026-07-03 10:00:00 WARN  loan-agent v2.2 decision_id=BCU001-000004 confidence=9.99 data=personal executed=auto human_review=no explanation=no group=B
2026-07-03 10:00:00 WARN  loan-agent v2.2 decision_id=BCU001-000004 confidence=9.99 data=personal executed=auto human_review=no explanation=no group=B
2026-07-10 23:00:00 ERROR loan-agent v2.2 decision_id=BCU001-000005 action=APPROVE confidence=0.60 data=personal executed=auto human_review=no explanation=no group=A incident="wrong limit applied" severity=2
this is not a log line
'''.strip().splitlines()


class LogTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        events, cls.file_report = parse_lines(LOG)
        cls.decisions, cls.updates, cls.window_days, reports = clean_events(events)
        cls.report = reports['BCU-AI-001']
        cls.rows = cls.decisions.set_index('decision_id')

    def test_parse_line(self):
        self.assertEqual(parse_line(LOG[2])['event_type'], 'OVERRIDE')
        self.assertEqual(parse_line(LOG[2])['reason'], 'officer disagreed')
        update = parse_line(LOG[3])
        self.assertEqual((update['event_type'], update['from_version'], update['to_version']),
                         ('MODEL_UPDATE', 'v2.1', 'v2.2'))
        self.assertIsNone(parse_line(LOG[-1]))
        self.assertEqual(system_id_from_decision('BCU001-000104'), 'BCU-AI-001')

    def test_cleaning(self):
        self.assertEqual(self.file_report, {'lines_read': 9, 'unparsed_lines': 1, 'duplicate_lines_dropped': 1})
        self.assertEqual(self.window_days, 10)
        self.assertEqual(list(self.rows.index), ['BCU001-00000%d' % i for i in range(1, 6)])
        # version: back fill at the start, forward fill later
        self.assertEqual(list(self.rows['model_version']), ['v2.1', 'v2.1', 'v2.1', 'v2.2', 'v2.2'])
        # median of the valid values 0.9, 0.8, 0.6
        self.assertEqual(list(self.rows['confidence']), [.9, .8, .8, .8, .6])
        self.assertEqual(self.rows.loc['BCU001-000004', 'action'], 'UNKNOWN')
        self.assertEqual(list(self.rows['log_complete']), [0, 1, 0, 0, 1])
        self.assertEqual(list(self.rows['human_override']), [0, 1, 0, 0, 0])
        self.assertEqual(self.rows.loc['BCU001-000002', 'final_action'], 'APPROVE')
        self.assertEqual(self.report, {
            'decisions': 5, 'confidence_missing': 1, 'confidence_out_of_range': 1, 'versions_filled': 2,
            'actions_set_unknown': 1, 'system_names_fixed': 1, 'overrides_merged': 1, 'repeated_decision_ids': 0,
            'invalid_timestamps': 0, 'incomplete_entries': 3})

    def test_register(self):
        row = build_register_row('BCU-AI-001', self.decisions, self.updates, self.window_days)
        self.assertEqual((row['auto_rate'], row['review_rate'], row['override_rate_of_reviewed']), (.8, .2, 1.0))
        self.assertEqual((row['model_updates'], row['updates_per_year'], row['incidents']), (1, 36.5, 1))
        self.assertAlmostEqual(row['mean_data_level'], 1.0)
        self.assertAlmostEqual(row['favourable_rate_gap'], 1.0)   # A: 3 of 3 approved, B: 0 of 2
        self.assertAlmostEqual(row['confidence_shift'], -0.3)

    def test_missing_checklist_uses_50_and_asks(self):
        row = build_register_row('BCU-AI-001', self.decisions, self.updates, self.window_days)
        sliders, basis, needs = build_sliders(row, {})
        for name in ('safety_impact', 'robustness_security', 'documentation_completeness',
                     'impact_assessment_coverage'):
            self.assertEqual((sliders[name], basis[name]), (50, 'estimated_checklist_missing'))
            self.assertIn(name, [item['field'] for item in needs])

    def test_unmeasurable_bias_uses_prior_or_estimate(self):
        row = dict(build_register_row('BCU-AI-001', self.decisions, self.updates, self.window_days),
                   group_data_logged=0, favourable_rate_gap=None)
        for estimate, expected in ((None, 40), (56.5, 56), (0, 0)):
            sliders, basis, needs = build_sliders(row, {}, estimate)
            self.assertEqual(sliders['bias_exposure'], expected)
            self.assertEqual(basis['bias_exposure'], 'estimated_group_data_missing')
            self.assertIn('bias_exposure', [item['field'] for item in needs])
