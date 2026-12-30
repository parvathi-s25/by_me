from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from users.governance.agents import (
    STOPPED, list_systems, measured_bias_median, run_log_assessment, save_assessment,
)


class Command(BaseCommand):
    help = 'Assess AI systems from a raw decision log and a system profile.'

    def add_arguments(self, parser):
        parser.add_argument('--log', required=True)
        parser.add_argument('--profile', help='CSV in the *_04b_System_Profile.csv format; inferred from the log if omitted')
        parser.add_argument('--system', required=True, help='system id such as BCU-AI-001, or "all"')
        parser.add_argument('--domain', choices=['healthcare', 'finance', 'autonomous'],
                            help='inferred from the log if omitted (required with --profile)')
        parser.add_argument('--save', action='store_true', help='store the result as an AgenticRiskAssessment')
        parser.add_argument('--loginid', default='log-agent', help='owner of saved results')
        parser.add_argument('--no-llm', action='store_true', help='never call Groq, use the local summary')
        parser.add_argument('--bias-estimate', default=None,
                            help='value (0-100) used when bias cannot be measured, or "domain-median"; default 40')

    def handle(self, *args, **options):
        for name in ('log', 'profile'):
            if options[name] and not Path(options[name]).is_file():
                raise CommandError('File not found: %s' % options[name])
        if options['profile'] and not options['domain']:
            raise CommandError('--domain is required with --profile')
        estimate = options['bias_estimate']
        if estimate == 'domain-median':
            estimate = measured_bias_median(options['log'], options['profile'])
            if estimate is None:
                self.stdout.write('No system in this log has measured bias; using the neutral default.')
        elif estimate is not None:
            try:
                estimate = float(estimate)
            except ValueError:
                raise CommandError('--bias-estimate must be a number or "domain-median"')
            if not 0 <= estimate <= 100:
                raise CommandError('--bias-estimate must be between 0 and 100')

        systems = list_systems(options['log']) if options['system'].lower() == 'all' else [options['system']]
        if not systems:
            raise CommandError('No decisions found in %s' % options['log'])
        for system_id in systems:
            result = run_log_assessment(options['log'], options['profile'], system_id, options['domain'],
                                        bias_estimate=estimate, use_llm=not options['no_llm'])
            self._print(result)
            if options['save'] and result['status'] != STOPPED:
                self.stdout.write('Saved as assessment %s' % save_assessment(result, options['loginid']).pk)

    def _print(self, result):
        write = self.stdout.write
        write('\n=== %s  status: %s ===' % (result['system_id'], result['status']))
        if result['status'] == STOPPED:
            write('Stopped: %s' % result['stop_reason'])
        else:
            write('System: %s' % result['payload']['system_name'])
            write('Profile:')
            for name, item in result['profile_fields'].items():
                write('  %-28s %s  (%s: %s)' % (name, item['value'] or '-', item['basis'], item['evidence']))
            write('Sliders:')
            for name, value in result['sliders'].items():
                write('  %-28s %3d  (%s)' % (name, value, result['slider_basis'][name]))
            write('EU AI Act class: %(eu_class)s, %(legal_basis)s, %(applies_from)s' % result['eu_ai_act'])
            write('Conformity gap: %.2f%% (readiness, not a legal violation)' % result['conformity_gap'])
            write('Status: %s' % result['compliance_status'])
            write('Rules fired:')
            for rule in result['triggered_rules']:
                write('  %s (%s), weight %.2f' % (rule['code'], rule['article'], rule['weight']))
            if not result['triggered_rules']:
                write('  none')
            if result.get('ml_risk_tier'):
                write('ML tier: %s  %s' % (result['ml_risk_tier'], '  '.join(
                    '%s=%.3f' % item for item in result['ml_probabilities'].items())))
            else:
                write('ML tier: not available, formula tier used')
            write('Baseline formula: %s (score %s)' % (result['baseline_formula_tier'], result['baseline_risk_score']))
            write('Top factors [%s]:' % result['shap_explanation'][0]['method'])
            for item in result['shap_explanation'][:5]:
                write('  %-28s value %3s  %+.4f' % (item['feature'], item['value'], item['contribution']))
            write('Needs input:')
            for item in result['needs_input']:
                write('  %s: %s' % (item['field'], item['reason']))
            if not result['needs_input']:
                write('  nothing')
        write('Agent trace:')
        for entry in result['agent_trace']:
            write('  %(timestamp)s %(agent)s | %(step)s | %(decision)s | %(reason)s' % entry)
