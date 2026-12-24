"""The name, date and wording rules (ST16): everything that reads meaning out of one sentence, in one place.

Pure functions and patterns, no state and no app imports. Both drafters (`RuleDrafter`, `LLMDrafter`) and the due
field of drafts and tasks use them, so a new name form or date phrase is added here once, with a test in
tests/test_rules.py.

The one principle (A2, F5 AC2): never guess. A person or a date that was not clearly said is None.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional, Sequence

PROPOSE = re.compile(r"\b(давайте|надо|нужно|необходимо|добавим|сделаем|let\x27s|we need to|we should)\b", re.I)
OWNER = re.compile(r"\b(сделает|возьмёт|возьмет|займётся|займется|пусть|поручим|назначим|will do|will take)\b", re.I)
HEDGE = re.compile(r"когда-нибудь|без решения|потом решим|someday|maybe|not decided", re.I)
DONE_WHEN = re.compile(r"^(?:готово|done|принято)[,:]?\s*(?:когда|when)\s+(.*)$", re.I)
TOPIC = re.compile(r"\b(?:про|about)\s+(.+?)[.!?]*$", re.I)
MONTHS = {"января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7,
           "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12}
DUE = re.compile(
    r"\b(\d{1,2}\s+(?:" + "|".join(MONTHS) + r")|сегодня|завтра|послезавтра|понедельник\w*|вторник\w*|сред[уаыой]\w*|четверг\w*|пятниц\w*|суббот\w*"
    r"|воскресень\w*|на следующей неделе|до конца (?:недели|месяца)|today|tomorrow|next week"
    r"|(?:next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
    re.I,
)
# (stem regex, canonical nominative, weekday index Mon=0). Handles cases: в пятницу, к пятнице, до пятницы...
WEEKDAYS = [
    (r"^понедельник", "понедельник", 0), (r"^вторник", "вторник", 1), (r"^сред", "среда", 2),
    (r"^четверг", "четверг", 3), (r"^пятниц", "пятница", 4), (r"^суббот", "суббота", 5), (r"^воскресень", "воскресенье", 6),
    (r"^monday", "monday", 0), (r"^tuesday", "tuesday", 1), (r"^wednesday", "wednesday", 2),
    (r"^thursday", "thursday", 3), (r"^friday", "friday", 4), (r"^saturday", "saturday", 5), (r"^sunday", "sunday", 6),
]


def normalise_due(raw: str, today: Optional[date] = None) -> tuple[str, Optional[date]]:
    """'в пятницу' -> ('пятница', next Friday). Vague phrases keep their text and get no date (never guess)."""
    word = raw.lower().strip()
    today = today or date.today()
    m = re.match(r"^(\d{1,2})\s+(\w+)$", word)
    if m and m.group(2) in MONTHS:  # "12 ноября": this year, or next year if that day has already passed
        try:
            d = date(today.year, MONTHS[m.group(2)], int(m.group(1)))
        except ValueError:
            return word, None
        return word, d if d >= today else d.replace(year=today.year + 1)
    if word in ("сегодня", "today"):
        return word, today
    if word in ("завтра", "tomorrow"):
        return word, today + timedelta(days=1)
    if word == "послезавтра":
        return word, today + timedelta(days=2)
    day = word.removeprefix("next ")  # "next friday" is a weekday, "next week" stays vague
    for stem, canonical, idx in WEEKDAYS:
        if re.match(stem, day):
            ahead = (idx - today.weekday()) % 7 or 7  # a weekday named today means next week
            return canonical, today + timedelta(days=ahead)
    return word, None


def parse_due(text: str, today: Optional[date] = None) -> Optional[tuple[str, Optional[date]]]:
    """The first due wording in `text`, normalised: 'сделать к пятнице' -> ('пятница', date). None if there is none."""
    m = DUE.search(text or "")
    return normalise_due(m.group(1), today) if m else None


def all_dues(text: str, today: Optional[date] = None) -> list[tuple[str, Optional[date]]]:
    """Every due wording in `text`, normalised."""
    return [normalise_due(m.group(1), today) for m in DUE.finditer(text or "")]


def resolve_due_text(text: str, today: Optional[date] = None) -> Optional[date]:
    """Used when a reviewer edits the free-text due field: recompute the date, or None if not parseable."""
    due = parse_due(text, today)
    return due[1] if due else None


def is_hedge(sentence: str) -> bool:
    """'когда-нибудь', 'потом решим': discussed, not decided -> never a task."""
    return bool(HEDGE.search(sentence))


def is_action_cue(sentence: str, people: Sequence[str]) -> bool:
    """Loose pre-filter: the sentence proposes, assigns, names a deadline or a teammate."""
    return bool(
        PROPOSE.search(sentence) or OWNER.search(sentence) or DUE.search(sentence) or find_person(sentence, people)
    )

STORY = re.compile(r"^(?:СТ|ST)[-\s]?(\d+)\s*[,–—:\-]\s*(.+)$", re.I)
ATTR = re.compile(r"^(исполнитель|дедлайн|срок|оценка|user story)\s*[–—:\-]\s*(.+)$", re.I)


def capitalize(s: str) -> str:
    return s[:1].upper() + s[1:]


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def task_title(sentence: str) -> str:
    t = re.sub(r"\bв этот спринт\b", "", sentence, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = re.sub(r"^(?:и|а|ну|тогда)\s+", "", t, flags=re.I)
    t = re.sub(r"^(?:давайте|надо|нужно|необходимо|let\x27s|we need to|we should)\s+", "", t, flags=re.I)
    return capitalize(t.strip(" .!?,;—-"))


def name_pattern(name: str) -> re.Pattern:
    """Matches a name in any Russian case: Ерлан / Ерлана / Ерлану / Ерланом; Алия / Алии / Алию / Алией."""
    stem = name[:-1] if name[-1].lower() in "аяйь" and len(name) > 3 else name
    return re.compile(r"(?<![\w])" + re.escape(stem) + r"[а-яёәғқңөұүһіa-z]{0,3}(?![\w])", re.I)


def find_person(sentence: str, people: Sequence[str]) -> Optional[str]:
    """Only a person who is actually named in the sentence and is in `known_people`; otherwise None (F5 AC2)."""
    best: tuple[int, str] | None = None
    for name in people:
        m = name_pattern(name).search(sentence)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), name)
    return best[1] if best else None
