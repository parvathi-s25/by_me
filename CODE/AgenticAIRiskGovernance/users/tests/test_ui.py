"""Pages, log upload, PDF and the safety rules of the templates."""
import json
import random
import re
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse

from users.governance import uploads
from users.governance.presentation import home_context
from users.governance.rules import _CONDITIONS, ALL_SLIDERS, LEGACY_RULE_ALIASES, rule_catalogue
from users.models import AgenticRiskAssessment

from .base import PROJECT_ROOT, OfflineTestCase, legacy_payload

TEMPLATES = PROJECT_ROOT / 'assets' / 'templates'
NEW_TEMPLATES = ['base.html', 'index.html', 'users/userbase.html', 'users/UserHomePage.html',
                 'users/AgenticRiskAssessment.html', 'users/BatchSummary.html', 'users/GovernanceReportDetail.html',
                 'users/ComplianceRules.html', *('partials/' + p.name for p in (TEMPLATES / 'partials').glob('*.html'))]
CHECKLIST = {'details_mode': 'checklist', 'domain': 'finance', 'impact_area': 'Financial', 'annex_iii_area': '5',
             'annex_i_route': 'no', 'interacts_with_people_art50': 'no', 'prohibited_practice_art5': 'no',
             'fria_art27_status': 'not_done', 'doc_change_log': 'yes'}


def make_log(decisions=150, bad=0, name='demo-agent', prefix='XYZ001'):
    lines = []
    for i in range(decisions):
        confidence = '' if i < bad else 'confidence=0.9%d ' % (i % 10)
        lines.append('2026-07-%02d 10:%02d:00 INFO  %s v1.0 decision_id=%s-%06d action=APPROVE %sdata=personal '
                     'executed=auto human_review=no explanation=no' % (1 + i % 28, i % 60, name, prefix, i, confidence))
    return ('\n'.join(lines) + '\n').encode()


class UiTestCase(OfflineTestCase):
    url = '/AgenticRiskAssessment/'

    def setUp(self):
        self.url = reverse('AgenticRiskAssessment')
        self.login()

    def login(self, **extra):
        session = self.client.session
        session.update({'loginid': 'tester', 'loggeduser': 'Test User', **extra})
        session.save()

    def upload(self, content, name='demo.log', **extra):
        """Upload with the old checklist, which the backend still accepts."""
        return self.client.post(self.url, {**CHECKLIST, 'log_file': SimpleUploadedFile(name, content), **extra})

    def legacy_record(self, **extra):
        rules = [{'code': code, 'weight': 1.0, 'text': 'Old text'} for code in LEGACY_RULE_ALIASES]
        shap = [{'feature': 'Autonomy level', 'value': 80, 'impact': 0.2}]
        return AgenticRiskAssessment.objects.create(
            **legacy_payload('finance', 80, 20, 80, 20, 70, 70, 80), loginid='tester', user_name='Test User',
            risk_tier='unacceptable', risk_score=80, violation_probability=89.1, triggered_rules=json.dumps(rules),
            compliance_status='Critical violation risk', shap_explanation=json.dumps(shap),
            agent_summary='The model estimates 89.1% violation probability.', **extra)


class PageTests(UiTestCase):
    def test_pages_load(self):
        for name in ('index', 'UserHome', 'AgenticRiskAssessment', 'ComplianceRules', 'GovernanceReports',
                     'UserLogin', 'AdminLogin', 'UserRegister'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_home_shows_live_metrics_or_a_dash(self):
        metrics = json.loads((PROJECT_ROOT / 'ml/artifacts/metrics.json').read_text(encoding='utf-8'))
        page = self.client.get(reverse('index')).content.decode()
        self.assertIn('%.1f%%' % (100 * metrics['ensemble']['accuracy']), page)
        self.assertIn('id="abstract"', page)
        for old in ('LSTM', '59.7', '43.5', '37.1'):
            self.assertNotIn(old, page)
        with mock.patch('users.governance.presentation.METRICS_FILE', Path('missing.json')):
            self.assertEqual({m['value'] for m in home_context()['metrics']}, {'\N{EM DASH}'})

    def test_rules_page_uses_new_codes_for_old_records(self):
        self.legacy_record()
        page = self.client.get(reverse('ComplianceRules')).content.decode()
        for rule in rule_catalogue():
            self.assertIn(rule['code'], page)
        for old in LEGACY_RULE_ALIASES:
            self.assertNotIn('>%s<' % old, page)

    def test_condition_text_agrees_with_the_engine(self):
        rng = random.Random(1)
        edges = [0, 39, 40, 41, 44, 45, 49, 50, 59, 60, 64, 65, 69, 70, 71, 100]
        for rule in rule_catalogue():
            outcomes = set()
            for _ in range(400):
                sliders = {name: rng.choice(edges) for name in ALL_SLIDERS}
                expected = bool(_CONDITIONS[rule['code']](sliders))
                self.assertEqual(eval(rule['condition_text'], {}, sliders), expected, (rule['code'], sliders))
                outcomes.add(expected)
            self.assertEqual(outcomes, {True, False})


class UploadTests(UiTestCase):
    def test_sample_single_system_goes_to_its_report(self):
        response = self.client.post(self.url, {'sample': 'finance', 'systems': ['BCU-AI-001']}, follow=True)
        saved = AgenticRiskAssessment.objects.get()
        self.assertRedirects(response, reverse('GovernanceReportDetail', args=[saved.pk]))
        self.assertEqual((saved.source_line_count, len(saved.source_sha256)), (5000, 64))
        self.assertTrue(all(r['code'].startswith('EUAIA-') for r in json.loads(saved.triggered_rules)))
        for text in ('Conformity gap', 'Why this result (SHAP)', 'Agent activity', 'Data quality', 'High-risk'):
            self.assertContains(response, text)
        self.assertNotContains(response, 'iolation probability')
        self.assertNotContains(response, 'raw trace')
        self.assertContains(self.client.get(reverse('GovernanceReports')), saved.eu_ai_act_class)

        pdf = self.client.get(reverse('GovernanceReportPdf', args=[saved.pk]))
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        self.assertTrue(pdf.content.startswith(b'%PDF') and len(pdf.content) > 3000)

        trace = reverse('GovernanceReportTrace', args=[saved.pk])
        self.assertEqual(self.client.get(trace).status_code, 404)
        self.login(is_admin=True)
        self.assertEqual(self.client.get(trace).json()['agent_trace'], saved.agent_trace)

    def test_sample_all_systems_gives_a_batch_page(self):
        response = self.client.post(self.url, {'sample': 'finance'}, follow=True)
        self.assertEqual(AgenticRiskAssessment.objects.count(), 5)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Open report', count=5)
        batch = response.request['PATH_INFO']
        self.login(loginid='someone-else')
        self.assertEqual(self.client.get(batch).status_code, 404)

    def test_checklist_upload_and_not_sure_is_never_prohibited(self):
        self.upload(make_log(), prohibited_practice_art5='not_sure')
        saved = AgenticRiskAssessment.objects.get()
        self.assertNotIn('Prohibited', saved.eu_ai_act_class)
        self.assertIn('prohibited_practice_art5', [item['field'] for item in saved.needs_input])

    def test_bad_files_are_rejected(self):
        with mock.patch.object(uploads, 'MAX_LOG_BYTES', 1000):
            self.assertContains(self.upload(make_log()), 'larger than 25 MB')
        for name, content, message in (('demo.exe', make_log(), '.log or .txt'), ('demo.log', b'', 'empty'),
                                       ('demo.log', b'a\0b', 'plain text'), ('demo.log', b'hello\n', 'No decision lines')):
            with self.subTest(message=message):
                self.assertContains(self.upload(content, name), message)
        self.assertEqual(AgenticRiskAssessment.objects.count(), 0)

    def test_bad_confidence_shows_the_stopped_card_and_saves_nothing(self):
        response = self.upload(make_log(200, bad=40))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'assessment stopped')
        self.assertContains(response, 'What you can do')
        self.assertEqual(AgenticRiskAssessment.objects.count(), 0)

    def test_partly_stopped_batch_shows_both(self):
        response = self.client.post(self.url, {**CHECKLIST, 'log_file': SimpleUploadedFile(
            'two.log', make_log() + make_log(20, name='small-agent', prefix='XYZ002'))}, follow=True)
        self.assertEqual(AgenticRiskAssessment.objects.count(), 1)
        self.assertContains(response, 'XYZ-AI-002: assessment stopped')
        self.assertContains(response, 'Open report', count=1)

    def test_text_from_a_log_is_escaped(self):
        response = self.client.post(self.url, {**CHECKLIST, 'log_file': SimpleUploadedFile(
            '<b>x.log', make_log(name='<script>alert(1)</script>'))}, follow=True)
        self.assertEqual(AgenticRiskAssessment.objects.count(), 1)
        self.assertNotContains(response, '<script>alert')
        self.assertNotContains(response, '<b>x.log')
        self.assertContains(response, '&lt;script&gt;alert')
        saved = AgenticRiskAssessment.objects.get()
        self.assertEqual(self.client.get(reverse('GovernanceReportPdf', args=[saved.pk])).status_code, 200)

    def test_csrf_protection_is_on(self):
        from django.test import Client
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.url, {'sample': 'finance'}).status_code, 403)


class LegacyTests(UiTestCase):
    def test_old_record_renders_without_new_sections(self):
        saved = self.legacy_record()
        page = self.client.get(reverse('GovernanceReportDetail', args=[saved.pk]))
        for text in ('Legacy assessment', 'value x weight (legacy)', 'EUAIA-ART14-HUMAN-OVERSIGHT', 'Conformity gap'):
            self.assertContains(page, text)
        for text in ('Agent activity', 'EU AI Act class', 'iolation probability', '>EU-AI-HIGH-AUTONOMY<'):
            self.assertNotContains(page, text)
        self.assertEqual(self.client.get(reverse('GovernanceReportPdf', args=[saved.pk]))['Content-Type'],
                         'application/pdf')

    def test_manual_endpoint_still_works(self):
        response = self.client.post(self.url, legacy_payload('finance', 88, 32, 82, 38, 66, 58, 76))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AgenticRiskAssessment.objects.count(), 1)

    def test_reports_of_other_users_are_hidden(self):
        saved = self.legacy_record()
        self.login(loginid='someone-else')
        for name in ('GovernanceReportDetail', 'GovernanceReportPdf'):
            self.assertEqual(self.client.get(reverse(name, args=[saved.pk])).status_code, 404)


class TemplateSafetyTests(SimpleTestCase):
    def test_no_external_urls_and_no_unescaped_output(self):
        for name in NEW_TEMPLATES + ['admins/adminbase.html']:
            text = (TEMPLATES / name).read_text(encoding='utf-8')
            with self.subTest(template=name):
                self.assertIsNone(re.search(r'https?://|src="//|href="//', text))
                self.assertIsNone(re.search(r'\|\s*safe|autoescape|safeseq', text))
        for path in (PROJECT_ROOT / 'assets/static/css/governance.css', PROJECT_ROOT / 'assets/static/js/assessment.js',
                     PROJECT_ROOT / 'assets/static/js/rules.js'):
            self.assertIsNone(re.search(r'https?://|innerHTML|insertAdjacentHTML', path.read_text(encoding='utf-8')))

    def test_profile_template_has_the_expected_columns(self):
        header = (PROJECT_ROOT / 'assets/static/files/system_profile_template.csv').read_text().splitlines()[0]
        self.assertEqual(set(header.split(',')), set(uploads.PROFILE_COLUMNS))
