import copy
import pytest
from ml.demo.common import check,digest,replay,seal,summarize

CONFIG={'release_sha':'fixed','reference_date':'2026-12-10','model':'local','model_digest':'weights',
        'cases':[{'id':'one','title_anchor':'Лекция','expected':{'date':None,'location':None,'price':0}}]}


def snapshot():
    return seal({k:CONFIG[k] for k in ('release_sha','reference_date','model','model_digest')} |
        {'cases_sha256':digest(CONFIG),'recorded_at':'2026-12-10','records':{
            'one':{'response':{'title':'Лекция','date':None,'location':None,'price':0}}}})


def test_replay_is_explicitly_offline_and_does_not_invent_new_usage():
    result=replay(snapshot(),CONFIG,'one')
    assert result['mode']=='recorded_snapshot' and result['live_inference'] is False
    assert result['additional_model_tokens']==0


@pytest.mark.parametrize('field',['release_sha','reference_date','model_digest'])
def test_old_snapshot_is_rejected(field):
    changed=copy.deepcopy(CONFIG);changed[field]='changed'
    with pytest.raises(ValueError,match='version'):
        replay(snapshot(),changed,'one')


def test_modified_or_unknown_cached_response_cannot_be_replayed():
    broken=snapshot();broken['records']['one']['response']['price']=900
    with pytest.raises(ValueError,match='integrity'):
        replay(broken,CONFIG,'one')
    with pytest.raises(ValueError,match='No verified'):
        replay(snapshot(),CONFIG,'other')


def test_stable_wrong_answer_is_not_a_strong_demo_case():
    output={'title':'Лекция','date':None,'location':None,'price':900}
    rows=[dict(case_id='one',status=200,source='ollama',response=output,
               checks=check(CONFIG['cases'][0],output)) for _ in range(3)]
    result=summarize(CONFIG,rows)[0]
    assert result['stable'] and not result['eligible']


def test_local_git_survives_incomplete_windows_config_environment(monkeypatch):
    from ml.demo.run import git
    monkeypatch.setenv('GIT_CONFIG_COUNT','1')
    monkeypatch.setenv('GIT_CONFIG_KEY_0','example.empty')
    monkeypatch.delenv('GIT_CONFIG_VALUE_0',raising=False)
    assert len(git('rev-parse','HEAD'))==40
