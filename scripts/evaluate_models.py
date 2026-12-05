"""Recheck your own generated batches without calling an LLM."""
import argparse
import json
from pathlib import Path

from feeder_agents.model_audit import audit_batch, write_audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, action='append', required=True,
                        help='Generated batch directory containing manifest.json; repeat for multiple batches.')
    parser.add_argument('--requirements', type=Path, help='Optional JSON list of observable field/expected checks.')
    parser.add_argument('--output', type=Path, required=True, help='Directory for audit.json and audit.csv.')
    args = parser.parse_args()
    requirements = json.loads(args.requirements.read_text()) if args.requirements else None
    if requirements is not None and (not isinstance(requirements, list) or any(
            not isinstance(r, dict) or not {'field', 'expected'} <= r.keys() for r in requirements)):
        parser.error('--requirements must contain a list of field/expected objects')
    try:
        reports = [audit_batch(directory, requirements) for directory in args.run_dir]
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f'Cannot read batch: {exc}\n')
    report = write_audit(reports, args.output)
    print(json.dumps(dict(planned=report['planned'], accepted=report['accepted'], output=str(args.output))))
    return 0 if report['planned'] == report['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
