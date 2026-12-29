"""Publication transport faults. JWT is real; database and VK are test doubles."""
import copy
import importlib.util
import sys
import time
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parents[1]
OWNER, OTHER, EVENT, REQUEST = [str(uuid.UUID(int=n)) for n in (701, 702, 801, 901)]
SECRET = 'vk-recovery-synthetic-test-secret-not-production'


class Database:
    def __init__(self):
        self.rows, self.committed = {}, {}
        self.fail_final_commit = False

    def execute(self, sql, params):
        sql = ' '.join(str(sql).split())
        result = Mock()
        value = None
        if sql.startswith('SELECT expert_id'):
            value = {'expert_id': OWNER}
        elif sql.startswith('SELECT id, status'):
            value = self.rows.get(params['id'])
        elif sql.startswith('SELECT e.id'):
            value = dict(id=EVENT, title='Лекция', date=None, price_amount=1500,
                         description='Практическое занятие', vk_group_id='123', vk_access_token='synthetic-provider-token')
        elif sql.startswith('INSERT INTO publications'):
            self.rows[params['id']] = dict(id=params['id'], status='processing', external_url=None, published_at=None)
        elif sql.startswith('UPDATE publications'):
            self.rows[params['id']].update(status=params['status'], external_url=params['url'], published_at=params['at'])
        result.mappings.return_value.first.return_value = value
        return result

    def commit(self):
        if self.fail_final_commit and any(row['status']=='published' for row in self.rows.values()):
            raise SQLAlchemyError('synthetic database outage after external effect')
        self.committed = copy.deepcopy(self.rows)

    def rollback(self):
        self.rows = copy.deepcopy(self.committed)


@pytest.fixture
def api(monkeypatch):
    folder = ROOT/'services/vk-publisher'
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location('vk_delivery_recovery', folder/'main.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(folder))
    monkeypatch.setenv('JWT_SECRET', SECRET)
    monkeypatch.setenv('VK_DRY_RUN', '0')
    db = Database()
    module.app.dependency_overrides[module.get_db] = lambda: db
    llm = AsyncMock(return_value='Полезное практическое занятие для начинающих специалистов.')
    send = Mock(return_value='https://vk.com/wall-123_456')
    module.original_send = module.publish_to_vk_api
    monkeypatch.setattr(module, '_generate_description_with_llm', llm)
    monkeypatch.setattr(module, 'publish_to_vk_api', send)
    headers = {'Authorization': 'Bearer '+jwt.encode({'sub': OWNER, 'exp': int(time.time())+600}, SECRET, algorithm='HS256')}
    with TestClient(module.app, headers=headers) as client:
        yield module, client, db, llm, send


def body():
    return {'event_id': EVENT, 'approved': True, 'request_id': REQUEST}


def test_same_operation_never_reposts_and_status_recovers_lost_response(api):
    _, client, _, llm, send = api
    first = client.post('/publish', json=body())
    assert first.status_code == 200 and first.json()['status'] == 'published'
    assert '1500' in first.json()['post_text']
    second = client.post('/publish', json=body())
    assert second.status_code == 200
    state = client.get(f'/publications/{EVENT}/{REQUEST}')
    assert state.json()['external_url'] == 'https://vk.com/wall-123_456'
    assert state.headers['Cache-Control'] == 'no-store'
    send.assert_called_once()
    llm.assert_awaited_once()


def test_processing_retry_returns_pending_without_another_generation(api):
    module, client, db, llm, send = api
    id = str(module.operation_id(uuid.UUID(EVENT), uuid.UUID(REQUEST)))
    db.rows[id] = dict(id=id, status='processing', external_url=None, published_at=None)
    assert client.post('/publish', json=body()).status_code == 202
    llm.assert_not_called()
    send.assert_not_called()


def test_known_publication_is_not_false_failure_when_database_write_fails(api):
    _, client, db, _, send = api
    db.fail_final_commit = True
    result = client.post('/publish', json=body())
    assert result.status_code == 200
    assert result.json()['status'] == 'published' and result.json()['persisted'] is False
    assert result.json()['external_url'] == 'https://vk.com/wall-123_456'
    send.assert_called_once()


def test_ambiguous_provider_timeout_is_not_retried(api):
    _, client, _, _, send = api
    send.side_effect = httpx.ReadTimeout('synthetic lost provider response')
    assert client.post('/publish', json=body()).status_code == 409
    assert client.get(f'/publications/{EVENT}/{REQUEST}').json()['status'] == 'unknown'
    assert client.post('/publish', json=body()).status_code == 409
    send.assert_called_once()


def test_status_is_private_to_event_owner(api):
    _, client, _, _, _ = api
    client.post('/publish', json=body())
    forged_owner = jwt.encode({'sub': OTHER, 'exp': int(time.time())+600}, SECRET, algorithm='HS256')
    assert client.get(f'/publications/{EVENT}/{REQUEST}', headers={'Authorization': 'Bearer '+forged_owner}).status_code == 404


def test_provider_wall_post_has_no_blind_transport_retry(api, monkeypatch):
    module, _, _, _, _ = api
    post = Mock(side_effect=httpx.ReadTimeout('synthetic timeout'))
    monkeypatch.setattr(httpx, 'post', post)
    with pytest.raises(httpx.ReadTimeout):
        module.original_send('123', 'synthetic', 'test')
    post.assert_called_once()


def test_explicit_vk_rejection_is_a_failure_not_unknown_success(api):
    module, client, _, _, send = api
    send.side_effect = module.VKRejected('synthetic permission denial')
    assert client.post('/publish', json=body()).status_code == 502
    assert client.get(f'/publications/{EVENT}/{REQUEST}').json()['status'] == 'failed'
