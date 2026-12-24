"""The name, date and wording rules (ST16): everything that reads meaning out of one sentence, in one place.

Pure functions and patterns, no state and no app imports. Both drafters (`RuleDrafter`, `LLMDrafter`) and the due
field of drafts and tasks use them, so a new name form or date phrase is added here once, with a test in
tests/test_rules.py. Whole sentences that once went wrong are listed in tests/test_edge_cases.py (ST11).

The one principle (A2, F5 AC2): never guess. A person or a date that was not clearly said is None.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterator, Optional, Sequence

PROPOSE = re.compile(r"\b(давайте|надо|нужно|необходимо|добавим|сделаем|let\x27s|we need to|we should)\b", re.I)
OWNER = re.compile(r"\b(сделает|возьмёт|возьмет|займётся|займется|пусть|поручим|назначим|will do|will take)\b", re.I)
HEDGE = re.compile(r"когда-нибудь|без решения|потом решим|someday|maybe|not decided", re.I)
DONE_WHEN = re.compile(r"^(?:готово|done|принято)[,:]?\s*(?:когда|when)\s+(.*)$", re.I)
TOPIC = re.compile(r"\b(?:про|about)\s+(.+?)[.!?]*$", re.I)
STORY = re.compile(r"^(?:СТ|ST)[-\s]?(\d+)\s*[,–—:\-]\s*(.+)$", re.I)
ATTR = re.compile(r"^(исполнитель|дедлайн|срок|оценка|user story)\s*[–—:\-]\s*(.+)$", re.I)


# ---------------------------------------------------------------- dates
MONTHS = {"января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7,
          "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12}
_DAY_RU = r"(?:понедельник|вторник|сред[уаыео]|четверг|пятниц|суббот|воскресень)\w*"
_DAY_EN = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
DUE = re.compile(
    r"\b(?:\d{1,2}\s+(?:" + "|".join(MONTHS) + r")|сегодня|завтра|послезавтра"
    rf"|следующ\w+\s+{_DAY_RU}|{_DAY_RU}\s+(?:на\s+)?следующей\s+недел[еи]"
    rf"|на\s+следующей\s+неделе(?:\s+(?:(?:в|во|к|ко|до)\s+)?{_DAY_RU})?|{_DAY_RU}"
    r"|до\s+конца\s+(?:недели|месяца)|today|tomorrow"
    rf"|next\s+{_DAY_EN}|{_DAY_EN}\s+next\s+week|next\s+week(?:\s+(?:on\s+)?{_DAY_EN})?|{_DAY_EN})\b",
    re.I,
)
# (stem, canonical nominative, weekday index Mon=0). The stem covers the cases: в пятницу, к пятнице, до пятницы...
WEEKDAYS = [
    ("понедельник", "понедельник", 0), ("вторник", "вторник", 1), ("сред", "среда", 2), ("четверг", "четверг", 3),
    ("пятниц", "пятница", 4), ("суббот", "суббота", 5), ("воскресень", "воскресенье", 6),
    ("monday", "monday", 0), ("tuesday", "tuesday", 1), ("wednesday", "wednesday", 2), ("thursday", "thursday", 3),
    ("friday", "friday", 4), ("saturday", "saturday", 5), ("sunday", "sunday", 6),
]
_IN_DAYS = {"сегодня": 0, "today": 0, "завтра": 1, "tomorrow": 1, "послезавтра": 2}

# Said right before a day, these make it something other than a deadline: last Friday, every Friday, since Friday,
# the report for Friday, after Friday, not on Friday.
_NOT_A_DEADLINE = re.compile(
    r"(?:\b(?:прошл\w+|минувш\w+|кажд\w+|last|every|each)\s+"
    r"|\b(?:с|со|от|за|по|после|since|from|after)\s+"
    r"|\b(?:не|not)\s+(?:(?:в|во|к|ко|до|на|by|on)\s+)?)$",
    re.I,
)
_WEDNESDAY_AFTER = {"среду": ("в", "во", "на", "эту"), "среде": ("к", "ко"), "среды": ("до",), "среда": ("срок", "дедлайн")}
_SEPARATOR = re.compile(r"[,:.!?]\s|[;—–()]|\s-\s")  # "3,5", "10:30" and "v1.2" stay whole
_DEADLINE_WORD = re.compile(r"\b(?:(?:до|к|ко|by|не позже|не позднее)\s+|(?:срок|дедлайн|deadline)\b[^,]*)$", re.I)
_DATE_FILLER = {"в", "во", "на", "к", "ко", "до", "а", "и", "но", "это", "срок", "дедлайн", "не", "позже", "позднее",
                "лучше", "максимум", "by", "on", "deadline", "is", "the"}


def _is_wednesday(text: str, m: re.Match) -> bool:
    """'в среду', 'к среде', 'до среды' is a day; 'тестовую среду', 'в среде разработки' is an environment."""
    word = m.group(0).lower()
    if not word.startswith("сред") or " " in word:
        return True
    after = text[m.end():].strip(" .!?")
    if re.match(r"(?:разработк|тестировани|исполнени|выполнени)", after, re.I):
        return False
    before = re.search(r"(\w+)\s+$", text[: m.start()])
    if before:
        return before.group(1).lower() in _WEDNESDAY_AFTER.get(word, ())
    return word == "среда" or not after


def _deadlines(text: str) -> Iterator[re.Match]:
    """Every day named in `text` that can be a deadline."""
    for m in DUE.finditer(text or ""):
        past = re.match(r"\s+(?:на\s+)?прошл", text[m.end():], re.I)
        if not past and not _NOT_A_DEADLINE.search(text[: m.start()]) and _is_wednesday(text, m):
            yield m


def normalise_due(raw: str, today: Optional[date] = None) -> tuple[str, Optional[date]]:
    """'пятницу' -> ('пятница', the coming Friday). Vague phrases keep their text and get no date (never guess).

    'в следующую пятницу' / 'next friday' is the Friday of the next calendar week. The wording says so
    ('пятница на следующей неделе'), because some people mean the coming one: the reviewer sees how it was read.
    """
    word = " ".join(raw.lower().split())
    today = today or date.today()
    m = re.match(r"^(\d{1,2})\s+(\w+)$", word)
    if m and m.group(2) in MONTHS:  # "12 ноября": this year, or next year if that day has already passed
        try:
            d = date(today.year, MONTHS[m.group(2)], int(m.group(1)))
            return word, d if d >= today else d.replace(year=today.year + 1)
        except ValueError:  # 31 ноября, or 29 февраля of a common year
            return word, None
    if word in _IN_DAYS:
        return word, today + timedelta(days=_IN_DAYS[word])
    for stem, canonical, idx in WEEKDAYS:
        if not re.search(rf"\b{stem}", word):
            continue
        if re.search(r"следующ|next", word):
            monday = today + timedelta(days=7 - today.weekday())
            suffix = "next week" if canonical.isascii() else "на следующей неделе"
            return f"{canonical} {suffix}", monday + timedelta(days=idx)
        ahead = (idx - today.weekday()) % 7 or 7  # a weekday named today means next week
        return canonical, today + timedelta(days=ahead)
    return word, None


def parse_due(text: str, today: Optional[date] = None) -> Optional[tuple[str, Optional[date]]]:
    """The first deadline in `text`, normalised: 'сделать к пятнице' -> ('пятница', date). None if there is none."""
    m = next(_deadlines(text), None)
    return normalise_due(m.group(0), today) if m else None


def all_dues(text: str, today: Optional[date] = None) -> list[tuple[str, Optional[date]]]:
    """Every deadline in `text`, normalised."""
    return [normalise_due(m.group(0), today) for m in _deadlines(text)]


def task_due(sentence: str, today: Optional[date] = None) -> Optional[tuple[str, Optional[date]]]:
    """The deadline of the work a transcript sentence is about.

    Stricter than `parse_due`, which reads a field meant for a date: a day named in passing is not a deadline
    ('Сегодня обсудили релиз, нужно обновить документацию'). It counts when its clause proposes or assigns the work,
    says it is a deadline ('к пятнице'), or holds nothing else ('…, срок — пятница').
    """
    for m in _deadlines(sentence):
        before = _SEPARATOR.split(sentence[: m.start()])[-1]
        after = _SEPARATOR.split(sentence[m.end():])[0]
        rest = [w for w in re.findall(r"\w+", f"{before} {after}".lower()) if w not in _DATE_FILLER]
        clause = f"{before}{m.group(0)}{after}"
        if not rest or PROPOSE.search(clause) or OWNER.search(clause) or _DEADLINE_WORD.search(before):
            return normalise_due(m.group(0), today)
    return None


def resolve_due_text(text: str, today: Optional[date] = None) -> Optional[date]:
    """Used when a reviewer edits the free-text due field: recompute the date, or None if not parseable."""
    due = parse_due(text, today)
    return due[1] if due else None


# ---------------------------------------------------------------- words of a sentence
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
_FOLD = str.maketrans("ёәғқңөұүһі", "еагкноуухи")  # the same name is spelled Айгерім and Айгерим, Әлия and Алия


@dataclass(frozen=True)
class _Word:
    raw: str
    low: str  # lower case, Kazakh letters and ё folded
    start: int
    clause: int  # number of the clause: words between two commas, dashes or colons


def _words(sentence: str) -> list[_Word]:
    words: list[_Word] = []
    clause, end = 0, 0
    for m in _WORD.finditer(sentence):
        if words and _SEPARATOR.search(sentence[end : m.start()]):
            clause += 1
        words.append(_Word(m.group(0), m.group(0).lower().translate(_FOLD), m.start(), clause))
        end = m.end()
    return words


# ---------------------------------------------------------------- names
# Endings are listed, not "any letters": otherwise Алибек and Алина are Алия, Ерланов is Ерлан, "same" is Sam.
_KAZAKH_CASE = r"(?:[ндт][ыи]н?|[гк][ае]|[дт][ае]н?|н[ае]н|[мбп]ен)"  # Ерланның, Ерланға, Ерланда, Ерланмен
# last letter of a Russian name -> (endings of the dative, endings of the other cases)
_RUSSIAN_CASES = {
    "а": (("е",), ("ы", "и", "у", "ой", "ою", "ей")),  # Лана, Миша
    "я": (("е", "и"), ("ю", "ей", "ею")),  # Алия, Гуля
    "й": (("ю",), ("я", "ем", "е", "и")),  # Сергей, Юрий
    "ь": (("ю", "и"), ("я", "ем", "е", "ью")),  # Игорь
}
_CONSONANT_CASES = (("у",), ("а", "ом", "ем", "е", "ым"))  # Ерлан


def _case_of(word: str, name: str) -> Optional[str]:
    """Which case of `name` the word is: base, dative or other. None if it is a different word. Both are folded."""
    if word == name:
        return "base"
    if not re.search("[а-я]$", name):  # Latin names are not declined
        return "other" if re.fullmatch(re.escape(name) + "['’]s", word) else None
    if re.fullmatch(re.escape(name) + _KAZAKH_CASE, word):
        return "dative" if word[-2] in "гк" else "other"
    if name[-1] in _RUSSIAN_CASES:
        stem, (dative, other) = name[:-1], _RUSSIAN_CASES[name[-1]]
    elif name[-1] not in "оеиуыэю":
        stem, (dative, other) = name, _CONSONANT_CASES
    else:
        return None
    if not word.startswith(stem):
        return None
    ending = word[len(stem):]
    return "dative" if ending in dative else "other" if ending in other else None


@dataclass(frozen=True)
class _Mention:
    person: str
    first: int  # index of its first and last word: a full name is one mention
    last: int
    case: str


def _mentions(words: Sequence[_Word], people: Sequence[str]) -> list[_Mention]:
    """Teammates named in the sentence. First name, surname or both; a word that fits two teammates names nobody."""
    parts = {}
    for person in people:
        names = [m.group(0).lower().translate(_FOLD) for m in _WORD.finditer(person)]
        parts[person] = [n for n in names if len(n) > 2] or names  # not the initials
    fits: list[dict[str, str]] = []  # for every word: teammate -> case
    for word in words:
        cases = {p: next(filter(None, (_case_of(word.low, n) for n in names)), None) for p, names in parts.items()}
        exact = {p: c for p, c in cases.items() if c == "base"}  # "Валерия" is Валерия, not a form of Валерий
        fits.append(exact or {p: c for p, c in cases.items() if c})
    for i, fit in enumerate(fits):
        if len(fit) > 1:  # one of two Ерланs: only the surname next to it can tell which
            near = {p for j in (i - 1, i + 1) if 0 <= j < len(fits) and len(fits[j]) == 1 for p in fits[j]}
            fits[i] = {p: c for p, c in fit.items() if p in near}

    found: list[_Mention] = []
    for i, fit in enumerate(fits):
        if len(fit) != 1:
            continue
        ((person, case),) = fit.items()
        if found and found[-1].person == person and found[-1].last == i - 1:
            found[-1] = _Mention(person, found[-1].first, i, case)
        else:
            found.append(_Mention(person, i, i, case))
    return found


def named_people(text: str, people: Sequence[str]) -> list[str]:
    """Teammates named in `text`, in the order they are named."""
    return [m.person for m in _mentions(_words(text), people)]


def find_person(text: str, people: Sequence[str]) -> Optional[str]:
    """The first teammate named in `text`. Named is not assigned: for the owner of a task see `find_owner`."""
    return next(iter(named_people(text, people)), None)


# ---------------------------------------------------------------- who owns the task
_OWNER_AFTER = {"пусть", "поручим", "назначим"}  # the owner is named after these words
_OWNER_BESIDE = {"сделает", "возьмет", "займется"}  # and on either side of these
_BESIDE_THE_WORK = {"не", "not", "с", "со", "у", "для", "от", "к", "ко", "про", "о", "об", "без", "кроме", "вместо",
                    "with", "for", "from", "about", "without"}
_NEED = {"нужно", "надо", "необходимо"}
_TO_SOMEONE = {"дать", "выдать", "отдать", "передать", "переслать", "отправить", "показать", "предоставить", "сказать",
               "сообщить", "написать", "напомнить", "объяснить", "позвонить", "помочь"}


def find_owner(sentence: str, people: Sequence[str]) -> Optional[str]:
    """Who gets the work in an assigning sentence ('пусть Ерлан сделает'); None if nobody clearly does.

    The owner stands in the same clause as the assigning word, nearest to it, and is not "не Ерлан" or "с Ерланом".
    A stranger who stands nearer is the real owner, so nobody from the team is.
    """
    words = _words(sentence)
    cues = [(i, True) for i, w in enumerate(words) if w.low in _OWNER_AFTER]
    cues += [(i, False) for i, w in enumerate(words) if w.low in _OWNER_BESIDE]
    cues += [(i, False) for i, w in enumerate(words[:-1]) if w.low == "will" and words[i + 1].low in ("do", "take")]

    def distance(first: int, last: int) -> Optional[int]:
        if first and words[first - 1].clause == words[first].clause and words[first - 1].low in _BESIDE_THE_WORK:
            return None
        reach = [first - i if first > i else i - last for i, after in cues
                 if words[i].clause == words[first].clause and (first > i or (last < i and not after))]
        return min(reach, default=None)

    mentions = _mentions(words, people)
    near = [(d, m.first, m.person) for m in mentions if (d := distance(m.first, m.last)) is not None]
    if not near:
        return None
    best, _, owner = min(near)
    known = {i for m in mentions for i in range(m.first, m.last + 1)}
    for i, w in enumerate(words):
        looks_like_a_name = i > 0 and len(w.raw) > 2 and w.raw.istitle()
        if looks_like_a_name and i not in known and (d := distance(i, i)) is not None and d < best:
            return None
    return owner


def proposed_owner(sentence: str, people: Sequence[str]) -> Optional[str]:
    """Who a proposal is addressed to: 'Ерлану нужно обновить…', 'Ерлан, надо…', 'давайте Ерлан обновит…',
    'нужно обновить… — Ерлан'. Anybody else named in it is not the owner: 'нужно показать отчёт Ерлану'."""
    words = _words(sentence)
    mentions = _mentions(words, people)

    def low(i: int, clause: int) -> str:
        return words[i].low if 0 <= i < len(words) and words[i].clause == clause else ""

    for m in mentions:
        clause = words[m.first].clause
        before, after = low(m.first - 1, clause), low(m.last + 1, clause)
        if before in _BESIDE_THE_WORK:
            continue
        if after in _NEED and m.case != "other" and low(m.last + 2, clause) not in _TO_SOMEONE:
            return m.person
        if m.first == 0 and not after and len(words) > m.last + 1 and words[m.last + 1].low in _NEED and m.case == "base":
            return m.person
        if before in _NEED and after and m.case != "other" and after not in _TO_SOMEONE:
            return m.person
        if before == "давайте" and after and m.case == "base":
            return m.person
        alone = not before and not after and m.case == "base" and len(mentions) == 1
        if alone and any(w.low in _NEED for w in words[: m.first]):
            return m.person
    return None


# ---------------------------------------------------------------- wording
_POINTS_BACK = {"это", "этим", "эту", "ее", "его", "it"}
_FILLER = {"хорошо", "ладно", "тогда", "лучше", "давай", "значит", "наверное", "пожалуйста", "задачу", "задача", "that",
           "then", "okay", "instead", "also", "срок", "дедлайн", "будет", "deadline"}


def says_what_to_do(sentence: str, people: Sequence[str], clause: Optional[int] = None) -> bool:
    """The sentence (or one clause of it) names work: something is left besides cues, names, dates and filler."""
    words = _words(sentence)
    named = {i for m in _mentions(words, people) for i in range(m.first, m.last + 1)}
    spans = [m.span() for pattern in (PROPOSE, OWNER, DUE) for m in pattern.finditer(sentence)]
    return any(
        len(w.low) > 3 and w.low not in _FILLER and i not in named and not any(a <= w.start < b for a, b in spans)
        for i, w in enumerate(words)
        if clause is None or w.clause == clause
    )


def proposes_own_task(sentence: str, people: Sequence[str]) -> bool:
    """A sentence that proposes and assigns at once: 'давайте Ерлан сделает отчёт' is a new task,
    'давайте это сделает Ерлан' is about the task before it."""
    proposal = PROPOSE.search(sentence)
    if not proposal:
        return False
    words = _words(sentence)
    clause = next(w.clause for w in words if w.start >= proposal.start())
    points_back = any(w.clause == clause and w.low in _POINTS_BACK for w in words)
    return not points_back and says_what_to_do(sentence, people, clause)


def is_hedge(sentence: str) -> bool:
    """'когда-нибудь', 'потом решим': discussed, not decided -> never a task."""
    return bool(HEDGE.search(sentence))


def is_action_cue(sentence: str, people: Sequence[str]) -> bool:
    """Loose pre-filter: the sentence proposes, assigns, names a deadline or a teammate."""
    return bool(
        PROPOSE.search(sentence) or OWNER.search(sentence) or DUE.search(sentence) or find_person(sentence, people)
    )


def capitalize(s: str) -> str:
    return s[:1].upper() + s[1:]


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def task_title(sentence: str) -> str:
    # "Нужно починить логин, пусть Ерлан сделает" -> "Починить логин"
    work = re.split(rf"\s*[,;—–]\s*(?=[^,;—–]*{OWNER.pattern})|\s+(?=\bпусть\b)", sentence, maxsplit=1, flags=re.I)[0]
    t = work if PROPOSE.search(work) else sentence
    t = re.sub(r"\bв этот спринт\b", "", t, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = re.sub(r"^(?:и|а|ну|тогда)\s+", "", t, flags=re.I)
    t = re.sub(r"^(?:давайте|надо|нужно|необходимо|let\x27s|we need to|we should)\s+", "", t, flags=re.I)
    return capitalize(t.strip(" .!?,;—-"))
