"""Verify sharded release provenance and preserve complete evidence of the tag."""
import argparse
import csv
import hashlib
import json
import os
import subprocess
from pathlib import Path
from ml.dataset import load_dataset
from tests.evals.quality_gate import aggregate, write_rows
from tests.evals.metrics import calculate, check_gates

ROOT = Path(__file__).resolve().parents[2]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify_shard(meta, commit, rows, baseline_hash, guards_hash):
    expected_hash = sha256(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows).encode('utf-8'))
    expected = dict(revision=commit,model='qwen2.5:3b',provider='ollama',
        repeats=1,split='all',records=len(rows),dataset_sha256=expected_hash,
        baseline_source_sha256=baseline_hash,extraction_guards_sha256=guards_hash)
    for key,value in expected.items():
        if meta.get(key) != value:
            raise ValueError(f'Release shard provenance mismatch: {key}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tag',required=True)
    p.add_argument('--results',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args = p.parse_args()
    def git(*options):
        return subprocess.check_output(['git',*options],cwd=ROOT,text=True).strip()
    commit = git('rev-parse',f'refs/tags/{args.tag}^{{commit}}')
    if git('rev-parse','HEAD') != commit:
        raise SystemExit('Checkout is not the selected immutable release tag')
    dataset_path = ROOT/'docs/quality/golden-dataset/v3.jsonl'
    dataset = load_dataset(dataset_path)
    baseline_hash = sha256((ROOT/'ml/models/baseline.py').read_bytes())
    guards_hash = sha256((ROOT/'ml/extraction_guards.py').read_bytes())
    metadata,files = [],[]
    for index in range(2):
        folder = args.results/f'quality-shard-{index}'
        meta = json.loads((folder/'run.json').read_text(encoding='utf-8'))
        verify_shard(meta,commit,dataset[index::2],baseline_hash,guards_hash)
        metadata.append(meta)
        files.append(folder/'requests.jsonl')
    rows = aggregate(dataset,files,1)
    metrics = calculate(rows)
    thresholds = json.loads((ROOT/'tests/evals/quality-thresholds.json').read_text(encoding='utf-8'))
    errors = check_gates(metrics,thresholds)
    args.output.mkdir(parents=True,exist_ok=True)
    def save(name,data):
        (args.output/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write_rows(args.output/'requests.jsonl',rows)
    save('metrics.json',dict(dataset_records=len(dataset),observations=len(rows),
        dataset_sha256=sha256(dataset_path.read_bytes()),repeats=1,metrics=metrics,gate_errors=errors))
    save('run.json',dict(revision=commit,tag=args.tag,records=len(rows),repeats=1,
        model='qwen2.5:3b',provider='ollama',shards=metadata,
        scope='Tag source, original inputs, source hashes and complete result union verified'))
    save('release.json',dict(tag=args.tag,commit=commit,exit_code=int(bool(errors)),
        command='python -m tests.evals.release_pack',
        workflow_url=f"https://github.com/{os.getenv('GITHUB_REPOSITORY','vstu-sii/sova-so-skakalkoy-zmct')}/actions/runs/{os.getenv('GITHUB_RUN_ID','local')}",
        scope='Full golden and critical tests from the immutable tag'))
    with (args.output/'usage.csv').open('w',encoding='utf-8',newline='') as stream:
        writer = None
        for file in files:
            with file.with_name('usage.csv').open(encoding='utf-8',newline='') as source:
                reader = csv.DictReader(source)
                if writer is None:
                    writer = csv.DictWriter(stream,fieldnames=reader.fieldnames)
                    writer.writeheader()
                writer.writerows(reader)
    print('Release gate:', args.tag,commit,'observations=',len(rows),'errors=',errors)
    raise SystemExit(bool(errors))


if __name__ == '__main__':
    main()
