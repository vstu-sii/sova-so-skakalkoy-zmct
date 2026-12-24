"""Owner API tests with a real SQLAlchemy database and real JWT validation."""
import importlib.util
import sys
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def extractor():
    folder = ROOT/'services/extractor'
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location('delivery_management_api', folder/'main.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.path.remove(str(folder))


@pytest.fixture
def api(extractor, monkeypatch, tmp_path):
    import auth
    from models.base import Base
    monkeypatch.setattr(auth, 'JWT_SECRET', 'delivery-management-synthetic-key-not-production')
    monkeypatch.setattr(extractor, 'ensure_schema', lambda: None)
    engine = create_engine('sqlite:///'+str(tmp_path/'management.sqlite'), connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine, tables=[extractor.Expert.__table__, extractor.Event.__table__,
                                            extractor.Subscriber.__table__, extractor.Publication.__table__])
    factory = sessionmaker(bind=engine)
    owner, other, event = (uuid.UUID('a0000000-0000-0000-0000-000000000301'),
                           uuid.UUID('b0000000-0000-0000-0000-000000000302'),
                           uuid.UUID('c0000000-0000-0000-0000-000000000401'))
    with factory() as db:
        db.add_all([extractor.Expert(id=owner, name='Владелец', email='owner@example.test'),
                    extractor.Expert(id=other, name='Другой', email='other@example.test')])
        db.add(extractor.Event(id=event, expert_id=owner, title='Старое название',
                              location_raw='Старый адрес', location_resolved='Устаревший адрес', status='published'))
        db.add_all([extractor.Subscriber(event_id=event, name=f'Участник {n}', email=f'user{n}@example.test') for n in range(3)])
        db.commit()
    def database():
        with factory() as db:
            yield db
    extractor.app.dependency_overrides[extractor.get_db] = database
    headers = {'Authorization': 'Bearer '+auth.create_access_token(str(owner), 'owner@example.test')}
    other_headers = {'Authorization': 'Bearer '+auth.create_access_token(str(other), 'other@example.test')}
    try:
        with TestClient(extractor.app) as client:
            yield client, headers, other_headers, str(event), factory, extractor
    finally:
        extractor.app.dependency_overrides.clear()
        engine.dispose()


def test_edit_persists_and_public_page_reads_updated_fields(api):
    client, headers, _, event, factory, module = api
    response = client.put('/events/'+event, headers=headers, json={
        'title': 'Новое название', 'date': '2027-02-10T18:30:00', 'location': 'Новый адрес',
        'description': 'Новое описание', 'price': 550, 'is_online': False})
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'published'
    assert response.json()['subscribers_count'] == 3
    public = client.get('/events/'+event).json()
    assert public['title'] == 'Новое название' and public['location'] == 'Новый адрес'
    assert public['price'] == 550 and public['date'] == '2027-02-10T18:30:00'
    with factory() as db:
        assert db.get(module.Event, uuid.UUID(event)).location_resolved is None


@pytest.mark.parametrize('auth_kind,code', [('missing', 401), ('other', 404)])
def test_edit_and_participants_require_owner(api, auth_kind, code):
    client, _, other, event, _, _ = api
    headers = other if auth_kind == 'other' else {}
    assert client.put('/events/'+event, headers=headers, json={'title': 'Нельзя'}).status_code == code
    response = client.get('/events/'+event+'/subscribers', headers=headers)
    assert response.status_code == code
    assert 'user0@example.test' not in response.text


def test_participants_are_paginated_private_and_not_in_public_response(api):
    client, headers, _, event, _, _ = api
    response = client.get('/events/'+event+'/subscribers?limit=2', headers=headers)
    assert response.status_code == 200
    assert response.headers['Cache-Control'] == 'no-store'
    page = response.json()
    assert page['total'] == 3 and len(page['participants']) == 2
    assert all(row['name'] and row['email'] for row in page['participants'])
    second = client.get('/events/'+event+'/subscribers?limit=2&offset=2', headers=headers).json()
    assert len(second['participants']) == 1
    assert not {p['email'] for p in page['participants']} & {p['email'] for p in second['participants']}
    assert 'example.test' not in client.get('/events/'+event).text


@pytest.mark.parametrize('payload', [{'title': ' '}, {'title': 'Имя', 'date': 'invalid'}, {'title': 'Имя', 'price': -1}])
def test_invalid_edit_is_rejected_without_changing_title(api, payload):
    client, headers, _, event, _, _ = api
    assert client.put('/events/'+event, headers=headers, json=payload).status_code == 422
    assert client.get('/events/'+event).json()['title'] == 'Старое название'


@pytest.mark.parametrize('query', ['limit=101', 'limit=0', 'offset=-1'])
def test_report_limits(api, query):
    client, headers, _, event, _, _ = api
    assert client.get('/events/'+event+'/subscribers?'+query, headers=headers).status_code == 422
