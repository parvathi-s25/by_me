"""Upload-only assessment: profile inference, the domain question, the amber card and the refinement form."""
import json
import re
from html import unescape

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse

from users.governance import rules, uploads
from users.governance.infer import infer_domain, infer_profile
from users.governance.presentation import CHECKLIST_WARNING
from users.models import AgenticRiskAssessment

from .test_ui import UiTestCase, make_log

CHECKLIST_RULES = {'EUAIA-ART11-DOCUMENTATION', 'EUAIA-ART27-FRIA', 'EUAIA-ART15-ROBUSTNESS'}


def fired(assessment):
    return {rule['code'] for rule in json.loads(assessment.triggered_rules)}


class InferenceTests(SimpleTestCase):
    def value(self, field, name, *actions):
        return infer_profile(name, actions)[field]['value']

    def test_domain_needs_a_clear_winner(self):
        self.assertEqual(infer_domain('loan-agent', [])['value'], 'finance')
        self.assertEqual(infer_domain('aml-triage', [])['value'], 'finance')
        self.assertEqual(infer_domain('agent', ['BLOCK_CARD'])['basis'], 'not_provided')
        self.assertEqual(infer_domain('patient-loan', [])['basis'], 'not_provided')
        other = infer_domain('support-chatbot', ['ANSWERED'], ['support-chatbot ANSWERED', 'loan-agent APPROVE'])
        self.assertEqual(other['value'], 'finance')
        self.assertIn('other systems', other['evidence'])

    def test_words_are_not_found_inside_other_words(self):
        self.assertEqual(self.value('interacts_with_people_art50', 'warehouse-robots'), 'no')
        self.assertEqual(infer_domain('cardiology-agent', [])['basis'], 'not_provided')
        self.assertEqual(infer_domain('calendar-agent', [])['basis'], 'not_provided')

    def test_fields(self):
        for field, name, actions, expected in (
                ('annex_iii_area', 'credit-limit', (), 'point 5(b)'), ('annex_iii_area', 'credit-scoring', (), 'point 5(b)'),
                ('annex_iii_area', 'emergency-triage', (), 'point 5(d)'), ('annex_iii_area', 'traffic-signal', (), 'point 2'),
                ('annex_iii_area', 'credit-card-fraud', (), 'none'), ('annex_i_route', 'x-ray-reader', (), 'medical'),
                ('annex_i_route', 'lane-assist', (), 'motor vehicle'), ('annex_i_route', 'robot-arm', (), 'machinery'),
                ('impact_area', 'loan-chatbot', (), 'Financial'), ('impact_area', 'faq-page', (), 'Convenience'),
                ('interacts_with_people_art50', 'helper', ('ESCALATED_TO_STAFF',), 'yes'),
                ('interacts_with_people_art50', 'aml-triage', ('ESCALATE',), 'no')):
            with self.subTest(name=name, field=field):
                self.assertIn(expected, self.value(field, name, *actions))

    def test_every_field_has_a_basis_and_evidence(self):
        profile = infer_profile('loan-agent', ['APPROVE'])
        self.assertEqual(profile['prohibited_practice_art5'],
                         {'value': 'no', 'basis': 'assumed', 'evidence': 'cannot be assessed from logs'})
        for name, item in profile.items():
            self.assertIn(item['basis'], ('inferred', 'assumed', 'not_provided'), name)
            self.assertTrue(item['evidence'], name)
            self.assertEqual(item['basis'] == 'not_provided', item['value'] == '', name)


class AssessmentPageTests(UiTestCase):
    def test_page_asks_only_for_a_log(self):
        page = self.client.get(self.url).content.decode()
        self.assertEqual(re.findall(r'<select[^>]*name="(\w+)"', page), ['domain'])
        self.assertRegex(page, r'id="domain-block"[^>]* hidden>')
        self.assertNotRegex(page, r'name="(doc_|sec_|profile_file|details_mode|use_case|fria)')
        self.assertIn('name="use_sample_profile"', page)
        self.assertNotRegex(page, r'use_sample_profile"[^>]*checked')

    def test_samples_run_without_a_profile(self):
        for domain in uploads.DOMAINS:
            with self.subTest(domain=domain):
                AgenticRiskAssessment.objects.all().delete()
                page = self.client.post(self.url, {'sample': domain}, follow=True)
                self.assertContains(page, '>Assumed<')
                saved = list(AgenticRiskAssessment.objects.all())
                self.assertEqual((len(saved), {a.domain for a in saved}), (5, {domain}))
                for a in saved:
                    steps = {entry['step']: entry['decision'] for entry in a.agent_trace}
                    self.assertEqual(steps['profile inference: prohibited_practice_art5'], 'assumed')
                    self.assertEqual(steps['profile inference: open questions'], 'ask')
                    self.assertFalse(fired(a) & CHECKLIST_RULES)
                    self.assertEqual({a.documentation_completeness, a.robustness_security, a.impact_assessment_coverage}, {50})

    def test_sample_with_its_profile_file(self):
        self.client.post(self.url, {'sample': 'finance', 'systems': 'BCU-AI-005', 'use_sample_profile': 'yes'})
        saved = AgenticRiskAssessment.objects.get()
        self.assertEqual(saved.system_name, 'Credit Limit Adjuster')
        self.assertIn('EUAIA-ART27-FRIA', fired(saved))
        self.assertEqual(saved.profile_values['impact_area']['basis'], 'provided')

    def test_unknown_domain_shows_one_dropdown_and_then_completes(self):
        def post(**extra):
            return self.client.post(self.url, {'log_file': SimpleUploadedFile('a.log', make_log()), **extra}, follow=True)
        page = post().content.decode()
        self.assertEqual(AgenticRiskAssessment.objects.count(), 0)
        self.assertEqual(page.count('<select'), 1)
        self.assertNotRegex(page, r'id="domain-block"[^>]* hidden>')
        self.assertIn('t detect the domain, please choose', page)
        self.assertContains(post(domain='healthcare'), 'Healthcare')
        saved = AgenticRiskAssessment.objects.get()
        self.assertEqual((saved.domain, saved.profile_values['domain']['basis']), ('healthcare', 'provided'))

    def test_a_detected_domain_is_not_overridden(self):
        self.client.post(self.url, {'domain': 'healthcare', 'log_file': SimpleUploadedFile('a.log', make_log(name='loan-agent'))})
        self.assertEqual(AgenticRiskAssessment.objects.get().domain, 'finance')

    def test_preview(self):
        def ask(body):
            return self.client.post(reverse('AssessmentPreview'), body, content_type='application/json')
        self.assertTrue(ask({'systems': [{'name': 'demo', 'actions': ['GO']}]}).json()['domain_needed'])
        self.assertFalse(ask({'systems': [{'name': 'loan-agent', 'actions': []}]}).json()['domain_needed'])
        for bad in ({}, {'systems': 3}, {'systems': ['x']}, [1]):
            self.assertEqual(ask(bad).status_code, 400)


class ReportTests(UiTestCase):
    def first(self, system='BCU-AI-005', sample='finance', **extra):
        self.client.post(self.url, {'sample': sample, 'systems': system, **extra})
        return AgenticRiskAssessment.objects.latest('id')

    def refine(self, assessment, **answers):
        return self.client.post(reverse('GovernanceReportRefine', args=[assessment.pk]), answers, follow=True)

    def test_amber_card_and_chips(self):
        saved = self.first()
        page = self.client.get(reverse('GovernanceReportDetail', args=[saved.pk]))
        for text in (CHECKLIST_WARNING, '>Inferred<', '>Assumed<', '>Not provided<', 'Improve this result (optional)',
                     '&#x27;credit&#x27;'):
            self.assertContains(page, text)
        self.assertNotContains(page, 'Assumed:</b> nothing in the log')
        self.assertEqual(self.client.get(reverse('GovernanceReportPdf', args=[saved.pk])).status_code, 200)

    def test_assumed_class_below_high_risk_is_flagged(self):
        saved = self.first('MMS-AI-003', 'autonomous')
        self.assertEqual(saved.eu_ai_act_class, 'Minimal')
        self.assertContains(self.client.get(reverse('GovernanceReportDetail', args=[saved.pk])), 'Assumed:</b> nothing in the log')
        page = self.refine(saved, annex_iii_area='2')
        self.assertContains(page, 'High-risk')
        self.assertNotContains(page, 'Assumed:</b> nothing in the log')

    def test_refinement_saves_a_linked_assessment(self):
        saved = self.first()
        page = self.refine(saved, fria_art27_status='not_done', **{name: 'no' for name in uploads.DOC_FIELDS})
        new = AgenticRiskAssessment.objects.latest('id')
        self.assertEqual((AgenticRiskAssessment.objects.count(), new.refined_from_id), (2, saved.pk))
        self.assertContains(page, 'Refines report %d' % saved.pk)
        self.assertEqual((new.documentation_completeness, new.impact_assessment_coverage, new.robustness_security), (0, 0, 50))
        self.assertEqual(fired(new) - fired(saved), {'EUAIA-ART11-DOCUMENTATION', 'EUAIA-ART27-FRIA'})
        self.assertGreater(new.violation_probability, saved.violation_probability)
        self.assertEqual((new.autonomy_level, new.source_sha256), (saved.autonomy_level, saved.source_sha256))
        saved.refresh_from_db()
        self.assertEqual(saved.documentation_completeness, 50)
        self.assertContains(self.client.get(reverse('GovernanceReportDetail', args=[saved.pk])), 'Refined in report %d' % new.pk)

    def test_refinement_with_all_reference_answers_equals_the_profile_run(self):
        """The stored register gives the same result as reading the log again."""
        full = self.first(use_sample_profile='yes')
        answers = {name: item['value'] for name, item in full.profile_values.items()
                   if name in uploads.DOC_FIELDS + uploads.SEC_FIELDS + ('fria_art27_status',)}
        self.refine(self.first(), **answers)
        new = AgenticRiskAssessment.objects.latest('id')
        for field in (*rules.ALL_SLIDERS, 'violation_probability', 'risk_tier', 'eu_ai_act_class', 'triggered_rules'):
            self.assertEqual(getattr(new, field), getattr(full, field), field)

    def test_favourable_action_makes_bias_measurable(self):
        lines = make_log(name='loan-agent').decode().splitlines()
        log = '\n'.join('%s group=%s' % (line.replace('APPROVE', 'DECLINE') if i % 4 == 1 else line, 'AB'[i % 2])
                        for i, line in enumerate(lines))
        self.client.post(self.url, {'log_file': SimpleUploadedFile('a.log', log.encode())})
        saved = AgenticRiskAssessment.objects.get()
        self.assertEqual((saved.bias_exposure, uploads.bias_actions(saved)), (40, ['APPROVE', 'DECLINE']))
        self.refine(saved, favourable_action='APPROVE')
        self.assertEqual(AgenticRiskAssessment.objects.latest('id').bias_exposure, 100)

    def test_refinement_refuses_bad_requests(self):
        saved = self.first()
        self.assertContains(self.refine(saved), 'at least one question')
        self.assertContains(self.refine(saved, domain='retail'), 'Unknown answer')
        self.assertContains(self.refine(self.legacy_record(), domain='finance'), 'no stored values')
        self.assertEqual(self.client.get(reverse('GovernanceReportRefine', args=[saved.pk])).status_code, 405)
        self.login(loginid='someone-else')
        self.assertEqual(self.refine(saved, domain='finance').status_code, 404)
        self.assertEqual(AgenticRiskAssessment.objects.count(), 2)


class RulesPageTests(UiTestCase):
    TITLES = ('Risk management system', 'Human oversight', 'Data and data governance',
              'Transparency and provision of information to deployers',
              'Post-market monitoring by providers and post-market monitoring plan', 'Technical documentation',
              'Record-keeping', 'Accuracy, robustness and cybersecurity',
              'Fundamental rights impact assessment for high-risk AI systems')
    TERMS = ('AI system', 'Provider', 'Deployer', 'High-risk AI system', 'Annex III', 'Annex I', 'Conformity assessment',
             'Human oversight', 'Post-market monitoring', 'Fundamental rights impact assessment (FRIA)', 'Serious incident',
             'Conformity gap')

    def test_metadata_is_complete(self):
        catalogue = rules.rule_catalogue()
        self.assertEqual(len(catalogue), 10)
        for rule in catalogue:
            for field in ('title', 'official_title', 'where', 'who', 'requires', 'meaning', 'indicator', 'measured',
                          'limitation', 'applies_from', 'fires_when', 'condition_text', 'severity'):
                self.assertTrue(rule[field], (rule['code'], field))

    def test_page_is_complete(self):
        page = unescape(self.client.get(reverse('ComplianceRules')).content.decode())
        for title in self.TITLES:
            self.assertIn('<h3>' + title, page)
        for term in self.TERMS:
            self.assertRegex(page, r'<dt>%s\s*<' % re.escape(term))
        for text in ('Prohibited', 'High-risk', 'Limited', 'Minimal'):
            self.assertIn('<h3>%s</h3>' % text, page)
        for text in ('2 Feb 2025', 'Aug 2026', '2 Dec 2027', '2 Aug 2028', 'term of this project, not a term of the Act',
                     '2.0 is subtracted', 'not numbers from the Act', 'common shorthand'):
            self.assertIn(text, page)
        for rule in rules.rule_catalogue():
            for field in ('where', 'who', 'requires', 'measured', 'limitation', 'applies_from'):
                self.assertIn(rule[field], page)
        self.assertEqual(re.findall(r'data-article="(\w+)" aria-pressed', page),
                         ['all', '9', '10', '11', '12', '13', '14', '15', '27', '72'])
        table = page[page.index('<table'):page.index('</table>')]
        self.assertEqual(table.count('<th scope="row">'), 11)

    def test_only_external_address_is_the_eur_lex_link(self):
        page = self.client.get(reverse('ComplianceRules')).content.decode()
        self.assertEqual(re.findall(r'https?://[^"\s<]+', page), [rules.REGULATION['url']])
        self.assertRegex(page, r'<a href="https://eur-lex[^>]*rel="noopener noreferrer"')
