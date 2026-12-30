"""SHAP explanation of the ensemble prediction, in probability units of the predicted tier."""
import logging
from functools import lru_cache

from .data import FEATURES, SEED, feature_row
from .predict import load_artifacts, predict_tier, resnet_probabilities

logger = logging.getLogger(__name__)


def _for_class(values, tier):
    """SHAP versions return a list per class or one (rows, features, classes) array; pick our row and class."""
    import numpy as np

    values = np.stack(values, axis=-1) if isinstance(values, list) else np.asarray(values)
    return values[0, :, tier]


@lru_cache(maxsize=1)
def _tree_explainer(forest):
    import shap

    return shap.TreeExplainer(forest)


def _forest_values(models, X, tier):
    return _for_class(_tree_explainer(models.forest).shap_values(X), tier)


def _gradient_values(models, X, tier):
    import shap
    import torch

    background, row = (torch.tensor((data - models.mean) / models.std, dtype=torch.float32)
                       for data in (models.background, X))
    # The estimate is sampled; the fixed seed makes repeated runs identical.
    return _for_class(shap.GradientExplainer(models.resnet, background).shap_values(row, nsamples=500, rseed=SEED), tier)


def _kernel_values(models, X, tier):
    import shap

    explainer = shap.KernelExplainer(lambda data: resnet_probabilities(models, data), models.background[:50])
    return _for_class(explainer.shap_values(X, nsamples=200, silent=True), tier)


def explain(sliders, domain, tier=None):
    """All 14 features sorted by absolute SHAP value, or None when no models are available.

    'impact' repeats 'contribution' because the existing pages read that key.
    """
    models = load_artifacts()
    if models is None:
        return None
    import numpy as np

    if tier is None:
        tier = predict_tier(sliders, domain)['tier']
    row = feature_row(sliders, domain)
    X = np.array([row])

    values, methods = [_forest_values(models, X, tier)], ['TreeExplainer(RandomForest)']
    for name, function in (('GradientExplainer(ResNet)', _gradient_values), ('KernelExplainer(ResNet)', _kernel_values)):
        try:
            result = function(models, X, tier)
            if not np.isfinite(result).all():
                raise ValueError('non-finite SHAP values')
        except Exception:
            logger.warning('%s failed, trying the next method', name, exc_info=True)
            continue
        values.append(result)
        methods.append(name)
        break

    method = 'shap: mean of ' + ' + '.join(methods) if len(methods) > 1 else 'shap: ' + methods[0]
    items = []
    for feature, value, contribution in zip(FEATURES, row, np.mean(values, axis=0)):
        contribution = round(float(contribution), 4)
        items.append({
            'feature': feature.replace('_', ' ').title(),
            'value': int(value),
            'contribution': contribution,
            'impact': contribution,
            'direction': 'increases' if contribution > 0 else 'decreases' if contribution < 0 else 'neutral',
            'method': method,
        })
    return sorted(items, key=lambda item: abs(item['contribution']), reverse=True)
