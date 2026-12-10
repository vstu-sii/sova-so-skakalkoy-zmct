import pytest
from ml.models.baseline import normalize_unknown_fields


@pytest.mark.parametrize('value', ['место как обычно', 'та же', 'NULL', 'не указано'])
def test_unknown_placeholders_are_not_facts(value):
    event = {'venue': value, 'price': 0}
    assert normalize_unknown_fields(event) == {'venue': None, 'price': 0}
    assert event['venue'] == value


def test_real_venue_is_preserved():
    event = {'venue': 'Кафе «Как обычно», Мира 5', 'title': 'Без изменений'}
    assert normalize_unknown_fields(event) == event
