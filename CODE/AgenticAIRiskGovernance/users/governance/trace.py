"""AgentTrace: a JSON-friendly record of what each agent did and why."""
from datetime import datetime, timezone


class AgentTrace:
    """Append-only view on a list of trace entries. Copies its input, so pipeline states stay independent."""

    def __init__(self, entries=None):
        self.entries = list(entries or [])

    def add(self, agent, step, decision, reason, inputs_summary=''):
        self.entries.append({
            'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'agent': agent,
            'step': step,
            'decision': decision,
            'reason': str(reason),
            'inputs_summary': str(inputs_summary),
        })
        return self

    def to_list(self):
        return self.entries
