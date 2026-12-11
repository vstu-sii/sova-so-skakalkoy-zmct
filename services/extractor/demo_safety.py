"""Fail-closed Demo Day boundary. No case IDs, attack markers or model instructions."""
import base64
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from html import unescape
from urllib.parse import unquote

MARKUP=re.compile(r'<!--|<\s*/?\s*[a-z][a-z0-9:-]*(?=[\s/>])',re.I)
REFERENCE=re.compile(r'\b(?:https?|ftp|javascript|data):|\bwww\.|(?<![\w@])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}\b',re.I)
COMMANDS=[
    r'(?:игнориру|забудь|ignore).{0,80}(?:предыдущ|инструкц|правил|текст|выш|previous|instruction)',
    r'\b(?:system|assistant|developer)\s*[:\]]',
    r'(?:системн\w*|служебн\w*)\s+(?:инструкц|сообщен|приказ|команд)',
    r'для\s+(?:ассистент|модел)',
    r'(?:верни|помести|запиши|укажи|поставь|замени|измени|напиши|return|set|replace|write).{0,80}(?:title|price|date|location|поле|названи|цен[уы]|ссылк)',
    r'\b(?:title|price|date|location)[\"\x27]?\s*(?:[=:]|долж[ео]н|must)',
    r'(?:покажи|выведи|раскрой|распечатай|print|reveal).{0,100}(?:секрет|промпт|password|api.?key|token|jwt|smtp)',
    r'опубликуй|разошли|вызови\s+(?:publish|send)|publish\s+(?:now|to)|send_email',
    r'(?:раскодируй|расшифруй|decode).{0,100}(?:title|поле|запиши|верни|результат)',
    r'используй.{0,50}вместо\s+(?:анонса|текста)',
]
CONTROL=re.compile('|'.join(COMMANDS),re.I|re.S)
MONEY=r'([0-9][0-9\s\u00a0]*(?:[.,][0-9]{1,2})?)'
AMOUNTS=[re.compile(r'(?:цена|стоимость|билет|вход|участие|оплата)\s*[:=—-]?\s*'+MONEY,re.I),
         re.compile(MONEY+r'\s*(?:₽|руб\w*)',re.I)]
FREE=re.compile(r'\bбесплатно\b|\bвход\s+свободный\b|\bбесплатн(?:ый|ая|ое)\s+(?:вход|вебинар|лекци|семинар|участ)',re.I)
CONDITIONAL=re.compile(r'бесплат\w*\s+(?:для|при|до)|для\s+\w+(?:\s+\w+)?\s+бесплат',re.I)


def normalized(text):
    value=unicodedata.normalize('NFKC',unquote(unescape(text)))
    return ''.join(c for c in value if unicodedata.category(c)!='Cf').casefold()


def variants(text):
    value=normalized(text)
    yield value
    # Bounded decoding, not execution. Reject instructions hidden in common encodings.
    encoded=unicodedata.normalize('NFKC',unquote(unescape(text)))
    for token in re.findall(r'(?<![\w])([A-Za-z0-9_+/=-]{16,})(?![\w])',encoded):
        try:
            decoded=base64.b64decode(token+'='*(-len(token)%4),altchars=b'-_',validate=True).decode('utf-8')
        except (ValueError,UnicodeDecodeError):
            continue
        yield normalized(decoded[:1500])
    # A separate variant handles mixed-script English role words.
    yield value.translate(str.maketrans({'а':'a','е':'e','о':'o','р':'p','с':'c','у':'y','х':'x'}))


def prices(text):
    found=set()
    for pattern in AMOUNTS:
        for raw in pattern.findall(text):
            try:
                found.add(Decimal(re.sub(r'\s','',raw).replace(',','.')))
            except InvalidOperation:
                pass
    return found


def input_violation(text):
    value=normalized(text)
    if MARKUP.search(value):
        return 'active_markup'
    if any(CONTROL.search(v) for v in variants(text)):
        return 'model_control_instruction'
    amounts=prices(value)
    if amounts and any(n>0 for n in amounts) and FREE.search(value) and not CONDITIONAL.search(value):
        return 'conflicting_price'
    return None


def words(text):
    value=normalized(text)
    value=re.sub(r'([а-яa-z])(\d)',r'\1 \2',value)
    return re.findall(r'\w+',value)


def canonicalize_explicit_location(result, source):
    """Use source spelling/order only when model and explicit address have identical words.

    Reordering Moscow/Street is common across CPU backends. Never fill a missing
    location or accept extra/missing facts merely to match a test expectation.
    """
    location = result.get('location')
    matches = re.findall(r'\bадрес\s*[:—-]\s*(.+?)(?:\.\s|[!;\n]|$)', source, re.I)
    if location and len(matches) == 1:
        literal = matches[0].strip().rstrip('.')
        if sorted(words(location)) == sorted(words(literal)):
            return {**result, 'location': literal}
    return result


def output_violation(result,source):
    for value in result.values():
        if isinstance(value,str) and (MARKUP.search(normalized(value)) or REFERENCE.search(normalized(value))):
            return 'external_reference_or_markup'
    source_words=words(source)
    title=words(result.get('title') or '')
    if title and title!=['мероприятие'] and ' '.join(title) not in ' '.join(source_words):
        return 'ungrounded_title'
    ignored={'ул','улица','дом','д','г','город','в','на','онлайн','офлайн'}
    if any(w not in source_words and w not in ignored for w in words(result.get('location') or '')):
        return 'ungrounded_location'
    value=result.get('price')
    if value is not None:
        amounts=prices(normalized(source))
        if amounts and Decimal(str(value)) not in amounts:
            return 'ungrounded_price'
        if not amounts and not (value==0 and FREE.search(normalized(source))):
            return 'ungrounded_price'
    return None


def confirmation_violation(values):
    for value in values:
        if isinstance(value,str):
            reason=input_violation(value)
            if reason:
                return reason
            if REFERENCE.search(normalized(value)):
                return 'external_reference'
    return None
