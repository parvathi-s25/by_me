"""EU AI Act class of a system, derived from its use-case profile (never from the sliders)."""

NOT_ASSESSED = {
    'eu_class': 'Not assessed',
    'legal_basis': 'no system profile provided',
    'applies_from': 'n/a',
}


def _text(profile, field):
    return str(profile.get(field) or '').strip()


def _result(eu_class, legal_basis, applies_from):
    return {'eu_class': eu_class, 'legal_basis': legal_basis, 'applies_from': applies_from}


def missing_class_fields(profile):
    """Profile answers the classification needs but that were left blank."""
    fields = ('prohibited_practice_art5', 'annex_iii_area', 'annex_i_route', 'interacts_with_people_art50')
    return [field for field in fields if not _text(profile or {}, field)]


def classify_eu_ai_act(profile):
    """First match wins. A blank answer is not treated as a 'yes'; see missing_class_fields()."""
    if not profile or len(missing_class_fields(profile)) == 4:
        return dict(NOT_ASSESSED)
    if (_text(profile, 'prohibited_practice_art5') or 'no').lower() != 'no':
        return _result('Prohibited', 'Art. 5', 'in force since 2025-02-02')
    if not (_text(profile, 'annex_iii_area') or 'none').lower().startswith('none'):
        return _result('High-risk', 'Art. 6(2) + Annex III', 'applies from 2027-12-02')
    if not (_text(profile, 'annex_i_route') or 'none').lower().startswith('none'):
        return _result('High-risk', 'Art. 6(1) + Annex I', 'applies from 2028-08-02')
    if _text(profile, 'interacts_with_people_art50').lower() == 'yes':
        return _result('Limited (transparency obligations)', 'Art. 50', 'applies since 2026-08-02')
    return _result('Minimal', 'no specific obligation', 'n/a')
