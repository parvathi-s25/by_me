"""Guess a system's profile from its log when no profile was supplied. Fixed keyword rules, no LLM.

Every field returns {'value', 'basis', 'evidence'}. Basis: inferred (a keyword was found), assumed (a default that
the log cannot confirm) or not_provided (unknown, left blank). To change what is recognised, edit KEYWORDS.
"""
import re

from .sliders import DOC_FIELDS, SEC_FIELDS

INFERRED, ASSUMED, NOT_PROVIDED, PROVIDED = 'inferred', 'assumed', 'not_provided', 'provided'

FINANCIAL = ('loan', 'credit', 'lend', 'mortgage', 'fraud', 'aml', 'payment', 'card', 'bank')
KEYWORDS = {
    'domain': {
        'finance': FINANCIAL + ('limit',),
        'healthcare': ('patient', 'triage', 'clinic', 'sepsis', 'xray', 'radiolog', 'health', 'hospital', 'appointment',
                       'diagnos'),
        'autonomous': ('lane', 'drive', 'vehicle', 'robot', 'drone', 'traffic', 'signal', 'warehouse', 'fleet',
                       'navigation'),
    },
    # Checked from top to bottom, first hit wins. Money words come before Convenience.
    'impact_area': {
        'Physical safety': ('lane', 'vehicle', 'robot', 'drone', 'traffic', 'emergency'),
        'Health': ('patient', 'sepsis', 'xray', 'triage'),
        'Financial': FINANCIAL,
        'Convenience': ('chatbot', 'faq', 'scheduler', 'information', 'maintenance'),
    },
    # Each tuple is one pattern; all its words must be present.
    'annex_iii_area': {
        'Annex III point 5(b): creditworthiness evaluation (demo assumption)': (
            ('loan',), ('credit', 'limit'), ('credit', 'scor')),
        'Annex III point 5(d): emergency healthcare patient triage (demo assumption)': (('emergency', 'triage'),),
        'Annex III point 2: road traffic (demo assumption)': (('traffic', 'signal'), ('road', 'traffic')),
    },
    'annex_i_route': {
        'Annex I route: motor vehicle type-approval (demo assumption)': ('vehicle', 'lane'),
        'Annex I route: medical device software (demo assumption)': (
            'xray', 'radiolog', 'imaging', 'diagnos', 'sepsis'),
        'Annex I route: machinery (demo assumption)': ('robot', 'machine'),
    },
    'interacts_with_people_art50': {'yes': ('chatbot', 'assistant', 'faq', 'bot', 'answered', 'escalated')},
}
# "triage" is also used for alerts and tickets, so it is no medical word next to a financial one (aml-triage).
AMBIGUOUS = {'triage': FINANCIAL}
NAME_POINTS, ACTION_POINTS, MIN_LEAD = 2, 1, 2
MAX_ACTIONS = 50


def _field(value, basis, evidence):
    return {'value': value, 'basis': basis, 'evidence': evidence}


def _tokens(text):
    return re.findall(r'[a-z]+', re.sub(r'x[-_ ]ray', 'xray', text.lower()))


def _has(tokens, word):
    """Short words must match a whole token (bot is not in robot); longer ones match the start of a token."""
    if len(word) <= 4:
        return any(token in (word, word + 's', word + 'er', word + 'ing') for token in tokens)
    return any(token.startswith(word) for token in tokens)


def _hits(tokens, words):
    return [word for word in words if _has(tokens, word)
            and not any(_has(tokens, other) for other in AMBIGUOUS.get(word, ()))]


def _quoted(words):
    return ', '.join("'%s'" % word for word in dict.fromkeys(words))


def _vote(lines):
    """Points and matched words per domain. Each line starts with a system name, its actions follow."""
    points = {domain: 0 for domain in KEYWORDS['domain']}
    found = {domain: [] for domain in points}
    for line in lines:
        name, _, actions = line.partition(' ')
        everything = _tokens(line)
        for domain, words in KEYWORDS['domain'].items():
            hits = _hits(everything, words)
            in_name = [word for word in hits if _has(_tokens(name), word)]
            points[domain] += NAME_POINTS * len(in_name) + ACTION_POINTS * (len(hits) - len(in_name))
            found[domain] += hits
    first, second = sorted(points, key=points.get, reverse=True)[:2]
    return (first, found[first]) if points[first] - points[second] >= MIN_LEAD else (None, [])


def infer_domain(system_key, actions, sample_lines=()):
    """The system's own words decide; if they are unclear, the words of all systems in the same log do."""
    for lines, source in (([system_line(system_key, actions)], ''), (sample_lines, ' in the other systems of this log')):
        domain, words = _vote(lines)
        if domain:
            return _field(domain, INFERRED, _quoted(words) + source)
    return _field('', NOT_PROVIDED, 'no clear winner among the domain keywords')


def system_line(system_key, actions):
    return ' '.join([system_key, *list(actions)[:MAX_ACTIONS]])


def log_overview(decisions):
    """{system_id: (system name, most frequent actions)} from the cleaned decisions."""
    return {str(system_id): (rows['system_key'].iloc[0],
                             [a for a in rows['action'].value_counts().index[:MAX_ACTIONS] if a != 'UNKNOWN'])
            for system_id, rows in decisions.groupby('system_id')}


def infer_profile(system_key, actions, sample_lines=()):
    """Profile fields of one system. sample_lines: one system_line() per system in the log, for the domain only."""
    tokens = _tokens(system_line(system_key, actions))
    profile = {'domain': infer_domain(system_key, actions, sample_lines)}

    def first_match(field, missing):
        for value, words in KEYWORDS[field].items():
            hits = _hits(tokens, words)
            if hits:
                return _field(value, INFERRED, _quoted(hits))
        return missing

    profile['impact_area'] = first_match('impact_area', _field('', NOT_PROVIDED, 'no impact keyword found'))
    profile['annex_iii_area'] = next(
        (_field(value, INFERRED, _quoted(pattern)) for value, patterns in KEYWORDS['annex_iii_area'].items()
         for pattern in patterns if len(_hits(tokens, pattern)) == len(pattern)),
        _field('none', ASSUMED, 'no clear Annex III use case in the names'))
    profile['annex_i_route'] = first_match(
        'annex_i_route', _field('none', ASSUMED, 'no Annex I product word in the names'))
    profile['interacts_with_people_art50'] = first_match(
        'interacts_with_people_art50', _field('no', ASSUMED, 'no chatbot or assistant word in the names'))
    profile['prohibited_practice_art5'] = _field('no', ASSUMED, 'cannot be assessed from logs')
    for name in ('fria_art27_status', *DOC_FIELDS, *SEC_FIELDS):
        profile[name] = _field('', NOT_PROVIDED, 'not visible in a log')
    return profile


def supplied_profile(row, domain, source='system profile'):
    """The same structure for a profile that came with the request."""
    fields = {'domain': domain, **{name: str(row.get(name) or '').strip() for name in (
        'impact_area', 'annex_iii_area', 'annex_i_route', 'interacts_with_people_art50', 'prohibited_practice_art5',
        'fria_art27_status', *DOC_FIELDS, *SEC_FIELDS)}}
    return {name: _field(value, PROVIDED if value else NOT_PROVIDED, source if value else 'not answered')
            for name, value in fields.items()}
