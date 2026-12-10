"""A release receipt must not be generated from unfinished CI or another SHA."""
import json
import sys
import pytest
from tests.evals import accept_release


@pytest.mark.parametrize('status,conclusion', [('in_progress', None), ('completed','failure')])
def test_red_or_unfinished_release_is_rejected(monkeypatch, tmp_path, status, conclusion):
    check = dict(id=1,name='Release Quality Gate',status=status,conclusion=conclusion)
    monkeypatch.setattr(sys, 'argv', ['receipt','--tag','v-test','--repo','owner/repo','--results',str(tmp_path)])
    def output(command, **kwargs):
        return 'a'*40 if command[0] == 'git' else json.dumps([{'check_runs':[check]}])
    monkeypatch.setattr(accept_release.subprocess,'check_output',output)
    with pytest.raises(SystemExit,match='not green'):
        accept_release.main()


def test_green_check_with_wrong_artifact_sha_is_rejected(monkeypatch, tmp_path):
    check = dict(id=1,name='Release Quality Gate',status='completed',conclusion='success')
    for filename, data in {
        'release.json': dict(tag='v-test',commit='b'*40,exit_code=0),
        'metrics.json': dict(gate_errors=[]),
        'run.json': dict(revision='b'*40,records=55),
    }.items():
        (tmp_path/filename).write_text(json.dumps(data),encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['receipt','--tag','v-test','--repo','owner/repo','--results',str(tmp_path)])
    monkeypatch.setattr(accept_release.subprocess,'check_output',lambda command,**kw:
        'a'*40 if command[0]=='git' else json.dumps([{'check_runs':[check]}]))
    with pytest.raises(SystemExit,match='provenance'):
        accept_release.main()
