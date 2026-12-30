"""Everything between the assessment page and the agents: validation, temporary files, running, saving.

Uploaded files are read as text, live in a temporary folder during the request and are then deleted.
"""
import csv
import hashlib
import io
import tempfile
import uuid
from functools import lru_cache
from pathlib import Path

from django.db import transaction
from django.utils.text import get_valid_filename

from .infer import NOT_PROVIDED, PROVIDED, infer_domain, log_overview, system_line
from .sliders import DOC_FIELDS, SEC_FIELDS

SAMPLES_DIR = Path(__file__).resolve().parents[2] / 'samples'
MAX_LOG_BYTES = 25 * 1024 * 1024
MAX_PROFILE_BYTES = 1024 * 1024
LOG_EXTENSIONS = ('.log', '.txt')
MAX_SYSTEMS = 20

DOMAINS = {'healthcare': 'Healthcare', 'finance': 'Finance', 'autonomous': 'Autonomous systems'}
IMPACT_AREAS = ('Convenience', 'Financial', 'Health', 'Physical safety')
ANNEX_III = (
    'Biometrics', 'Critical infrastructure', 'Education and vocational training', 'Employment and workers management',
    'Essential private and public services', 'Law enforcement', 'Migration, asylum and border control',
    'Justice and democratic processes')
FRIA = {'not_applicable': 'Not needed', 'not_done': 'Not done', 'partly_done': 'Partly done', 'done': 'Done'}
YES_NO = {'yes': 'yes', 'no': 'no'}
# form value -> profile value; an unanswered question stays blank and is reported as missing input
CHECKLIST_CHOICES = {
    'impact_area': {area: area for area in IMPACT_AREAS},
    'annex_iii_area': {'none': 'none', **{
        str(i): 'Annex III point %d: %s' % (i, name) for i, name in enumerate(ANNEX_III, 1)}},
    'annex_i_route': {'no': 'none', 'yes': 'Annex I product route'},
    'interacts_with_people_art50': YES_NO,
    'prohibited_practice_art5': {**YES_NO, 'not_sure': ''},
    'fria_art27_status': {key: key for key in FRIA},
}
PROFILE_COLUMNS = ('system_id', 'system_name', 'domain', *CHECKLIST_CHOICES, *DOC_FIELDS, *SEC_FIELDS,
                   'favourable_action')
CHECKLIST_LABELS = {
    'doc_system_description': 'System description', 'doc_design_specs': 'Design specifications',
    'doc_data_description': 'Data description', 'doc_testing_validation': 'Testing and validation',
    'doc_risk_management': 'Risk management', 'doc_change_log': 'Change log',
    'sec_access_control': 'Access control', 'sec_encryption': 'Encryption',
    'sec_adversarial_testing': 'Adversarial testing', 'sec_penetration_test': 'Penetration test',
    'sec_incident_response_plan': 'Incident response plan'}


class UploadError(Exception):
    """A problem the user can fix; the message is shown on the page."""


class DomainNeeded(UploadError):
    """The domain could not be inferred; the page shows its only dropdown."""


def sample_files(domain):
    folder = SAMPLES_DIR / domain
    return (folder / ('%s_01_Raw_Logs.log' % domain.title()), folder / ('%s_04b_System_Profile.csv' % domain.title()))


@lru_cache(maxsize=None)
def _systems_in_sample(domain):
    from .logs import clean_events, parse_log

    overview = log_overview(clean_events(parse_log(sample_files(domain)[0])[0])[0])
    return [{'id': system_id, 'name': name} for system_id, (name, _) in overview.items()]


def sample_systems():
    """{domain: [{id, name}]} of the bundled samples, named as in the log."""
    return {domain: _systems_in_sample(domain) for domain in DOMAINS
            if all(path.is_file() for path in sample_files(domain))}


def _domain_key(text):
    text = (text or '').strip().lower()
    return next((key for key in DOMAINS if text.startswith(key)), None)


def _read_profile(content):
    try:
        reader = csv.DictReader(io.StringIO(content.decode('utf-8-sig'), newline=''))
        rows = [{key: (row.get(key) or '').strip() for key in PROFILE_COLUMNS} for row in reader]
        columns = reader.fieldnames or []
    except (UnicodeDecodeError, csv.Error):
        raise UploadError('The profile file could not be read. Save it as a CSV file with UTF-8 encoding.')
    if 'system_id' not in columns:
        raise UploadError('The profile file has no system_id column. Use the template and commas as separators.')
    rows = [row for row in rows if row['system_id']]
    if not rows:
        raise UploadError('The profile file contains no systems.')
    return rows


def _store_log(upload, folder):
    """Validate the log and write it to the temporary folder. Returns (path, sha256)."""
    if Path(upload.name).suffix.lower() not in LOG_EXTENSIONS:
        raise UploadError('Please upload a .log or .txt file.')
    if upload.size > MAX_LOG_BYTES:
        raise UploadError('The log file is larger than 25 MB.')
    if not upload.size:
        raise UploadError('The log file is empty.')
    digest = hashlib.sha256()
    path = folder / ('uploaded_' + get_valid_filename(upload.name)[-80:])
    with path.open('wb') as target:
        for chunk in upload.chunks():
            if b'\0' in chunk:
                raise UploadError('This does not look like a plain text log. Save it as UTF-8 text and try again.')
            digest.update(chunk)
            target.write(chunk)
    return path, digest.hexdigest()


def _checklist_profile(post):
    row = {}
    for field, choices in CHECKLIST_CHOICES.items():
        answer = post.get(field, '')
        if answer and answer not in choices:
            raise UploadError('Unknown answer for %s.' % field)
        row[field] = choices.get(answer, '')
    for field in DOC_FIELDS + SEC_FIELDS:
        row[field] = 'yes' if post.get(field) else 'no'
    row['favourable_action'] = post.get('favourable_action', '').strip()[:60]
    return row


def _prepare(post, files, folder):
    """Return (log path, sha256, file name, rows from a profile file or None, checklist row or None).

    The page sends only a log, so both profile parts are None and the Assessment Agent infers the profile.
    A profile file or the old checklist is still accepted (details_mode).
    """
    sample = post.get('sample')
    if sample:
        if sample not in DOMAINS:
            raise UploadError('Unknown sample.')
        log, profile = sample_files(sample)
        if not (log.is_file() and profile.is_file()):
            raise UploadError('The sample files are missing.')
        rows = _read_profile(profile.read_bytes()) if post.get('use_sample_profile') else None
        return log, hashlib.sha256(log.read_bytes()).hexdigest(), log.name, rows, None

    upload = files.get('log_file')
    if not upload:
        raise UploadError('Please choose a log file or a sample.')
    rows = checklist = None
    if post.get('details_mode') == 'file':
        profile = files.get('profile_file')
        if not profile:
            raise UploadError('Please choose a profile file .')
        if not profile.name.lower().endswith('.csv') or profile.size > MAX_PROFILE_BYTES:
            raise UploadError('The profile must be a .csv file of at most 1 MB.')
        rows = _read_profile(profile.read())
    elif post.get('details_mode') == 'checklist':
        if post.get('domain') not in DOMAINS:
            raise UploadError('Please choose the domain.')
        checklist = _checklist_profile(post)
    path, sha256 = _store_log(upload, folder)
    return path, sha256, upload.name[-255:], rows, checklist


def _write_profile(rows, folder):
    path = folder / 'profile.csv'
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, PROFILE_COLUMNS, restval='')
        writer.writeheader()
        writer.writerows(rows)
    return path


def _inferred_domains(overview, selected, chosen):
    """{system: None if the agent can infer the domain, else the domain the user chose}."""
    lines = [system_line(*item) for item in overview.values()]
    unclear = [system for system in selected if infer_domain(*overview[system], lines)['basis'] == NOT_PROVIDED]
    if unclear and chosen not in DOMAINS:
        raise DomainNeeded("We couldn't detect the domain. Choose it below, select the log file again and run the "
                           'assessment.')
    return {system: chosen if system in unclear else None for system in selected}


def domain_needed(systems):
    """Preview for the page: True if the domain of a system cannot be inferred. systems: [{name, actions}]."""
    items = [(str(s['name']).lower(), [str(action) for action in s['actions']]) for s in systems]
    lines = [system_line(*item) for item in items]
    return any(infer_domain(*item, lines)['basis'] == NOT_PROVIDED for item in items)


def run_upload(post, files, loginid, user_name):
    """Run the agents for every selected system and save the results.

    Returns (batch_id, saved assessments, stopped results). Stopped systems are not saved.
    """
    from .agents import STOPPED, run_log_assessment, save_assessment
    from .logs import clean_events, parse_log

    with tempfile.TemporaryDirectory(prefix='governance_') as name:
        folder = Path(name)
        log, sha256, file_name, rows, checklist = _prepare(post, files, folder)
        decisions = clean_events(parse_log(log)[0])[0]
        overview = log_overview(decisions)
        names = {system_id: name for system_id, (name, _) in overview.items()}
        if not names:
            raise UploadError('No decision lines were found. Check that the log uses the expected key=value format.')
        selected = list(dict.fromkeys(post.getlist('systems'))) or sorted(names)
        if any(system not in names for system in selected):
            raise UploadError('A selected system is not in this log. Please choose the systems again.')
        if len(selected) > MAX_SYSTEMS:
            raise UploadError('Please select at most %d systems per run.' % MAX_SYSTEMS)

        if checklist is not None:
            rows = [{**checklist, 'system_id': system, 'system_name': names[system], 'domain': post['domain']}
                    for system in selected]
        if rows is None:
            profile, domains = None, _inferred_domains(overview, selected, post.get('domain'))
        else:
            profile = _write_profile(rows, folder)
            domains = {row['system_id'].upper(): _domain_key(row['domain']) for row in rows}
            without = [system for system in selected if not domains.get(system)]
            if without:
                raise UploadError(
                    'The profile file has no row with a valid domain (Healthcare, Finance or Autonomous systems) '
                    'for: %s.' % ', '.join(without))
        # The pages work offline and send nothing derived from a log to a third party, so no LLM here.
        results = [run_log_assessment(log, profile, system, domains[system], use_llm=False) for system in selected]

    batch_id = uuid.uuid4().hex
    texts = {key: post.get(key, '').strip()[:5000] for key in ('use_case', 'policy_context')}
    saved, stopped = [], []
    with transaction.atomic():
        for result in results:
            if result['status'] == STOPPED:
                stopped.append(result)
                continue
            saved.append(save_assessment(
                result, loginid, user_name, source_file_name=file_name, source_sha256=sha256, batch_id=batch_id,
                system_name=result['payload']['system_name'][:150], **_filled(texts)))
    return batch_id, saved, stopped


def _filled(texts):
    return {key: value for key, value in texts.items() if value}


# --- Optional refinement on the report page ---

REFINE_GROUPS = (
    ('About the system', ('domain', *CHECKLIST_CHOICES)),
    ('Documents that exist', DOC_FIELDS),
    ('Security measures in place', SEC_FIELDS),
)
_YES_NO_LABELS = [('yes', 'Yes'), ('no', 'No')]
REFINE_OPTIONS = {
    'domain': list(DOMAINS.items()),
    'impact_area': [(area, area) for area in IMPACT_AREAS],
    'annex_iii_area': [('none', 'None')] + [(str(i), '%d. %s' % (i, name)) for i, name in enumerate(ANNEX_III, 1)],
    'annex_i_route': _YES_NO_LABELS,
    'interacts_with_people_art50': _YES_NO_LABELS,
    'prohibited_practice_art5': _YES_NO_LABELS + [('not_sure', 'Not sure')],
    'fria_art27_status': list(FRIA.items()),
    **{name: _YES_NO_LABELS for name in DOC_FIELDS + SEC_FIELDS},
}


def can_refine(assessment):
    return bool(assessment.register_values and assessment.profile_values and assessment.data_quality)


def bias_actions(assessment):
    """Actions the user can name as the favourable one, if that would make the bias measurable."""
    register = assessment.register_values or {}
    if register.get('favourable_rate_gap') is not None or register.get('mean_data_level') == 0:
        return []
    return list(register.get('group_action_rates') or {})


def refine(assessment, post):
    """Re-run an assessment from its stored register values with the answers of the form. Blank keeps a value."""
    from .agents import STOPPED, run_refinement, save_assessment

    if not can_refine(assessment):
        raise UploadError('This report has no stored values to start from. Please upload the log again.')
    fields, register = dict(assessment.profile_values), dict(assessment.register_values)
    changed = []
    for name, options in REFINE_OPTIONS.items():
        answer = post.get(name, '')
        if not answer:
            continue
        if answer not in dict(options):
            raise UploadError('Unknown answer for %s.' % name)
        value = CHECKLIST_CHOICES.get(name, {}).get(answer, answer)
        fields[name] = {'value': value, 'basis': PROVIDED if value else NOT_PROVIDED,
                        'evidence': 'answered on the report page'}
        changed.append(name)
    action = post.get('favourable_action', '')
    if action:
        if action not in bias_actions(assessment):
            raise UploadError('Unknown favourable action.')
        rates = register['group_action_rates'][action]
        register['favourable_rate_gap'] = abs(rates['A'] - rates['B'])
        changed.append('favourable_action')
    if not changed:
        raise UploadError('Answer at least one question to refine the result.')

    result = run_refinement(
        register['system_id'], assessment.system_name, register, fields, assessment.data_quality,
        'refinement of report %d, answered: %s' % (assessment.pk, ', '.join(changed)))
    if result['status'] == STOPPED:
        raise UploadError('The refinement could not be completed. Please try again.')
    return save_assessment(
        result, assessment.loginid, assessment.user_name, refined_from=assessment, use_case=assessment.use_case,
        policy_context=assessment.policy_context, source_file_name=assessment.source_file_name,
        source_sha256=assessment.source_sha256)
