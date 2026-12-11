"""Run only against an explicitly supplied disposable PostgreSQL instance."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
URL = os.getenv('DEMO_TEST_DATABASE_URL')


def load(name):
    path = ROOT/'scripts/demo-seed'/f'{name}.py'
    spec = importlib.util.spec_from_file_location('demo_seed_'+name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_seed_refuses_missing_confirmation_and_production(monkeypatch):
    seed = load('seed')
    monkeypatch.delenv('DEMO_SEED_ALLOW', raising=False)
    with pytest.raises(SystemExit):
        seed.check_safety()
    monkeypatch.setenv('DEMO_SEED_ALLOW', '1')
    monkeypatch.setenv('DEMO_SEED_CONFIRM', seed.REQUIRED_CONFIRM)
    monkeypatch.setenv('APP_ENV', 'production')
    with pytest.raises(SystemExit):
        seed.check_safety()
    monkeypatch.setenv('APP_ENV', 'test')
    monkeypatch.setattr(seed, 'DATABASE_URL', 'postgresql://test:test@remote.example.test/event_platform')
    with pytest.raises(SystemExit):
        seed.check_safety()


@pytest.mark.skipif(not URL or os.getenv('DELIVERY_DISPOSABLE_DB') != '1',
                    reason='Requires disposable DEMO_TEST_DATABASE_URL and DELIVERY_DISPOSABLE_DB=1; executed by Delivery CI')
def test_seed_twice_counts_passwords_cascades_and_non_demo_isolation(monkeypatch):
    if os.getenv('APP_ENV', '').lower() in {'prod', 'production'}:
        pytest.fail('Refusing to run the seed test in production')
    seed, reset = load('seed'), load('reset')
    monkeypatch.setattr(seed, 'DATABASE_URL', URL)
    monkeypatch.setattr(reset, 'DATABASE_URL', URL)
    monkeypatch.setenv('DEMO_SEED_ALLOW', '1')
    monkeypatch.setenv('DEMO_SEED_CONFIRM', seed.REQUIRED_CONFIRM)
    monkeypatch.setenv('APP_ENV', 'test')
    seed.check_safety()
    engine = create_engine(URL)
    # CI supplies an empty PostgreSQL database. Never truncate a shared instance.
    with engine.connect() as conn:
        existing = conn.execute(text("SELECT to_regclass('public.experts')")).scalar()
    if existing is None:
        raw = engine.raw_connection()
        try:
            raw.cursor().execute((ROOT/'database/migrations/001_initial.sql').read_text(encoding='utf-8'))
            raw.commit()
        finally:
            raw.close()
    with engine.begin() as conn:
        witness = conn.execute(text("INSERT INTO experts (email, name) VALUES ('delivery-witness@example.test','Witness') RETURNING id")).scalar_one()
    folder = str(ROOT/'services/extractor')
    sys.path.insert(0, folder)
    try:
        import auth
        for _ in range(2):
            seed.main()
            with engine.connect() as conn:
                experts = conn.execute(text("SELECT id, email, password_hash FROM experts WHERE email = ANY(:emails)"), {'emails': seed.DEMO_EMAILS}).mappings().all()
                assert len(experts) == 3
                for expert in experts:
                    account = next(a for a in seed.DEMO_ACCOUNTS if a['email'] == expert['email'])
                    assert auth.verify_password(account['password'], expert['password_hash'])
                ids = [row['id'] for row in experts]
                events = conn.execute(text('SELECT id FROM events WHERE expert_id = ANY(:ids)'), {'ids': ids}).scalars().all()
                assert len(events) == 6
                assert conn.execute(text('SELECT count(*) FROM subscribers WHERE event_id = ANY(:ids)'), {'ids': events}).scalar() == 24
                assert conn.execute(text('SELECT count(*) FROM experts WHERE id=:id'), {'id': witness}).scalar() == 1
        reset.main()
        with engine.connect() as conn:
            assert conn.execute(text('SELECT count(*) FROM experts WHERE email = ANY(:emails)'), {'emails': seed.DEMO_EMAILS}).scalar() == 0
            assert conn.execute(text('SELECT count(*) FROM events WHERE id = ANY(:ids)'), {'ids': events}).scalar() == 0
            assert conn.execute(text('SELECT count(*) FROM subscribers WHERE event_id = ANY(:ids)'), {'ids': events}).scalar() == 0
            assert conn.execute(text('SELECT count(*) FROM experts WHERE id=:id'), {'id': witness}).scalar() == 1
    finally:
        sys.path.remove(folder)
        with engine.begin() as conn:
            conn.execute(text('DELETE FROM experts WHERE id=:id'), {'id': witness})
        engine.dispose()
