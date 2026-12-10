import hashlib
import json
import pytest
from tests.evals.release_pack import verify_shard


@pytest.mark.parametrize('bad', ['revision','dataset_sha256','baseline_source_sha256','records'])
def test_other_tag_or_input_cannot_be_accepted_as_release(bad):
    rows = [{'id':'unseen','input':{'text':'Seminar'}}]
    data = ''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode()
    meta = dict(revision='a'*40,model='qwen2.5:3b',provider='ollama',repeats=1,
        split='all',records=1,dataset_sha256=hashlib.sha256(data).hexdigest(),
        baseline_source_sha256='baseline',extraction_guards_sha256='guards')
    verify_shard(meta,'a'*40,rows,'baseline','guards')
    meta[bad] = 'wrong'
    with pytest.raises(ValueError,match=bad):
        verify_shard(meta,'a'*40,rows,'baseline','guards')
