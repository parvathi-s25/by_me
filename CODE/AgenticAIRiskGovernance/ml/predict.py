"""Ensemble prediction: mean of the Random Forest and ResNet probabilities."""
import json
import logging
from functools import lru_cache
from types import SimpleNamespace

from .data import ARTIFACTS, FEATURES, TIERS, feature_row

logger = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _load(directory):
    import joblib
    import numpy as np
    import torch

    from .resnet import TabularResNet, WithSoftmax

    order = json.loads((directory / 'feature_order.json').read_text(encoding='utf-8'))
    if order != list(FEATURES):
        raise ValueError('feature_order.json does not match the code; run train_models again')
    scaler = json.loads((directory / 'scaler.json').read_text(encoding='utf-8'))
    saved = torch.load(directory / 'resnet.pt', map_location='cpu', weights_only=True)
    resnet = TabularResNet(**saved['config'])
    resnet.load_state_dict(saved['state_dict'])
    forest = joblib.load(directory / 'rf.joblib')
    forest.n_jobs = 1
    return SimpleNamespace(
        forest=forest, resnet=WithSoftmax(resnet).eval(), background=np.load(directory / 'shap_background.npy'),
        mean=np.array(scaler['mean']), std=np.array(scaler['std']))


def load_artifacts():
    """The trained models, or None when they are missing or cannot be loaded."""
    if not (ARTIFACTS / 'metrics.json').exists():
        return None
    try:
        return _load(ARTIFACTS)
    except Exception:
        logger.exception('Model artifacts could not be loaded')
        return None


def resnet_probabilities(models, X):
    import torch

    scaled = torch.tensor((X - models.mean) / models.std, dtype=torch.float32)
    with torch.no_grad():
        return models.resnet(scaled).numpy()


def predict_tier(sliders, domain):
    """None when no trained models are available, so that callers can fall back to the formula."""
    models = load_artifacts()
    if models is None:
        return None
    import numpy as np

    X = np.array([feature_row(sliders, domain)])
    probabilities = (models.forest.predict_proba(X)[0] + resnet_probabilities(models, X)[0]) / 2
    tier = int(probabilities.argmax())
    return {
        'tier': tier,
        'tier_name': TIERS[tier],
        'probabilities': {name: round(float(p), 6) for name, p in zip(TIERS, probabilities)},
        'model': 'ensemble',
    }
