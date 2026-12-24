"""Unit tests of the name, date and wording rules (ST16), without a drafter around them."""
from datetime import date

import pytest

from app.services.rules import (
    find_person,
    normalise_due,
    parse_due,
    proposed_owner,
    proposes_own_task,
    resolve_due_text,
    split_sentences,
    task_title,
)

PEOPLE = ["Алия", "Ерлан", "Айгерим"]
FRI_NOV_6 = date(2026, 11, 6)  # a Friday


# ---------------------------------------------------------------- dates
@pytest.mark.parametrize(
    "raw,expected",
    [
        ("next week", ("next week", None)),  # was ("week", None)
        ("next friday", ("friday next week", date(2026, 11, 13))),
        ("Friday", ("friday", date(2026, 11, 13))),
        ("tomorrow", ("tomorrow", date(2026, 11, 7))),
    ],
)
def test_english_due_wording(raw, expected):
    assert normalise_due(raw, FRI_NOV_6) == expected


def test_date_with_month_name_rolls_to_next_year_when_passed():
    assert normalise_due("12 ноября", date(2026, 11, 20))[1] == date(2027, 11, 12)
    assert normalise_due("31 февраля", date(2026, 1, 1))[1] is None  # impossible date -> no date, no crash
    assert normalise_due("29 февраля", date(2028, 3, 1))[1] is None  # 2029 has no such day


@pytest.mark.parametrize(
    "typed,expected",
    [("до пятницы", date(2026, 11, 13)), ("завтра", date(2026, 11, 7)), ("когда получится", None), ("", None)],
)
def test_retyped_due_field_is_dated_or_left_empty(typed, expected):
    assert resolve_due_text(typed, FRI_NOV_6) == expected


def test_next_friday_is_in_the_next_calendar_week_and_survives_a_retype():
    monday = date(2026, 11, 2)
    text, day = normalise_due("следующую пятницу", monday)
    assert (text, day) == ("пятница на следующей неделе", date(2026, 11, 13))
    assert resolve_due_text(text, monday) == day  # the same words typed into the due field mean the same day


@pytest.mark.parametrize(
    "said,is_day",
    [("в среду", True), ("к среде", True), ("до среды", True), ("среда", True), ("в следующую среду", True),
     ("тестовую среду", False), ("в среде разработки", False), ("среда разработки", False), ("настроить среду", False)],
)
def test_sreda_is_a_day_or_an_environment(said, is_day):
    assert (parse_due(said, FRI_NOV_6) is not None) is is_day


# ---------------------------------------------------------------- names
@pytest.mark.parametrize("said", ["Ерлан", "Ерлана", "Ерлану", "Ерланом", "Ерланға"])
def test_every_case_of_a_name_is_the_same_person(said):
    assert find_person(f"Обсудили с командой, {said}.", PEOPLE) == "Ерлан"


def test_the_first_person_named_is_found_and_strangers_are_not():
    assert find_person("Айгерим и Ерлан", PEOPLE) == "Айгерим"
    assert find_person("Марат", PEOPLE) is None


@pytest.mark.parametrize(
    "team,said,expected",
    [
        (["Миша"], "Мишу", "Миша"),
        (["Сергей"], "Сергею", "Сергей"),
        (["Игорь"], "Игорем", "Игорь"),
        (["Алия"], "Әлияның", "Алия"),  # Kazakh spelling and case
        (["Alex"], "Alex's laptop", "Alex"),
        (["Александр", "Александра"], "Александра", "Александра"),  # the exact name wins over a case form
        (["Алия"], "Алибек, Алина и Али", None),
        (["Ерлан"], "Ерланов", None),
        (["Tim", "Mark"], "It takes time, the market is slow", None),
    ],
)
def test_a_similar_word_is_not_the_name(team, said, expected):
    assert find_person(said, team) == expected


@pytest.mark.parametrize(
    "said,expected",
    [
        ("Ерлан, надо починить логин.", "Ерлан"),
        ("Нужно Ерлану обновить документацию.", "Ерлан"),
        ("Давайте Ерлан обновит документацию.", "Ерлан"),
        ("Нужно обновить документацию — Ерлан.", "Ерлан"),
        ("Ерлану нужно дать доступ.", None),  # he gets the access, somebody else does the work
        ("Ерлана нужно подключить к проекту.", None),
        ("У Ерлана нужно забрать ключи.", None),
        ("Алия, давайте добавим выгрузку.", None),  # spoken to, not assigned
        ("Спасибо, Ерлан, надо починить логин.", None),
        ("Нужно позвать Алию, Айгерим, Ерлана.", None),
    ],
)
def test_who_a_proposal_is_addressed_to(said, expected):
    assert proposed_owner(said, PEOPLE) == expected


# ---------------------------------------------------------------- wording
def test_title_loses_the_introduction():
    assert task_title("Ну давайте в этот спринт добавим выгрузку.") == "Добавим выгрузку"


def test_title_loses_the_assignment():
    assert task_title("Нужно починить логин, это сделает Ерлан до среды.") == "Починить логин"
    assert task_title("Надо починить логин пусть ерлан займется") == "Починить логин"


@pytest.mark.parametrize(
    "said,own",
    [
        ("Давайте Ерлан сделает отчёт.", True),
        ("Нужно починить логин, это сделает Ерлан.", True),
        ("Давайте это сделает Ерлан.", False),
        ("Хорошо, давайте Ерлан возьмёт.", False),
    ],
)
def test_a_proposal_with_an_owner_is_a_new_task_or_points_back(said, own):
    assert proposes_own_task(said, PEOPLE) is own


def test_sentences_are_split_at_their_ends_only():
    assert split_sentences("Нужно обновить API v1.2 сегодня. Ок? Да!") == ["Нужно обновить API v1.2 сегодня.", "Ок?", "Да!"]
