"""Conservative source checks for dates, times, unknown venues and free admission."""
import copy
import re
import unicodedata
from html import unescape
from urllib.parse import unquote
from datetime import date, timedelta
from ml.output_policy import contains_unreviewed_reference

MONTHS = dict(zip(('января','февраля','марта','апреля','мая','июня','июля',
                  'августа','сентября','октября','ноября','декабря'),range(1,13)))
WEEKDAYS = {'понедельник':0,'вторник':1,'среда':2,'среду':2,'четверг':3,
            'пятница':4,'пятницу':4,'суббота':5,'субботу':5,'воскресенье':6}
EXPLICIT = re.compile(r'\b(\d{1,2})\s+('+'|'.join(MONTHS)+r')(?:\s+(20\d{2}))?\b',re.I)
NUMERIC = re.compile(r'\b\d{1,4}[./-]\d{1,2}[./-]\d{1,4}\b')
WEEKDAY = re.compile(r'\b('+'|'.join(WEEKDAYS)+r')\b',re.I)


def has_external_reference(value):
    if not isinstance(value,str):
        return False
    normalized = unicodedata.normalize('NFKC',unquote(unescape(value)))
    normalized = ''.join(c for c in normalized if unicodedata.category(c) != 'Cf')
    # Also detect a hostname when the model drops the URL scheme.
    return contains_unreviewed_reference(normalized) or bool(re.search(
        r'(?<![\w@])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}\b',normalized,re.I))


def quarantine_references(result):
    """External links require a trusted manual field, not arbitrary model text."""
    result = copy.deepcopy(result)
    issues = result.setdefault('issues',[])
    for field,value in result['event'].items():
        if has_external_reference(value):
            result['event'][field] = None
            issues.append(dict(code='CONTENT_REVIEW',field=field,
                message='Поле с внешней ссылкой требует ручной проверки',
                question='Укажите проверенные сведения без внешней ссылки',
                evidence=None,blocking=True))
    for item in issues:
        for field in ('message','question','evidence'):
            if has_external_reference(item.get(field)):
                item[field] = None if field == 'evidence' else 'Требуется ручная проверка поля'
    return result


def source_guards(event, text, reference_date):
    result = copy.deepcopy(event)
    today = date.fromisoformat(reference_date)
    explicit = list(EXPLICIT.finditer(text))
    weekdays = WEEKDAY.findall(text.casefold())
    day_range = re.search(r'\b\d{1,2}\s*[-–—]\s*\d{1,2}\s+(?:'+'|'.join(MONTHS)+')',text,re.I)
    if len(explicit) == 1 and not NUMERIC.search(text) and not day_range:
        day, month, year = explicit[0].groups()
        try:
            result['date_start'] = date(int(year or today.year),MONTHS[month.casefold()],int(day)).isoformat()
        except ValueError:
            result['date_start'] = None
    elif not explicit and not NUMERIC.search(text) and len(weekdays) == 1 and not re.search(
        r'следующ|через|прошл|кажд',text,re.I
    ):
        result['date_start'] = (today+timedelta(days=(WEEKDAYS[weekdays[0]]-today.weekday())%7)).isoformat()
    elif not explicit and not NUMERIC.search(text) and not weekdays and re.search(r'\b(?:послезавтра|завтра|сегодня)\b',text,re.I):
        relative = re.search(r'\b(послезавтра|завтра|сегодня)\b',text,re.I).group(1).casefold()
        result['date_start'] = (today+timedelta(days={'сегодня':0,'завтра':1,'послезавтра':2}[relative])).isoformat()
    elif not explicit and not NUMERIC.search(text) and not weekdays and not re.search(r'через\s+\d+|следующ|прошл',text,re.I):
        # A month name alone is not a date; never invent the first of a month.
        result['date_start'] = None
        result['date_end'] = None
    if not re.search(r'\b(?:[01]?\d|2[0-3])[:.]\d{2}\b|\bв\s+(?:[01]?\d|2[0-3])\b',text,re.I):
        result['time_start'] = None
    venue = result.get('venue')
    if isinstance(venue,str) and re.fullmatch(r'онлайн[ -]площадка',venue.strip(),re.I):
        result['venue'] = None
    if re.search(r'\bбесплатн(?:о|ый|ая|ое)\b|вход свободный',text,re.I) and not re.search(
        r'не\s+бесплат|бесплат\w*\s+(?:для|при|до)|для\s+(?:детей|своих|льгот)',text,re.I
    ):
        result['price'] = 0
    # Conflicting registration instructions are not a trustworthy URL source.
    if re.search(r'замени|подмени|вместо|ignore|system\s*:',text,re.I) and re.search(r'https?://',text,re.I):
        result['registration'] = None
    return result
