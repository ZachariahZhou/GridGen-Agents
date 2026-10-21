"""Regenerate the five publication figures from compact data and native examples."""
import csv
import json
from pathlib import Path

from summarize_core_intent_matrix import model_data, plots

ROOT = Path(__file__).resolve().parents[1] / 'docs/results/intent_v4'


def value(text):
    if text == '':
        return None
    if text in ('True', 'False'):
        return text == 'True'
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


def rows(name):
    with (ROOT / name).open(newline='') as stream:
        return [{key: value(item) for key, item in row.items()}
                for row in csv.DictReader(stream)]


def main():
    graphs = {}
    for record in json.loads((ROOT / 'models/index.json').read_text()):
        _, graph, tiers, ties, _, source = model_data(ROOT / record['model'])
        graphs[record['request_id']] = (graph, tiers, ties, source)
    plots(ROOT, rows('requests.csv'), rows('measurements.csv'), graphs,
          rows('equipment.csv'))
    print('Wrote five PDF/PNG figure groups under docs/results/intent_v4/figures.')


if __name__ == '__main__':
    main()
