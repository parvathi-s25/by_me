"""Small residual network for tabular data (PyTorch, CPU)."""
import torch
from torch import nn


class ResidualBlock(nn.Module):
    def __init__(self, width, hidden, dropout):
        super().__init__()
        self.layers = nn.Sequential(
            nn.BatchNorm1d(width), nn.Linear(width, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, width))

    def forward(self, x):
        return x + self.layers(x)


class TabularResNet(nn.Module):
    def __init__(self, n_features=14, n_classes=4, width=64, hidden=128, blocks=3, dropout=0.1):
        super().__init__()
        self.config = dict(n_features=n_features, n_classes=n_classes, width=width, hidden=hidden, blocks=blocks,
                           dropout=dropout)
        self.input = nn.Linear(n_features, width)
        self.blocks = nn.Sequential(*[ResidualBlock(width, hidden, dropout) for _ in range(blocks)])
        self.output = nn.Linear(width, n_classes)

    def forward(self, x):
        return self.output(self.blocks(self.input(x)))


class WithSoftmax(nn.Module):
    """Outputs probabilities, so ResNet and Random Forest SHAP values share one unit."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, x):
        return torch.softmax(self.model(x), dim=1)
