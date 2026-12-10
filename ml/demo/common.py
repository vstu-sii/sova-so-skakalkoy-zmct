"""Shared checks: curated demo correctness is distinct from full golden M3."""
import copy
import hashlib
import json
import re


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def venue(value):
    if value is None:
        return None
    text = re.sub(r'^онлайн\s+(?:в\s+)?','',value.casefold().strip())
    text = re.sub(r'\bулица\b|\bул\.?(?=\s|$)','',text)
    text = re.sub(r'\b(?:д|дом)\.?\s*(?=\d)','',text)
    return ' '.join(re.sub(r'[^\w\s]',' ',text).split())


def check(case, output):
    # Only spelling/punctuation/"онлайн в" are normalized. Missing facts fail.
    expected=case['expected']
    return dict(title=case['title_anchor'].casefold() in str(output.get('title','')).casefold(),
        date=output.get('date')==expected['date'],
        location=venue(output.get('location'))==venue(expected['location']),
        price=output.get('price')==expected['price'])


def summarize(config, rows):
    result=[]
    for case in config['cases']:
        group=[r for r in rows if r['case_id']==case['id']]
        stable=len(group)>=3 and len({canonical(r['response']) for r in group})==1
        correct=bool(group) and all(r['status']==200 and r['source']=='ollama' and all(r['checks'].values()) for r in group)
        result.append(dict(id=case['id'],repeats=len(group),stable=stable,correct=correct,
            limitation=case.get('limitation',False),eligible=stable and correct and not case.get('limitation',False)))
    return result


def seal(snapshot):
    value=copy.deepcopy(snapshot)
    value.pop('integrity_sha256',None)
    return value | {'integrity_sha256':digest(value)}


def replay(snapshot, config, case_id):
    if snapshot.get('integrity_sha256') != seal(snapshot)['integrity_sha256']:
        raise ValueError('Snapshot integrity mismatch')
    for key in ('release_sha','reference_date','model','model_digest'):
        if snapshot.get(key) != config[key]:
            raise ValueError('Snapshot version mismatch: '+key)
    if snapshot.get('cases_sha256') != digest(config):
        raise ValueError('Snapshot input/configuration changed')
    if case_id not in snapshot['records']:
        raise ValueError('No verified snapshot for this case')
    return dict(mode='recorded_snapshot',live_inference=False,release_sha=config['release_sha'],
        reference_date=config['reference_date'],recorded_at=snapshot['recorded_at'],
        response=snapshot['records'][case_id]['response'],additional_model_tokens=0,
        warning='Записанный ответ. Это не живой вызов и не разрешение публикации.')
