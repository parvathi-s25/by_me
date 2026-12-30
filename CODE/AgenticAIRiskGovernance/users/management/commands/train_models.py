from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ml import train
from ml.data import ARTIFACTS, DATASETS


class Command(BaseCommand):
    help = 'Train the Random Forest and the tabular ResNet on the synthetic datasets.'

    def add_arguments(self, parser):
        parser.add_argument('--output-dir', default=str(ARTIFACTS))
        parser.add_argument('--datasets-dir', default=str(DATASETS))
        parser.add_argument('--quick', action='store_true', help='tiny models, for the test suite only')

    def handle(self, *args, **options):
        if not Path(options['datasets_dir']).is_dir():
            raise CommandError('Datasets not found: %s (see MANUAL_STEPS.md)' % options['datasets_dir'])
        metrics = train.main(options['output_dir'], options['datasets_dir'], options['quick'])
        self.stdout.write('%-18s %8s %8s' % ('test split', 'accuracy', 'macro-F1'))
        for name in ('majority_baseline', 'random_forest', 'resnet', 'ensemble'):
            self.stdout.write('%-18s %8.4f %8.4f' % (name, metrics[name]['accuracy'], metrics[name]['macro_f1']))
        self.stdout.write(metrics['note'])
