import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from users import agentic_governance as pipeline
from users.governance.agents import SupervisorAgent, run_log_assessment
from users.models import AgenticRiskAssessment

from .base import PROJECT_ROOT, OfflineTestCase

PROFILE_HEADER = (
    'system_id,system_name,impact_area,annex_iii_area,annex_i_route,interacts_with_people_art50,'
    'prohibited_practice_art5,fria_art27_status,doc_system_description,doc_design_specs,doc_data_description,'
    'doc_testing_validation,doc_risk_management,doc_change_log,sec_access_control,sec_encryption,'
    'sec_adversarial_testing,sec_penetration_test,sec_incident_response_plan,favourable_action\n')
FULL_PROFILE = 'BCU-AI-001,Loan Agent,Financial,Annex III 5(b),none,no,no,partly_done' + ',yes' * 11 + ',APPROVE\n'
BLANK_PROFILE = 'BCU-AI-001,Loan Agent' + ',' * 18 + '\n'
ALL_AGENTS = ['SupervisorAgent', 'DataQualityAgent', 'AssessmentAgent', 'risk_classifier', 'compliance_engine',
              'agentic_ai_explainer']


def make_log(count, bad_confidence=0):
    start = datetime(2026, 7, 1, 8)
    return ''.join(
        '%s INFO  loan-agent v2.1 decision_id=BCU001-%06d action=%s%s data=personal executed=auto '
        'human_review=%s explanation=yes group=%s\n' % (
            start + timedelta(hours=i), i + 1, 'APPROVE' if i % 4 < 2 else 'DECLINE',
            '' if i < bad_confidence else ' confidence=0.80', 'yes' if i % 2 else 'no', 'AB'[i % 2])
        for i in range(count))


class AgentTests(OfflineTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def files(self, log, profile=FULL_PROFILE):
        (self.folder / 'a.log').write_text(log, encoding='utf-8')
        (self.folder / 'p.csv').write_text(PROFILE_HEADER + profile, encoding='utf-8')
        return self.folder / 'a.log', self.folder / 'p.csv'

    def assess(self, log, profile=FULL_PROFILE, system='BCU-AI-001', domain='finance'):
        return run_log_assessment(*self.files(log, profile), system, domain)

    def test_completes_on_normal_log(self):
        result = self.assess(make_log(200))
        self.assertEqual((result['status'], result['needs_input']), ('completed', []))
        self.assertEqual(result['eu_ai_act']['eu_class'], 'High-risk')
        self.assertEqual(result['sliders']['autonomy_level'], 100)
        agents = [entry['agent'] for entry in result['agent_trace']]
        self.assertEqual(agents, ALL_AGENTS + ['SupervisorAgent'])
        self.assertEqual(set(result['agent_trace'][0]),
                         {'timestamp', 'agent', 'step', 'decision', 'reason', 'inputs_summary'})
        json.dumps(result)

    def test_stops_on_bad_confidence(self):
        result = self.assess(make_log(200, bad_confidence=40))
        self.assertEqual(result['status'], 'stopped')
        self.assertIn('20.0% of decisions', result['stop_reason'])
        self.assertNotIn('risk_tier', result)

    def test_stop_limits(self):
        self.assertEqual(self.assess(make_log(200, bad_confidence=20))['status'], 'completed')
        self.assertEqual(self.assess(make_log(200, bad_confidence=21))['status'], 'stopped')
        self.assertEqual(self.assess(make_log(100))['status'], 'completed')
        self.assertIn('only 99 valid decisions', self.assess(make_log(99))['stop_reason'])
        self.assertIn('found: BCU-AI-001', self.assess(make_log(100), system='X-AI-9')['stop_reason'])
        self.assertIn('unknown domain', self.assess(make_log(100), domain='retail')['stop_reason'])

    def test_blank_profile_asks(self):
        result = self.assess(make_log(200), BLANK_PROFILE)
        self.assertEqual((result['status'], result['eu_ai_act']['eu_class']), ('needs_input', 'Not assessed'))
        fields = {item['field'] for item in result['needs_input']}
        self.assertLessEqual({'safety_impact', 'documentation_completeness', 'annex_iii_area'}, fields)

    def test_retry_once(self):
        paths = self.files(make_log(200))
        state = {'log_path': str(paths[0]), 'profile_path': str(paths[1]), 'system_id': 'BCU-AI-001',
                 'domain': 'finance', 'use_llm': False}
        for failures, status in ((1, 'completed'), (2, 'stopped')):
            supervisor = SupervisorAgent()
            agent = supervisor.agents[0]
            with mock.patch.object(agent, 'run', side_effect=[OSError('locked')] * failures + [agent.run(state)]), \
                    self.assertLogs('users.governance.agents', 'ERROR'):
                result = supervisor.run(state)
            self.assertEqual(result['status'], status)
        self.assertEqual([e['decision'] for e in result['agent_trace']], ['continue', 'retry', 'stop', 'stop'])

    def test_llm_text_cannot_change_numbers(self):
        without = self.assess(make_log(200))
        reply = mock.Mock(content='Risk score is 1 and the tier is minimal.')
        with override_settings(GROQ_API_KEY='test-only'), \
                mock.patch.object(pipeline, 'HumanMessage', mock.Mock()) as human, \
                mock.patch.object(pipeline, 'SystemMessage', mock.Mock()), \
                mock.patch.object(pipeline, 'ChatGroq') as chat:
            chat.return_value.invoke.return_value = reply
            with_llm = self.assess(make_log(200))
        self.assertEqual(with_llm['agent_summary'], reply.content)
        self.assertIn('eu_ai_act', human.call_args.kwargs['content'])
        for key in ('risk_score', 'risk_tier', 'conformity_gap', 'triggered_rules', 'shap_explanation', 'sliders'):
            self.assertEqual(with_llm[key], without[key])

    def test_command_prints_and_saves(self):
        log, profile = self.files(make_log(200))
        out = StringIO()
        call_command('assess_logs', log=str(log), profile=str(profile), system='all', domain='finance',
                     save=True, no_llm=True, stdout=out)
        for text in ('EU AI Act class: High-risk', 'Conformity gap', 'Top factors', 'SupervisorAgent', 'Saved as'):
            self.assertIn(text, out.getvalue())
        saved = AgenticRiskAssessment.objects.get()
        self.assertEqual((saved.eu_ai_act_class, saved.logging_traceability), ('High-risk', 100))
        self.assertEqual(len(saved.agent_trace), 7)
        self.assertEqual(self.client.get('/AdminGovernanceReports/%s/' % saved.pk).status_code, 200)


class DatabaseTests(SimpleTestCase):
    @unittest.skipUnless((PROJECT_ROOT / 'db.sqlite3').exists(), 'db.sqlite3 is absent')
    def test_migration_on_copy_of_database(self):
        code = (
            'import sys, django\n'
            'from django.conf import settings\n'
            'settings.DATABASES["default"]["NAME"] = sys.argv[1]\n'
            'django.setup()\n'
            'from django.core.management import call_command\n'
            'call_command("migrate", verbosity=0)\n'
            'call_command("makemigrations", check=True, dry_run=True, verbosity=0)\n'
            'call_command("check", fail_level="WARNING")\n'
            'from users.models import AgenticRiskAssessment as A\n'
            'print("rows", len(list(A.objects.all())))\n')
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / 'copy.sqlite3'
            shutil.copy(PROJECT_ROOT / 'db.sqlite3', copy)
            connection = sqlite3.connect(copy)
            before = connection.execute('select count(*) from AgenticRiskAssessments').fetchone()[0]
            connection.close()
            done = subprocess.run(
                [sys.executable, '-c', code, str(copy)], cwd=PROJECT_ROOT, capture_output=True, text=True,
                env={**os.environ, 'DJANGO_SETTINGS_MODULE': 'AgenticAIRiskGovernance.settings'})
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertIn('rows %d' % before, done.stdout)


class UntouchedFilesTests(SimpleTestCase):
    def test_files_outside_the_ui_phase_unchanged_since_baseline(self):
        """The UI phase redesigned four pages. Forms, login, registration and the admin pages must stay as they were."""
        def git(*args):
            return subprocess.run(['git', *args], cwd=PROJECT_ROOT, capture_output=True, text=True)
        try:
            baseline = git('log', '--grep=^baseline: untouched code', '--format=%H', '-1').stdout.strip()
        except FileNotFoundError:
            baseline = ''
        if not baseline:
            self.skipTest('git or the baseline commit is not available')
        templates = 'assets/templates/'
        changed = git('diff', '--stat', baseline, '--', 'users/forms.py', 'assets/static/css/style.css',
                      templates + 'AdminLogin.html', templates + 'UserLogin.html', templates + 'UserRegistrations.html',
                      templates + 'admins', ':(exclude)' + templates + 'admins/adminbase.html')
        self.assertEqual((changed.returncode, changed.stdout), (0, ''))
