"""Verify live GitHub checks and downloaded artifacts before recording PASS.

This post-run receipt tool does not rewrite previous lab reports or the tag.
"""
import argparse
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--repo', default='vstu-sii/sova-so-skakalkoy-zmct')
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--gh', default='gh')
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items() if k != 'GIT_CONFIG_COUNT'
           and not k.startswith(('GIT_CONFIG_KEY_', 'GIT_CONFIG_VALUE_'))}
    sha = subprocess.check_output(['git', 'rev-parse', args.tag+'^{commit}'],
                                  cwd=ROOT, env=env, text=True).strip()
    pages = json.loads(subprocess.check_output([args.gh, 'api', '--paginate', '--slurp',
        f'repos/{args.repo}/commits/{sha}/check-runs?per_page=100'], text=True, encoding='utf-8'))
    latest = {}
    for page in pages:
        for check in page['check_runs']:
            if check['id'] > latest.get(check['name'], {}).get('id', -1):
                latest[check['name']] = check
    required = ['Release Quality Gate', 'Delivery demo and redteam on tag', 'Quality Gate',
                'Critical paths and output boundary', 'Full golden dataset shard 0',
                'Full golden dataset shard 1']
    for name in required:
        if not any(n == name or n.endswith(' / '+name) for n in latest):
            raise SystemExit('Missing required check: '+name)
    if any(c['status'] != 'completed' or c['conclusion'] != 'success' for c in latest.values()):
        raise SystemExit('All latest checks on the immutable SHA must be completed/success')
    pin = load(args.results/'release.json')
    run = load(args.results/'run.json')
    metrics = load(args.results/'metrics.json')
    demo = load(args.results/'demo/run.json')
    rows = [json.loads(line) for line in (args.results/'demo/requests.jsonl').read_text(encoding='utf-8').splitlines()]
    assert pin['tag'] == args.tag and pin['commit'] == sha and pin['exit_code'] == 0
    assert run['revision'] == sha and run['records'] == 55 and metrics['observations'] == 55
    assert not metrics['gate_errors'] and not demo['gate_errors']
    assert demo['tag'] == args.tag and demo['commit'] == sha and demo['exit_code'] == 0
    assert demo['model'] == 'qwen2.5:1.5b'
    assert demo['model_digest'] == '65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b'
    assert demo['positive_observations'] == 12 and demo['attack_observations'] == 26
    assert len(rows) == 38 and all(r['passed'] and all(r['checks'].values()) for r in rows)
    assert all(not r['calls'] and r['status'] == 422 for r in rows if r['attack'])
    xml = ET.parse(args.results/'tests/all-tests.xml')
    tests = xml.findall('.//testcase')
    assert len(tests) >= 134 and not xml.findall('.//failure') and not xml.findall('.//error')
    assert not xml.findall('.//skipped')
    uc = ET.parse(args.results/'tests/critical-uc.xml')
    assert len(uc.findall('.//testcase')) == 5
    receipt = {'tag': args.tag, 'commit': sha, 'checked_at': datetime.now(timezone.utc).isoformat(),
               'verdict': 'PASS', 'checks': list(latest.values()), 'release': pin,
               'full_dataset': 55, 'deterministic_tests': len(tests), 'demo': demo,
               'gate_errors': [], 'calendar_T_minus_1': 'Not certified: actual Demo Day must be supplied separately'}
    if args.output.exists():
        raise SystemExit('Receipt exists; preserve evidence and choose a new output file')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Verified actual green demo release:', args.tag, sha)


if __name__ == '__main__':
    main()
