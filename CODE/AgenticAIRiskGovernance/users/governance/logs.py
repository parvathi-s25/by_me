"""Raw decision log -> parsed events -> cleaned decisions.

Port of stages 2 and 3 of the dataset scripts (*_pipeline.py). Every repair is counted in the
returned report, so the data-quality agent can show what was changed.
"""
import re
from pathlib import Path

import pandas as pd

LINE = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+(\w+)\s+(\S+)\s*(.*)$')
VERSION = re.compile(r'^(v\d+(?:\.\d+)*)(?:\s+(.*))?$')
KEY_VALUE = re.compile(r'(\w+)=("[^"]*"|\S+)')
UPDATE = re.compile(r'^MODEL_UPDATE\s+(v\S+)\s*->\s*(v\S+)')
DECISION_PREFIX = re.compile(r'^([A-Za-z]+)(\d+)-')

FIELDS = ['decision_id', 'action', 'confidence', 'data', 'executed', 'human_review', 'explanation', 'group',
          'reviewer', 'human_override', 'final_action', 'reason', 'incident', 'severity', 'trigger']
COLUMNS = ['line_no', 'timestamp', 'level', 'system_as_written', 'version_as_written', 'event_type',
           'from_version', 'to_version'] + FIELDS
DATA_LEVELS = {'none': 0, 'personal': 1, 'sensitive': 2}


def system_id_from_decision(decision_id):
    """'BCU001-000104' -> 'BCU-AI-001'; None when the id has another shape."""
    match = DECISION_PREFIX.match(decision_id) if isinstance(decision_id, str) else None
    return '%s-AI-%s' % (match.group(1).upper(), match.group(2)) if match else None


def parse_line(raw):
    """One raw line -> dict, or None if it is not a log line."""
    match = LINE.match(raw.strip())
    if not match:
        return None
    timestamp, level, system, rest = match.groups()
    row = {'timestamp': timestamp, 'level': level, 'system_as_written': system, 'version_as_written': None}
    version = VERSION.match(rest)
    if version:
        row['version_as_written'], rest = version.group(1), version.group(2) or ''
    row.update({k: v.strip('"') for k, v in KEY_VALUE.findall(rest) if k in FIELDS})
    update = UPDATE.match(rest)
    if update:
        row['event_type'] = 'MODEL_UPDATE'
        row['from_version'], row['to_version'] = update.groups()
    elif row.get('human_override') == 'yes':
        row['event_type'] = 'OVERRIDE'
    else:
        row['event_type'] = 'DECISION'
    return row


def parse_lines(lines):
    """Return (events DataFrame, report). Exact duplicate lines are dropped and counted."""
    rows, seen = [], set()
    report = {'lines_read': 0, 'unparsed_lines': 0, 'duplicate_lines_dropped': 0}
    for number, raw in enumerate(lines, 1):
        raw = raw.strip()
        if not raw:
            continue
        report['lines_read'] += 1
        if raw in seen:
            report['duplicate_lines_dropped'] += 1
            continue
        seen.add(raw)
        row = parse_line(raw)
        if row is None:
            report['unparsed_lines'] += 1
            continue
        row['line_no'] = number
        rows.append(row)
    return pd.DataFrame(rows, columns=COLUMNS).astype(object), report


def parse_log(path):
    with Path(path).open(encoding='utf-8', errors='replace') as handle:
        return parse_lines(handle)


def clean_events(events):
    """Return (decisions, model_updates, window_days, per-system report)."""
    events = events.copy()
    events['system_key'] = events['system_as_written'].str.strip().str.lower()
    events['time'] = pd.to_datetime(events['timestamp'], errors='coerce')
    # A system's id comes from the prefix of its decision ids; other lines find it through the system name.
    events['system_id'] = events['decision_id'].map(system_id_from_decision)
    known = events.dropna(subset=['system_id'])
    key_to_id = known.groupby('system_key')['system_id'].agg(lambda ids: ids.value_counts().index[0]).to_dict()
    events['system_id'] = events['system_id'].fillna(events['system_key'].map(key_to_id)).fillna(events['system_key'].str.upper())

    days = events['time'].dropna().dt.normalize()
    window_days = int((days.max() - days.min()).days) + 1 if len(days) else 0

    decisions = events[events['event_type'] == 'DECISION'].copy()
    overrides = events[(events['event_type'] == 'OVERRIDE') & events['decision_id'].notna()]
    updates = events[events['event_type'] == 'MODEL_UPDATE'].copy()

    decisions['log_complete'] = (
        decisions['version_as_written'].notna() & decisions['decision_id'].notna()
        & decisions['action'].notna() & decisions['time'].notna()).astype(int)
    decisions = decisions.sort_values(['system_id', 'time'], kind='stable').reset_index(drop=True)

    versions = decisions.groupby('system_id')['version_as_written']
    decisions['version_filled'] = decisions['version_as_written'].isna().astype(int)
    decisions['model_version'] = versions.ffill().fillna(versions.bfill())
    decisions['action_missing'] = decisions['action'].isna().astype(int)
    decisions['action'] = decisions['action'].fillna('UNKNOWN')
    decisions['name_fixed'] = (decisions['system_as_written'] != decisions['system_key']).astype(int)

    confidence = pd.to_numeric(decisions['confidence'], errors='coerce').astype(float)
    in_range = confidence.between(0, 1)
    decisions['confidence_missing'] = confidence.isna().astype(int)
    decisions['confidence_out_of_range'] = (confidence.notna() & ~in_range).astype(int)
    confidence = confidence.where(in_range)
    medians = confidence.groupby(decisions['system_id']).transform('median')
    decisions['confidence'] = confidence.fillna(medians).round(3)

    decisions['data_level'] = pd.to_numeric(decisions['data'].map(DATA_LEVELS), errors='coerce').astype(float)
    decisions['executed_auto'] = (decisions['executed'] == 'auto').astype(int)
    decisions['human_review'] = (decisions['human_review'] == 'yes').astype(int)
    decisions['explanation'] = (decisions['explanation'] == 'yes').astype(int)
    final_actions = overrides.drop_duplicates('decision_id', keep='last').set_index('decision_id')['final_action']
    decisions['human_override'] = decisions['decision_id'].isin(final_actions.index).astype(int)
    decisions['final_action'] = decisions['decision_id'].map(final_actions).fillna('')
    decisions['incident_flag'] = decisions['incident'].notna().astype(int)
    decisions['incident_severity'] = pd.to_numeric(decisions['severity'], errors='coerce').fillna(0).astype(int)

    report = {}
    for system_id, rows in decisions.groupby('system_id'):
        report[system_id] = {
            'decisions': len(rows),
            'confidence_missing': int(rows['confidence_missing'].sum()),
            'confidence_out_of_range': int(rows['confidence_out_of_range'].sum()),
            'versions_filled': int(rows['version_filled'].sum()),
            'actions_set_unknown': int(rows['action_missing'].sum()),
            'system_names_fixed': int(rows['name_fixed'].sum()),
            'overrides_merged': int(rows['human_override'].sum()),
            'repeated_decision_ids': int(rows['decision_id'].dropna().duplicated().sum()),
            'invalid_timestamps': int(rows['time'].isna().sum()),
            'incomplete_entries': int((1 - rows['log_complete']).sum()),
        }
    return decisions, updates, window_days, report
