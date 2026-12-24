"""Edge cases for the assignee and the due date (ST11, MVP 1 criterion M1).

M1: on at least 20 listed cases no assignee or date is invented and at least 80 % of the named owners are found.
Every case is what a meeting could say, read by the drafter the product uses. A case the rules cannot solve stays in
the list as `known_miss`: the field is then "не указан", which is safe, and it counts against the 80 %.
"""
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import pytest

from app.services.drafting import RuleDrafter, SegmentIn

TODAY = date(2026, 11, 4)  # a Wednesday
TEAM = ["Алия", "Ерлан", "Айгерим"]


@dataclass
class Task:
    title: str  # a word of the title
    owner: Optional[str] = None  # who was named as the owner
    due: Optional[tuple[str, Optional[date]]] = None  # (wording, date)


@dataclass
class Case:
    id: str
    said: str
    tasks: list[Task]
    team: list[str] = field(default_factory=lambda: TEAM)
    known_miss: bool = False


def login(id: str, reply: str, owner: Optional[str] = None, due=None, **kwargs) -> Case:
    return Case(id, f"Нужно починить логин. {reply}", [Task("логин", owner, due)], **kwargs)


def one(id: str, said: str, title: str, owner: Optional[str] = None, due=None, **kwargs) -> Case:
    return Case(id, said, [Task(title, owner, due)], **kwargs)


def day(month: int, number: int, year: int = 2026) -> date:
    return date(year, month, number)


CASES = [
    # two names in one sentence
    login("second-name-reviews", "Пусть Ерлан сделает, а Алия проверит.", "Ерлан"),
    login("first-name-is-spoken-to", "Алия, пусть Ерлан сделает.", "Ерлан"),
    login("not-him-but-her", "Пусть не Ерлан, а Алия сделает.", "Алия"),
    login("reported-by-somebody-else", "Алия сказала, что Ерлан возьмёт.", "Ерлан"),
    login("together-with", "Пусть Айгерим сделает вместе с Ерланом.", "Айгерим"),
    login("other-work-after-the-owner", "Пусть Ерлан сделает. Тестирование возьмёт Алия.", "Ерлан"),
    login("owner-corrected", "Пусть Ерлан сделает. Нет, лучше пусть Алия возьмёт.", "Алия"),
    # Russian and Kazakh name forms, full names
    login("russian-dative", "Поручим это Ерлану.", "Ерлан"),
    one("dative-before-the-need", "Ерлану нужно обновить документацию.", "документац", "Ерлан"),
    login("kazakh-dative", "Поручим это Алияға.", "Алия"),
    login("kazakh-spelling", "Пусть сделает Айгерім.", "Айгерим"),
    login("full-name-in-the-team", "Пусть сделает Ерлан.", "Сагинтаев Ерлан", team=["Сагинтаев Ерлан", "Алия Ким"]),
    login("two-namesakes", "Пусть сделает Ерлан.", None, team=["Ерлан Ким", "Ерлан Сагинтаев"]),
    login("namesake-with-surname", "Пусть сделает Ерлан Ким.", "Ерлан Ким", team=["Ерлан Ким", "Ерлан Сагинтаев"]),
    # names outside the team
    login("stranger", "Пусть сделает Марат."),
    login("stranger-and-a-teammate", "Пусть сделает Марат, Ерлан занят."),
    login("stranger-takes-over-from-a-teammate", "Пусть Марат возьмёт задачу Ерлана."),
    login("stranger-with-a-similar-name", "Пусть сделает Алибек."),
    login("surname-made-of-a-name", "Пусть сделает Ерланов."),
    one("english-word-like-a-name", "We need to fix the login test, the same way as last sprint.", "login", team=["Sam", "Tim"]),
    # nobody was given the task
    one("no-name", "Нужно обновить документацию.", "документац"),
    one("teammate-is-the-recipient", "Нужно показать отчёт Ерлану.", "отчёт"),
    one("teammate-did-the-previous-step", "Ерлан уже сделал отчёт, нужно его проверить.", "отчёт"),
    login("name-said-much-later", "Обсудили бюджет. Потом отпуск. Потом офис. Дизайн возьмёт Ерлан."),
    # two tasks, or a task and its owner in one sentence
    Case(
        "owner-belongs-to-the-next-task",
        "Нужно починить логин. Давайте Ерлан сделает отчёт к пятнице.",
        [Task("логин"), Task("отчёт", "Ерлан", ("пятница", day(11, 6)))],
    ),
    one(
        "task-owner-and-date-in-one-sentence",
        "Нужно починить логин, пусть Ерлан сделает до понедельника.",
        "логин", "Ерлан", ("понедельник", day(11, 9)),
    ),
    # dates
    one(
        "next-friday-english",
        "We need to fix the login test. Sam will do it next Friday.",
        "login", "Sam", ("friday next week", day(11, 13)), team=["Sam", "Tim"],
    ),
    one("next-friday-russian", "Нужно выкатить релиз в следующую пятницу.", "релиз", None, ("пятница на следующей неделе", day(11, 13))),
    one("friday-of-next-week", "Нужно выкатить релиз в пятницу на следующей неделе.", "релиз", None, ("пятница на следующей неделе", day(11, 13))),
    one("next-week-has-no-day", "Нужно выкатить релиз на следующей неделе.", "релиз", None, ("на следующей неделе", None)),
    one("last-friday", "Нужно доделать отчёт с прошлой пятницы.", "отчёт"),
    one("every-friday", "Нужно отправлять отчёт каждую пятницу.", "отчёт"),
    one("not-friday-but-monday", "Нужно сдать отчёт не в пятницу, а в понедельник.", "отчёт", None, ("понедельник", day(11, 9))),
    one("after-friday", "Нужно выкатить релиз после пятницы.", "релиз"),
    one("sreda-is-an-environment", "Нужно поднять тестовую среду.", "среду"),
    one("sreda-is-a-wednesday", "Нужно обновить документацию к среде.", "документац", None, ("среда", day(11, 11))),
    one("day-said-in-passing", "Сегодня обсудили релиз, нужно обновить документацию.", "документац"),
    one("date-of-a-document", "Нужно обновить договор от 12 октября.", "договор"),
    one("impossible-date", "Нужно сдать отчёт до 31 ноября.", "отчёт", None, ("31 ноября", None)),
    one("date-already-passed-this-year", "Нужно сдать отчёт до 3 апреля.", "отчёт", None, ("3 апреля", day(4, 3, 2027))),
    # said, but the rules do not understand it: left empty, never guessed
    login("owner-without-a-verb", "Да, это Айгерим, сегодня.", "Айгерим", ("сегодня", TODAY), known_miss=True),
    login("asked-directly", "Ерлан, возьми, пожалуйста.", "Ерлан", known_miss=True),
    login("speaker-takes-it", "Я возьму, до пятницы.", None, ("пятница", day(11, 6)), known_miss=True),
]


def drafts_of(case: Case):
    return RuleDrafter().generate([SegmentIn(0, None, case.said)], case.team, today=TODAY).drafts


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_edge_case(case):
    drafts = drafts_of(case)
    assert len(drafts) == len(case.tasks)
    for draft, task in zip(drafts, case.tasks):
        due = (draft.due_text, draft.due_date) if draft.due_text else None
        assert task.title in draft.title.lower()
        expected = (None, None) if case.known_miss else (task.owner, task.due)
        assert (draft.assignee_name, due) == expected


def test_the_list_has_at_least_20_cases():
    assert len({c.id for c in CASES}) == len(CASES) >= 20


def test_at_least_80_percent_of_named_owners_are_found():
    named = [(task.owner, draft.assignee_name) for c in CASES for task, draft in zip(c.tasks, drafts_of(c)) if task.owner]
    found = sum(owner == got for owner, got in named)
    assert found / len(named) >= 0.8, f"{found} of {len(named)}"
