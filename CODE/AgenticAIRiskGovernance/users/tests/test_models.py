import importlib.util
import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command

from ml import data, explain, predict
from users.agentic_governance import run_governance_assessment
from users.governance.rules import ALL_SLIDERS

from .base import DATASETS, OfflineTestCase, legacy_payload

ML_INSTALLED = all(importlib.util.find_spec(name) for name in ('torch', 'sklearn', 'shap', 'joblib'))
SLIDERS = dict(zip(ALL_SLIDERS, (72, 44, 73, 10, 20, 90, 50, 97, 85, 83, 50)))
LEAKAGE = ('risk_score', 'conformity', 'rules_fired', 'violation', 'prohibited', 'risk_tier', 'euaia')


@unittest.skipUnless(ML_INSTALLED, 'torch, scikit-learn, shap or joblib is not installed')
@unittest.skipUnless(DATASETS.is_dir(), 'datasets/ is absent: training not tested')
class ModelTests(OfflineTestCase):
    """Trains small models into a temporary folder; the real artifacts are not touched."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.artifacts = Path(folder.name)
        call_command('train_models', output_dir=folder.name, quick=True, stdout=StringIO())
        patcher = mock.patch.object(predict, 'ARTIFACTS', cls.artifacts)
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    def test_artifacts_and_metrics(self):
        self.assertEqual({p.name for p in self.artifacts.iterdir()}, {
            'rf.joblib', 'resnet.pt', 'scaler.json', 'feature_order.json', 'metrics.json', 'shap_background.npy'})
        metrics = json.loads((self.artifacts / 'metrics.json').read_text(encoding='utf-8'))
        self.assertEqual(metrics['rows'], {'train': 10500, 'validation': 2250, 'test': 2250})
        for name in ('random_forest', 'resnet', 'ensemble'):
            self.assertGreater(metrics[name]['macro_f1'], metrics['majority_baseline']['macro_f1'])
            self.assertEqual(sum(map(sum, metrics[name]['confusion_matrix'])), 2250)
        self.assertIn('synthetic', metrics['note'])

    def test_no_leakage_columns(self):
        order = json.loads((self.artifacts / 'feature_order.json').read_text(encoding='utf-8'))
        self.assertEqual(order, list(ALL_SLIDERS) + ['domain_healthcare', 'domain_finance', 'domain_autonomous'])
        self.assertFalse([f for f in order for word in LEAKAGE if word in f.lower()])

    def test_prediction(self):
        result = predict.predict_tier(SLIDERS, 'finance')
        self.assertEqual(len(result['probabilities']), 4)
        self.assertAlmostEqual(sum(result['probabilities'].values()), 1, places=4)
        self.assertEqual(result['tier_name'], max(result['probabilities'], key=result['probabilities'].get))
        self.assertEqual((data.TIERS[result['tier']], result['model']), (result['tier_name'], 'ensemble'))

    def test_shap(self):
        items = explain.explain(SLIDERS, 'finance')
        self.assertEqual(len(items), 14)
        self.assertLessEqual({'feature', 'value', 'contribution', 'direction', 'method', 'impact'}, set(items[0]))
        self.assertIn('TreeExplainer', items[0]['method'])
        self.assertIn('ResNet', items[0]['method'])
        sizes = [abs(item['contribution']) for item in items]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertGreater(sizes[0], 0)
        self.assertEqual(items, explain.explain(SLIDERS, 'finance'))

    def test_shap_fallbacks(self):
        with self.assertLogs('ml.explain', 'WARNING'), \
                mock.patch.object(explain, '_gradient_values', side_effect=RuntimeError):
            self.assertIn('KernelExplainer', explain.explain(SLIDERS, 'finance')[0]['method'])
            with mock.patch.object(explain, '_kernel_values', side_effect=RuntimeError):
                self.assertEqual(explain.explain(SLIDERS, 'finance')[0]['method'], 'shap: TreeExplainer(RandomForest)')

    def test_pipeline_uses_ensemble_and_keeps_baseline(self):
        payload = legacy_payload('finance', **SLIDERS)
        result = run_governance_assessment(payload)
        self.assertEqual(result['risk_tier'], predict.predict_tier(SLIDERS, 'finance')['tier_name'])
        self.assertEqual((result['baseline_formula_tier'], result['baseline_risk_score']), ('unacceptable', 77.06))
        self.assertIn('Top SHAP factors', result['agent_summary'])

    def test_missing_artifacts_fall_back_to_formula(self):
        with mock.patch.object(predict, 'ARTIFACTS', self.artifacts / 'absent'):
            self.assertIsNone(predict.predict_tier(SLIDERS, 'finance'))
            result = run_governance_assessment(legacy_payload('finance', **SLIDERS))
        self.assertEqual((result['risk_tier'], result['risk_score']), ('unacceptable', 77.06))
        self.assertNotIn('ml_risk_tier', result)
        self.assertIn('no usable model artifacts', result['agent_trace'][1]['reason'])
