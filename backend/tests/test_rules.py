"""Unit tests of the name, date and wording rules (ST16), without a drafter around them."""
from datetime import date

import pytest

from app.services.rules import find_person, normalise_due, resolve_due_text, split_sentences, task_title

PEOPLE = ["Алия", "Ерлан", "Айгерим"]
FRI_NOV_6 = date(2026, 11, 6)  # a Friday


# ---------------------------------------------------------------- dates
@pytest.mark.parametrize(
    "raw,expected",
    [
        ("next week", ("next week", None)),  # was ("week", None)
        ("next friday", ("friday", date(2026, 11, 13))),
        ("Friday", ("friday", date(2026, 11, 13))),
        ("tomorrow", ("tomorrow", date(2026, 11, 7))),
    ],
)
def test_english_due_wording(raw, expected):
    assert normalise_due(raw, FRI_NOV_6) == expected


def test_date_with_month_name_rolls_to_next_year_when_passed():
    assert normalise_due("12 ноября", date(2026, 11, 20))[1] == date(2027, 11, 12)
    assert normalise_due("31 февраля", date(2026, 1, 1))[1] is None  # impossible date -> no date, no crash


@pytest.mark.parametrize(
    "typed,expected",
    [("до пятницы", date(2026, 11, 13)), ("завтра", date(2026, 11, 7)), ("когда получится", None), ("", None)],
)
def test_retyped_due_field_is_dated_or_left_empty(typed, expected):
    assert resolve_due_text(typed, FRI_NOV_6) == expected


# ---------------------------------------------------------------- names
@pytest.mark.parametrize("said", ["Ерлан", "Ерлана", "Ерлану", "Ерланом", "Ерланға"])
def test_every_case_of_a_name_is_the_same_person(said):
    assert find_person(f"Обсудили с командой, {said}.", PEOPLE) == "Ерлан"


def test_the_first_person_named_is_found_and_strangers_are_not():
    assert find_person("Айгерим и Ерлан", PEOPLE) == "Айгерим"
    assert find_person("Марат", PEOPLE) is None


# ---------------------------------------------------------------- wording
def test_title_loses_the_introduction():
    assert task_title("Ну давайте в этот спринт добавим выгрузку.") == "Добавим выгрузку"


def test_sentences_are_split_at_their_ends_only():
    assert split_sentences("Нужно обновить API v1.2 сегодня. Ок? Да!") == ["Нужно обновить API v1.2 сегодня.", "Ок?", "Да!"]
