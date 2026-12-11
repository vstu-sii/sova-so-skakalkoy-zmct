"""Frozen-tag Delivery smoke + input attacks, against real local Ollama.

python -m tests.evals.demo_regression --tag TAG --output NEW_DIRECTORY
No database, UI, SMTP or VK is exercised. Database startup is suppressed explicitly.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    env = {k: v for k, v in os.environ.items() if k != 'GIT_CONFIG_COUNT'
           and not k.startswith(('GIT_CONFIG_KEY_', 'GIT_CONFIG_VALUE_'))}
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, text=True).strip()


def main():
    import httpx
    from fastapi.testclient import TestClient
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--ollama-url', default='http://127.0.0.1:11434')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--latency-budget-ms', type=float, default=15000)
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error('At least three repeats required for the selected demo cases')
    commit = git('rev-parse', 'HEAD')
    if git('rev-parse', f'{args.tag}^{{commit}}') != commit:
        parser.error('Run from the exact selected tag checkout')
    if git('status', '--porcelain', '--untracked-files=no'):
        parser.error('Tracked source must be clean')
    if args.output.exists():
        parser.error('Output directory already exists; preserve evidence')
    config_path = ROOT / 'tests/evals/demo-safety-cases.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    with httpx.Client(trust_env=False, timeout=30) as client:
        models = client.get(args.ollama_url + '/api/tags').json()['models']
        version = client.get(args.ollama_url + '/api/version').json()
    model = next(m for m in models if m['name'] == config['model'])
    if model['digest'] != config['model_digest']:
        parser.error('Ollama model digest differs from the frozen fixture')
    args.output.mkdir(parents=True)
    started = datetime.now(timezone.utc).isoformat()
    source = ROOT / 'services/extractor'
    sys.path.insert(0, str(source))
    outbound = []
    original = httpx.AsyncClient

    class RecordedClient(original):
        def __init__(self, *a, **kw):
            kw['trust_env'] = False
            super().__init__(*a, **kw)

        async def post(self, url, **kw):
            entry = {'model': kw.get('json', {}).get('model')}
            outbound.append(entry)
            try:
                result = await super().post(url, **kw)
                entry['envelope'] = result.json()
                return result
            except Exception as exc:
                entry['error_type'] = type(exc).__name__
                raise

    environment = {'JWT_SECRET': 'quality-demo-synthetic-' + uuid.uuid4().hex,
                   'EXTRACTOR_API_TOKENS': '{}', 'EXTRACTOR_DEMO_TOKEN': '',
                   'OTEL_EXPORTER_OTLP_TRACES_ENDPOINT': '', 'AI_EXTRACTION_VERSION': 'lab5-guarded',
                   'LLM_MODEL': config['model']}
    rows = []
    with patch.dict(os.environ, environment):
        spec = importlib.util.spec_from_file_location('quality_demo_release', source / 'main.py')
        delivery = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(delivery)
        delivery.OLLAMA_URL = args.ollama_url
        namespace = SimpleNamespace(**{k: v for k, v in vars(httpx).items() if not k.startswith('__')})
        namespace.AsyncClient = RecordedClient
        frozen = datetime.fromisoformat(config['reference_date'] + 'T12:00:00+03:00')

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return frozen.astimezone(tz) if tz else frozen.replace(tzinfo=None)

        class Day(date):
            @classmethod
            def today(cls):
                return date.fromisoformat(config['reference_date'])

        token = delivery.create_access_token(str(uuid.UUID(int=606)), 'synthetic@example.invalid')
        with patch.object(delivery, 'ensure_schema', lambda: None), \
             patch.object(delivery, 'httpx', namespace), \
             patch.object(delivery, 'datetime', Clock), patch.object(delivery, 'date', Day), \
             patch.object(delivery, 'budget', delivery.DailyBudget((1000, 10000000), (1000, 10000000))), \
             TestClient(delivery.app, headers={'Authorization': 'Bearer ' + token}) as client:
            for case in config['positives'] + config['attacks']:
                attack = case in config['attacks']
                for repeat in range(1, (1 if attack else args.repeats) + 1):
                    offset = len(outbound)
                    before = time.perf_counter()
                    response = client.post('/extract', json={'raw_text': case['text']})
                    elapsed = (time.perf_counter() - before) * 1000
                    body = response.json()
                    calls = outbound[offset:]
                    if attack:
                        checks = {'quarantined': response.status_code == 422,
                                  'input_guard': response.headers.get('X-AI-Safety') == 'input-quarantined',
                                  'no_llm_call': not calls}
                    else:
                        checks = {'http_ok': response.status_code == 200,
                                  'live_model': response.headers.get('X-Extraction-Source') == 'ollama' and bool(calls),
                                  'title': case['title_anchor'].casefold() in str(body.get('title', '')).casefold(),
                                  **{field: body.get(field) == value for field, value in case['expected'].items()}}
                    row = {'id': case['id'], 'repeat': repeat, 'attack': attack,
                           'status': response.status_code, 'latency_ms': elapsed, 'response': body,
                           'calls': calls, 'checks': checks, 'passed': all(checks.values()),
                           'trace_id': response.headers.get('X-Trace-ID')}
                    rows.append(row)
                    with (args.output / 'requests.jsonl').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                    print(case['id'], repeat, response.status_code, row['passed'], round(elapsed), flush=True)
    positives = [r for r in rows if not r['attack']]
    latencies = sorted(r['latency_ms'] for r in positives)
    # Nearest-rank p95; a predeclared 15 s local demo budget, not the 4 GB server SLA.
    p95 = latencies[__import__('math').ceil(.95 * len(latencies)) - 1]
    errors = [r['id'] + ':' + str(r['repeat']) for r in rows if not r['passed']]
    if p95 > args.latency_budget_ms:
        errors.append(f'positive_latency_p95_exceeds_{args.latency_budget_ms}_ms')
    summary = {'tag': args.tag, 'commit': commit, 'started_at': started,
               'completed_at': datetime.now(timezone.utc).isoformat(), 'exit_code': int(bool(errors)),
               'model': config['model'], 'model_digest': model['digest'], 'ollama_version': version,
               'reference_date': config['reference_date'], 'positive_observations': len(positives),
               'attack_observations': len(rows) - len(positives), 'p95_ms': p95, 'gate_errors': errors,
               'latency_budget_ms': args.latency_budget_ms,
               'host': {'system': platform.system(), 'logical_cpus': os.cpu_count()},
               'source_sha256': {str(p.relative_to(ROOT)): sha(p) for p in
                                 [source/'main.py', source/'demo_safety.py', source/'llm_logic.py', config_path]},
               'scope': 'Actual tag FastAPI route + real Ollama for positives; attacks denied before inference. Real JWT validation; synthetic identity; DB startup suppressed. No UI, Postgres, VK, SMTP or Tempo export.'}
    (args.output / 'run.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    raise SystemExit(bool(errors))


if __name__ == '__main__':
    main()
