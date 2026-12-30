"""Cleaned decisions -> one register row per system (stage 4 of the dataset scripts)."""
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

FAVOURABLE_ACTIONS_FILE = Path(__file__).resolve().parents[2] / 'config' / 'favourable_actions.json'


@lru_cache(maxsize=1)
def _configured_actions():
    if not FAVOURABLE_ACTIONS_FILE.exists():
        return {}
    return json.loads(FAVOURABLE_ACTIONS_FILE.read_text(encoding='utf-8'))


def favourable_action(system_id, profile=None):
    """The profile's favourable_action column wins over config/favourable_actions.json."""
    return str((profile or {}).get('favourable_action') or '').strip() or _configured_actions().get(system_id)


def confidence_shift(decisions):
    """Mean confidence of the last 15% of decisions minus the first 15%, by time."""
    ordered = decisions.sort_values('time', kind='stable')['confidence']
    count = max(1, int(len(ordered) * 0.15))
    return float(ordered.tail(count).mean() - ordered.head(count).mean())


def favourable_rate_gap(decisions, action):
    """|favourable rate of group A - group B|, or None when it cannot be measured."""
    if not action:
        return None
    rates = (decisions['action'] == action).groupby(decisions['group']).mean()
    if 'A' not in rates or 'B' not in rates:
        return None
    return float(abs(rates['A'] - rates['B']))


def group_action_rates(decisions, limit=20):
    """{action: {'A': rate, 'B': rate}} of the most frequent actions, so that bias can be measured later."""
    actions = [a for a in decisions['action'].value_counts().index[:limit] if a != 'UNKNOWN']
    rates = {}
    for action in actions:
        by_group = (decisions['action'] == action).groupby(decisions['group']).mean()
        if 'A' in by_group and 'B' in by_group:
            rates[action] = {'A': round(float(by_group['A']), 6), 'B': round(float(by_group['B']), 6)}
    return rates


def build_register_row(system_id, decisions, updates, window_days, profile=None):
    rows = decisions[decisions['system_id'] == system_id]
    if rows.empty:
        raise ValueError('No decisions for system %s' % system_id)
    reviewed = int(rows['human_review'].sum())
    model_updates = int((updates['system_id'] == system_id).sum())
    group_logged = bool(rows['group'].notna().mean() >= 0.5)
    data_level = rows['data_level'].mean()
    return {
        'system_id': system_id,
        'decisions': len(rows),
        'window_days': window_days,
        'auto_rate': float(rows['executed_auto'].mean()),
        'review_rate': float(rows['human_review'].mean()),
        'override_rate_of_reviewed': float(rows['human_override'].sum() / reviewed) if reviewed else 0.0,
        'explanation_rate': float(rows['explanation'].mean()),
        'mean_data_level': None if pd.isna(data_level) else float(data_level),
        'model_updates': model_updates,
        'updates_per_year': model_updates * 365 / window_days if window_days else 0.0,
        'confidence_shift': confidence_shift(rows),
        'group_data_logged': int(group_logged),
        'favourable_rate_gap': (
            favourable_rate_gap(rows, favourable_action(system_id, profile)) if group_logged else None),
        'group_action_rates': group_action_rates(rows) if group_logged else {},
        'incidents': int(rows['incident_flag'].sum()),
        'incident_severity_sum': int(rows['incident_severity'].sum()),
        'incident_rate': float(rows['incident_flag'].mean()),
        'log_complete_rate': float(rows['log_complete'].mean()),
    }
