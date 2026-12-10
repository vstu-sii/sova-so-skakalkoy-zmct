"""Record a green release only after verifying live GitHub checks and artifacts."""
import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tag', required=True)
    p.add_argument('--repo', required=True, help='owner/repository')
    p.add_argument('--results', type=Path, required=True, help='Downloaded release-quality-evidence artifact')
    args = p.parse_args()
    root = Path(__file__).resolve().parents[2]
    sha = subprocess.check_output(['git', 'rev-parse', f'refs/tags/{args.tag}^{{commit}}'], cwd=root, text=True).strip()
    pages = json.loads(subprocess.check_output([
        'gh', 'api', '--paginate', '--slurp',
        f'repos/{args.repo}/commits/{sha}/check-runs?per_page=100'], text=True, encoding='utf-8'))
    latest = {}
    for page in pages:
        for check in page['check_runs']:
            if check['id'] > latest.get(check['name'], {}).get('id', -1):
                latest[check['name']] = check
    if 'Release Quality Gate' not in latest:
        raise SystemExit('No Release Quality Gate check on the tag SHA')
    bad = [name for name, c in latest.items()
           if c['status'] != 'completed' or c['conclusion'] != 'success']
    if bad:
        raise SystemExit('Release is not green: ' + ', '.join(bad))
    pin = json.loads((args.results / 'release.json').read_text(encoding='utf-8'))
    metrics = json.loads((args.results / 'metrics.json').read_text(encoding='utf-8'))
    run = json.loads((args.results / 'run.json').read_text(encoding='utf-8'))
    if pin['tag'] != args.tag or pin['commit'] != sha or pin['exit_code'] != 0:
        raise SystemExit('Artifact release provenance does not match successful tag')
    if metrics['gate_errors'] or run['revision'] != sha or run['records'] != 55:
        raise SystemExit('Incomplete or failed full golden run')
    evidence = dict(tag=args.tag, commit=sha, checked_at=datetime.now(timezone.utc).isoformat(),
                    checks=list(latest.values()), release=pin, gate_errors=metrics['gate_errors'])
    receipt = root / 'docs/quality/reports/lab5-green-release.json'
    receipt.write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    report = root / 'docs/quality/final-quality-report.md'
    text = report.read_text(encoding='utf-8').split('\n## Проверенный новый релиз\n')[0]
    url = latest['Release Quality Gate']['html_url']
    report.write_text(text + f'\n## Проверенный новый релиз\n\nТег **{args.tag}**, SHA **{sha}**: полный golden — 55 записей,\n'
        f'gate_errors=[], exit_code=0. Все последние проверки этого SHA завершены успешно.\n'
        f'[GitHub Actions]({url}). Подтверждение: reports/lab5-green-release.json.\n'
        'BLOCKED выше относится к старому v1.0.0-demo; его история не переписана.\n', encoding='utf-8')
    print('Verified green release:', args.tag, sha)


if __name__ == '__main__':
    main()
