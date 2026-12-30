"""Feature definition and loading of the synthetic training data."""
from pathlib import Path

from users.governance.rules import ALL_SLIDERS

BASE_DIR = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(__file__).resolve().parent / 'artifacts'
DATASETS = BASE_DIR / 'datasets' / 'EU_AI_Act_Governance_Datasets'

DOMAINS = ('healthcare', 'finance', 'autonomous')
DOMAIN_FEATURES = tuple('domain_' + name for name in DOMAINS)
FEATURES = tuple(ALL_SLIDERS) + DOMAIN_FEATURES
TARGET = 'risk_tier'
TIERS = ('minimal', 'limited', 'high', 'unacceptable')
SEED = 42


def feature_row(sliders, domain):
    """One model input (list of 14 numbers) in the fixed feature order."""
    if domain not in DOMAINS:
        raise ValueError('Unknown domain: %s' % domain)
    return [float(sliders[name]) for name in ALL_SLIDERS] + [float(domain == name) for name in DOMAINS]


def load_training_data(datasets_dir=DATASETS):
    """Return (X, y, domains). Only FEATURES are read as inputs, so no label-derived column can leak in."""
    import pandas as pd

    frames = []
    for domain in DOMAINS:
        name = domain.title()
        path = Path(datasets_dir) / name / ('%s_07_Training_Dataset.csv' % name)
        frame = pd.read_csv(path, usecols=list(ALL_SLIDERS) + [TARGET])
        for other in DOMAINS:
            frame['domain_' + other] = int(other == domain)
        frame['domain'] = domain
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    return data[list(FEATURES)].to_numpy(dtype='float64'), data[TARGET].to_numpy(dtype='int64'), data['domain'].to_numpy()
