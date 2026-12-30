"""Compare the profile inference with the reference profiles of the 15 demo systems -> INFERENCE_CHECK.md."""
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from users.governance.uploads import DOMAINS, sample_files

ROOT = Path(__file__).resolve().parents[3]
FIELDS = ('domain', 'impact_area', 'annex_iii_area', 'annex_i_route', 'interacts_with_people_art50',
          'prohibited_practice_art5')


def comparable(field, value):
    """Domain key, Annex III point number, Annex I product, otherwise the lower-case answer."""
    value = value.lower()
    if field == 'domain':
        return next((key for key in DOMAINS if value.startswith(key)), value)
    if field == 'annex_iii_area':
        point = re.search(r'point (\d+)', value)
        return point.group(1) if point else value
    return value.split(' (')[0]


def assess_domain(domain):
    """Both runs of all systems of one domain. Runs in its own process."""
    import django
    django.setup()
    from users.governance.agents import list_systems, load_profiles, run_log_assessment

    log, profile = sample_files(domain)
    rows = []
    for system in list_systems(log):
        alone = run_log_assessment(log, None, system, use_llm=False)
        full = run_log_assessment(log, profile, system, domain, use_llm=False)
        rows.append({
            'system': system, 'name': alone.get('profile', {}).get('system_name', ''),
            'inferred': alone.get('profile_fields', {}), 'reference': load_profiles(profile)[system],
            'runs': [(r['status'], r['eu_ai_act']['eu_class'], r['risk_tier'], r['conformity_gap'],
                      len(r['triggered_rules'])) for r in (alone, full)]})
    return rows


class Command(BaseCommand):
    help = 'Write INFERENCE_CHECK.md: inferred against reference profiles, and upload-only against with-profile runs.'

    def add_arguments(self, parser):
        parser.add_argument('--output', default=str(ROOT / 'INFERENCE_CHECK.md'))

    def handle(self, *args, **options):
        if not all(path.is_file() for domain in DOMAINS for path in sample_files(domain)):
            raise CommandError('The sample files are missing.')
        with ProcessPoolExecutor(len(DOMAINS)) as pool:
            rows = [row for part in pool.map(assess_domain, DOMAINS) for row in part]
        matches = {field: 0 for field in FIELDS}
        details, runs = [], []
        for row in rows:
            for field in FIELDS:
                item, reference = row['inferred'][field], row['reference'][field]
                same = comparable(field, item['value']) == comparable(field, reference)
                matches[field] += same
                details.append('| %s %s | %s | %s (%s) | %s | %s |' % (
                    row['system'], row['name'], field, item['value'] or '-', item['basis'], reference,
                    'match' if same else '**mismatch**'))
            alone, full = row['runs']
            runs.append('| %s %s | %.2f%% | %.2f%% | %s | %s | %s | %s |' % (
                row['system'], row['name'], alone[3], full[3], alone[1], full[1], alone[2], full[2]))
        rates = ['| %s | %d of %d | %.0f%% |' % (field, matches[field], len(rows), 100 * matches[field] / len(rows))
                 for field in FIELDS]
        text = TEXT % ('\n'.join(rates), '\n'.join(runs), '\n'.join(details))
        Path(options['output']).write_text(text, encoding='utf-8', newline='\n')
        self.stdout.write('\n'.join(rates + runs + [line for line in details if 'mismatch' in line]))


TEXT = '''# Inference check

How well does the Assessment Agent guess a system's profile from the log alone? Each of the 15 demo systems was run without a
profile, and the result was compared with its reference profile. Create this file again with `python manage.py check_inference`.

The systems and the reference answers are fictional, and 15 systems are too few to predict how well the keywords work on real logs.

## Agreement per field

| Field | Agreement | Rate |
|---|---|---|
%s

- Art. 5 is always assumed to be "no", and all 15 references say "no". Its rate says nothing about detection.
- For Annex III the point number is compared, not the letter, because the emergency triage reference has no letter.
- The impact assessment status, 6 documentation and 5 security answers are never inferred, so they are not scored.
- Mismatches were left as they are. Adding words until all 15 agree would only fit the keywords to these examples.

## Upload only against with profile

| System | Gap, upload only | Gap, with profile | Class, upload only | Class, with profile | Tier, upload only | Tier, with profile |
|---|---|---|---|---|---|---|
%s

## All comparisons

| System | Field | Inferred | Reference | Result |
|---|---|---|---|---|
%s
'''
