"""Train the Random Forest and the tabular ResNet, evaluate once on the test split, save the artifacts."""
import json
import logging
from pathlib import Path

from .data import ARTIFACTS, DATASETS, FEATURES, SEED, TARGET, TIERS, load_training_data

logger = logging.getLogger(__name__)

NOTE = (
    'All data is synthetic. The labels come from a formula written for this project, with about 6% of labels '
    'deliberately shifted by one tier. These metrics show how well the models recover that formula, not how valid '
    'they are for real organisations.'
)
PARAM_GRID = {'max_depth': [10, 16], 'min_samples_leaf': [2, 5], 'max_features': ['sqrt', 0.5]}
QUICK_GRID = {'max_depth': [8], 'min_samples_leaf': [5], 'max_features': ['sqrt']}


def _split(X, y, domains):
    """70/15/15, stratified by (tier, domain)."""
    import numpy as np
    from sklearn.model_selection import train_test_split

    strata = np.array(['%s-%s' % pair for pair in zip(y, domains)])
    index = np.arange(len(y))
    train, rest = train_test_split(index, test_size=0.30, stratify=strata, random_state=SEED)
    val, test = train_test_split(rest, test_size=0.50, stratify=strata[rest], random_state=SEED)
    return train, val, test


def _train_forest(X, y, quick):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import GridSearchCV, StratifiedKFold

    trees = 60 if quick else 200
    search = GridSearchCV(
        RandomForestClassifier(n_estimators=trees, random_state=SEED),
        QUICK_GRID if quick else PARAM_GRID, scoring='f1_macro', n_jobs=4,
        cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED))
    search.fit(X, y)
    info = {'best_params': dict(search.best_params_, n_estimators=trees),
            'cv_macro_f1': round(float(search.best_score_), 4)}
    return search.best_estimator_, info


def _train_resnet(X_train, y_train, X_val, y_val, quick):
    import copy

    import torch
    from torch import nn

    from .resnet import TabularResNet

    torch.manual_seed(SEED)
    model = TabularResNet(n_features=X_train.shape[1], n_classes=len(TIERS))
    optimiser = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-3)
    loss_function = nn.CrossEntropyLoss()
    Xt, yt = torch.tensor(X_train, dtype=torch.float32), torch.tensor(y_train)
    Xv, yv = torch.tensor(X_val, dtype=torch.float32), torch.tensor(y_val)
    shuffler = torch.Generator().manual_seed(SEED)

    best_loss, best_state, best_epoch, patience = float('inf'), None, 0, 12
    max_epochs = 5 if quick else 120
    for epoch in range(1, max_epochs + 1):
        model.train()
        # drop_last: BatchNorm cannot train on a leftover batch of one row
        for batch in torch.utils.data.DataLoader(torch.randperm(len(Xt), generator=shuffler), batch_size=128,
                                                 drop_last=True):
            optimiser.zero_grad()
            loss_function(model(Xt[batch]), yt[batch]).backward()
            optimiser.step()
        model.eval()
        with torch.no_grad():
            loss = float(loss_function(model(Xv), yv))
        if loss < best_loss:
            best_loss, best_state, best_epoch = loss, copy.deepcopy(model.state_dict()), epoch
        elif epoch - best_epoch >= patience:
            break
    model.load_state_dict(best_state)
    model.eval()
    return model, {'best_epoch': best_epoch, 'epochs_run': epoch, 'validation_loss': round(best_loss, 4)}


def _evaluate(y_true, y_pred):
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

    return {
        'accuracy': round(float(accuracy_score(y_true, y_pred)), 4),
        'macro_f1': round(float(f1_score(y_true, y_pred, average='macro', zero_division=0)), 4),
        'confusion_matrix': confusion_matrix(y_true, y_pred, labels=range(len(TIERS))).tolist(),
    }


def main(output_dir=ARTIFACTS, datasets_dir=DATASETS, quick=False):
    """quick=True trains tiny models; it exists for the test suite only."""
    import joblib
    import numpy as np
    import torch

    output = Path(output_dir)
    X, y, domains = load_training_data(datasets_dir)
    train, val, test = _split(X, y, domains)

    forest, forest_info = _train_forest(X[train], y[train], quick)

    mean, std = X[train].mean(axis=0), X[train].std(axis=0)
    std[std == 0] = 1.0
    scaled = (X - mean) / std
    resnet, resnet_info = _train_resnet(scaled[train], y[train], scaled[val], y[val], quick)

    # The test split is used here for the first and only time.
    forest_probabilities = forest.predict_proba(X[test])
    with torch.no_grad():
        resnet_probabilities = torch.softmax(resnet(torch.tensor(scaled[test], dtype=torch.float32)), dim=1).numpy()
    ensemble = (forest_probabilities + resnet_probabilities) / 2
    majority = np.bincount(y[train]).argmax()

    metrics = {
        'note': NOTE,
        'quick_mode': quick,
        'seed': SEED,
        'target': TARGET,
        'tiers': list(TIERS),
        'rows': {'train': len(train), 'validation': len(val), 'test': len(test)},
        'test_tier_counts': np.bincount(y[test], minlength=len(TIERS)).tolist(),
        'confusion_matrix_layout': 'rows = true tier, columns = predicted tier',
        'majority_baseline': _evaluate(y[test], np.full(len(test), majority)),
        'random_forest': dict(_evaluate(y[test], forest_probabilities.argmax(axis=1)), **forest_info),
        'resnet': dict(_evaluate(y[test], resnet_probabilities.argmax(axis=1)), **resnet_info),
        'ensemble': _evaluate(y[test], ensemble.argmax(axis=1)),
    }

    output.mkdir(parents=True, exist_ok=True)
    joblib.dump(forest, output / 'rf.joblib', compress=3)
    torch.save({'config': resnet.config, 'state_dict': resnet.state_dict()}, output / 'resnet.pt')
    background = np.random.default_rng(SEED).choice(train, 100, replace=False)
    np.save(output / 'shap_background.npy', X[background])
    for name, content in (('scaler', {'mean': mean.tolist(), 'std': std.tolist()}),
                          ('feature_order', list(FEATURES)), ('metrics', metrics)):
        (output / (name + '.json')).write_text(json.dumps(content, indent=2) + '\n', encoding='utf-8')
    logger.info('Models trained, artifacts saved to %s', output)
    return metrics
