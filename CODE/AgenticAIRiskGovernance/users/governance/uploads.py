"""Everything between the assessment page and the agents: validation, temporary files, running, saving.

Uploaded files are read as text, live in a temporary folder during the request and are then deleted.
"""
import csv
import hashlib
import io
import tempfile
import uuid
from pathlib import Path

from django.db import transaction
from django.utils.text import get_valid_filename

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


def sample_files(domain):
    folder = SAMPLES_DIR / domain
    return (folder / ('%s_01_Raw_Logs.log' % domain.title()), folder / ('%s_04b_System_Profile.csv' % domain.title()))


def sample_systems():
    """{domain: [{id, name}]} of the bundled samples."""
    found = {}
    for domain in DOMAINS:
        log, profile = sample_files(domain)
        if log.is_file() and profile.is_file():
            rows = _read_profile(profile.read_bytes())
            found[domain] = [{'id': row['system_id'], 'name': row['system_name']} for row in rows]
    return found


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
    """Return (log path, sha256, file name, rows from a profile file or None, checklist row or None)."""
    sample = post.get('sample')
    if sample:
        if sample not in DOMAINS:
            raise UploadError('Unknown sample.')
        log, profile = sample_files(sample)
        if not (log.is_file() and profile.is_file()):
            raise UploadError('The sample files are missing.')
        return log, hashlib.sha256(log.read_bytes()).hexdigest(), log.name, _read_profile(profile.read_bytes()), None

    upload = files.get('log_file')
    if not upload:
        raise UploadError('Please choose a log file or a sample.')
    if post.get('details_mode') == 'file':
        profile = files.get('profile_file')
        if not profile:
            raise UploadError('Please choose a profile file or use the quick checklist.')
        if not profile.name.lower().endswith('.csv') or profile.size > MAX_PROFILE_BYTES:
            raise UploadError('The profile must be a .csv file of at most 1 MB.')
        rows, checklist = _read_profile(profile.read()), None
    else:
        if post.get('domain') not in DOMAINS:
            raise UploadError('Please choose the domain.')
        rows, checklist = None, _checklist_profile(post)
    path, sha256 = _store_log(upload, folder)
    return path, sha256, upload.name[-255:], rows, checklist


def _write_profile(rows, folder):
    path = folder / 'profile.csv'
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, PROFILE_COLUMNS, restval='')
        writer.writeheader()
        writer.writerows(rows)
    return path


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
        names = {str(k): v for k, v in decisions.groupby('system_id')['system_key'].first().items()}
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
        profile = _write_profile(rows, folder)
        domains = {row['system_id'].upper(): _domain_key(row['domain']) for row in rows}
        without = [system for system in selected if not domains.get(system)]
        if without:
            raise UploadError(
                'The profile file has no row with a valid domain (Healthcare, Finance or Autonomous systems) for: %s.'
                % ', '.join(without))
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
