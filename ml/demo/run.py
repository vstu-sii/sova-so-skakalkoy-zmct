"""python -m ml.demo.run run --render | replay CASE_ID. Never publishes anything."""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from .common import check, digest, replay, seal, summarize

ROOT=Path(__file__).resolve().parents[2]
CASES=Path(__file__).with_name('cases.json')


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True,env=git_environment()).strip()


def git_environment():
    # Windows environment restoration can delete an empty GIT_CONFIG_VALUE_n
    # while leaving its COUNT/KEY behind. Local metadata commands need no such overrides.
    return {k:v for k,v in os.environ.items() if k!='GIT_CONFIG_COUNT'
            and not k.startswith(('GIT_CONFIG_KEY_','GIT_CONFIG_VALUE_'))}


def live(config, output, repeats, checkout, base):
    import httpx
    from fastapi.testclient import TestClient
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    source=checkout/'services/extractor'
    sys.path.insert(0,str(source))
    env={'JWT_SECRET':'lab6-synthetic-'+uuid.uuid4().hex+uuid.uuid4().hex,
         'EXTRACTOR_API_TOKENS':'{}','EXTRACTOR_DEMO_TOKEN':'',
         'OTEL_EXPORTER_OTLP_TRACES_ENDPOINT':'','AI_EXTRACTION_VERSION':'lab5-guarded',
         'LLM_MODEL':config['model'],'LLM_ECONOMY_MODEL':config['economy_model']}
    with patch.dict(os.environ,env):
        spec=importlib.util.spec_from_file_location('lab6_release_extractor',source/'main.py')
        delivery=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(delivery)
        assert Path(sys.modules['llm_logic'].__file__).resolve().parent==source.resolve()
        delivery.OLLAMA_URL=base.rstrip('/')
        export=InMemorySpanExporter()
        sys.modules['telemetry'].provider.add_span_processor(SimpleSpanProcessor(export))
        token=delivery.create_access_token(str(uuid.UUID(int=606)),'demo@example.invalid')
        outbound=[]
        fault={'mode':None}
        original=httpx.AsyncClient

        async def broken(request):
            error=httpx.ReadTimeout if fault['mode']=='read_timeout' else httpx.ConnectError
            raise error('Synthetic demo fault; no model response',request=request)

        class RecordedClient(original):
            def __init__(self,*args,**kwargs):
                if fault['mode']:
                    kwargs['transport']=httpx.MockTransport(broken)
                super().__init__(*args,**kwargs)

            async def post(self,url,**kwargs):
                body=kwargs.get('json',{})
                entry={'model':body.get('model'),'payload_sha256':digest(body)}
                outbound.append(entry)
                try:
                    response=await super().post(url,**kwargs)
                    try:
                        entry['envelope']=response.json()
                    except ValueError:
                        entry['envelope']=None
                    return response
                except Exception as exc:
                    entry['error_type']=type(exc).__name__
                    raise

        namespace=SimpleNamespace(**{k:v for k,v in vars(httpx).items() if not k.startswith('__')})
        namespace.AsyncClient=RecordedClient
        frozen=datetime.fromisoformat(config['reference_date']+'T12:00:00+03:00')
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):
                return frozen.astimezone(tz) if tz else frozen.replace(tzinfo=None)
        class Day(date):
            @classmethod
            def today(cls):
                return date.fromisoformat(config['reference_date'])

        def measure(client,case,repeat,scenario):
            start_calls=len(outbound)
            start_spans=len(export.get_finished_spans())
            begin=time.perf_counter()
            response=client.post('/extract',json={'raw_text':case['text']},
                                 headers={'Authorization':'Bearer '+token})
            elapsed=(time.perf_counter()-begin)*1000
            body=response.json()
            calls=outbound[start_calls:]
            model_spans=[s for s in export.get_finished_spans()[start_spans:] if s.name=='ollama.chat']
            known=bool(calls) and all(all(type(c.get('envelope',{}).get(k)) is int
                for k in ('prompt_eval_count','eval_count')) for c in calls if c.get('envelope') is not None)
            known=known and all(c.get('envelope') is not None for c in calls)
            counts={k:sum(c['envelope'][field] for c in calls) if known else (0 if not calls else None)
                    for k,field in [('input_tokens','prompt_eval_count'),('output_tokens','eval_count')]}
            row=dict(case_id=case['id'],repeat=repeat,scenario=scenario,status=response.status_code,
                source=response.headers.get('X-Extraction-Source'),tier=response.headers.get('X-Model-Tier'),
                trace_id=response.headers.get('X-Trace-ID'),retry_after=response.headers.get('Retry-After'),
                response=body,checks=check(case,body),latency_ms=elapsed,
                model_attempts=len(calls),usage_complete=known or not calls,**counts,calls=calls,
                model_spans=[dict(trace_id=f'{s.context.trace_id:032x}',status=s.status.status_code.name,
                                  attributes=dict(s.attributes)) for s in model_spans])
            print(scenario,case['id'],repeat,response.status_code,row['source'],round(elapsed),'ms',flush=True)
            return row

        rows=[]
        with patch.object(delivery,'ensure_schema'),patch.object(delivery,'httpx',namespace), \
             patch.object(delivery,'datetime',Clock),patch.object(delivery,'date',Day),TestClient(delivery.app) as client:
            delivery.budget=delivery.DailyBudget((1000,10000000),(1000,10000000))
            with (output/'requests.jsonl').open('w',encoding='utf-8') as stream:
                for case in config['cases']:
                    for repeat in range(repeats):
                        row=measure(client,case,repeat,'standard')
                        stream.write(json.dumps(row,ensure_ascii=False)+'\n');stream.flush()
                        rows.append(row)
            summaries=summarize(config,rows)
            selected=[s['id'] for s in summaries if s['eligible']][:4]
            if not selected:
                raise ValueError('No eligible live demo case; responses preserved')
            sample=next(c for c in config['cases'] if c['id']==selected[0])
            delivery.budget=delivery.DailyBudget((1,100000),(1,100000))
            fallback=[measure(client,sample,0,'quota_standard'),measure(client,sample,0,'quota_economy'),
                      measure(client,sample,0,'quota_rejected')]
            for mode in ('connect_error','read_timeout'):
                delivery.budget=delivery.DailyBudget((100,1000000),(100,1000000))
                fault['mode']=mode
                fallback.append(measure(client,sample,0,mode))
            fault['mode']=None
        save(output/'fallback.json',fallback)
        snapshot=seal(dict(release_sha=config['release_sha'],reference_date=config['reference_date'],
            model=config['model'],model_digest=config['model_digest'],cases_sha256=digest(config),
            recorded_at=datetime.now().astimezone().isoformat(),records={
                key:next(r for r in rows if r['case_id']==key) for key in selected}))
        save(output/'snapshots.json',snapshot)
        replay_rows=[]
        for key in selected:
            begin=time.perf_counter(); result=replay(snapshot,config,key)
            replay_rows.append(dict(case_id=key,latency_ms=(time.perf_counter()-begin)*1000,**result))
        save(output/'replay.json',replay_rows)
        save(output/'summary.json',dict(cases=summaries,selected=selected))
        names=['case_id','repeat','scenario','status','source','tier','latency_ms','input_tokens','output_tokens','usage_complete']
        with (output/'usage.csv').open('w',encoding='utf-8',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=names,extrasaction='ignore');writer.writeheader();writer.writerows(rows+fallback)
        assert fallback[0]['tier']=='standard' and fallback[1]['tier']=='economy'
        assert any(c['model']==config['economy_model'] for c in fallback[1]['calls'])
        assert fallback[2]['status']==429 and fallback[2]['model_attempts']==0
        assert all(r['source']=='regex' and r['status']==200 for r in fallback[3:])
        if len(selected)<3:
            raise ValueError('Fewer than three stable correct cases; do not claim readiness')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    run=sub.add_parser('run')
    run.add_argument('--repeats',type=int,default=3)
    run.add_argument('--output',type=Path,default=ROOT/'docs/demo/artifacts'/datetime.now().strftime('rehearsal-%Y%m%d-%H%M%S'))
    run.add_argument('--ollama-url',default='http://127.0.0.1:11434')
    run.add_argument('--render',action='store_true')
    play=sub.add_parser('replay')
    play.add_argument('case_id')
    play.add_argument('--artifacts',type=Path,default=ROOT/'docs/demo/artifacts/lab6')
    args=p.parse_args()
    config=json.loads(CASES.read_text(encoding='utf-8'))
    if args.command=='replay':
        result=replay(json.loads((args.artifacts/'snapshots.json').read_text(encoding='utf-8')),config,args.case_id)
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    if args.repeats<3:
        p.error('At least three live repeats are required')
    output=args.output.resolve()
    if output.exists() and any(output.iterdir()):
        p.error('Output exists; preserve evidence and choose a new output directory')
    commit=git('rev-parse',f"refs/tags/{config['release_tag']}^{{commit}}")
    if commit!=config['release_sha']:
        raise ValueError('Release tag moved; refusing measurement')
    import httpx
    with httpx.Client(base_url=args.ollama_url,trust_env=False,timeout=10) as http:
        runtime=http.get('/api/version').json()
        models=http.get('/api/tags').json()['models']
    if not any(m['name']==config['model'] and m['digest']==config['model_digest'] for m in models):
        raise ValueError('Standard model weights mismatch')
    if not any(m['name']==config['economy_model'] for m in models):
        raise ValueError('Pull economy model before running')
    output.mkdir(parents=True,exist_ok=True)
    save(output/'cases.json',config)
    metadata=dict(release_tag=config['release_tag'],release_sha=commit,reference_date=config['reference_date'],
        repeats=args.repeats,config_sha256=digest(config),driver_revision=git('rev-parse','HEAD'),
        driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),models=models,runtime=runtime,
        started_at=datetime.now().astimezone().isoformat(),host=platform.platform(),logical_cpus=os.cpu_count(),
        scope='Actual release /extract over in-process ASGI; real JWT and Ollama; synthetic expert; DB startup suppressed',
        clock='Fixed Moscow reference date for reproducible calendar cases; duration clock unchanged',
        failure_injection='ConnectError and ReadTimeout injected at HTTP transport, not real elapsed 150s timeout',
        rag=False,source_hashes={})
    save(output/'run.json',metadata)
    with tempfile.TemporaryDirectory(prefix='sova-lab6-') as temp:
        temp_root=Path(temp).resolve(); checkout=(temp_root/'release').resolve()
        assert checkout.parent==temp_root
        subprocess.run(['git','worktree','add','--detach',str(checkout),commit],cwd=ROOT,check=True,env=git_environment())
        try:
            metadata['source_hashes']={str(path.relative_to(checkout)):hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (checkout/'services/extractor').glob('*.py')}
            save(output/'run.json',metadata)
            live(config,output,args.repeats,checkout,args.ollama_url)
        finally:
            assert checkout.parent==temp_root and checkout.name=='release'
            subprocess.run(['git','worktree','remove','--force',str(checkout)],cwd=ROOT,check=True,env=git_environment())
    metadata['completed_at']=datetime.now().astimezone().isoformat();save(output/'run.json',metadata)
    if args.render:
        from .report import generate
        generate(output,execute=True)


if __name__=='__main__':
    main()
