"""NLP step: transcript -> draft tasks.

This module defines the contract the rest of the app depends on (`DraftGenerator`), the deterministic
`RuleDrafter` (ru + en), which applies the wording rules of rules.py. `get_drafter()` picks a drafter by the
DRAFTER setting: `placeholder` (rules), `llm` (self-hosted model, see llm_drafting.py) or `none`.

Contract rules (A2, F5):
  * AC1: one draft per clearly stated action item.
  * AC2: never invent an assignee or a due date -> leave `assignee_name` / `due_text` as None.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Protocol, Sequence

from .rules import (
    ATTR,
    DONE_WHEN,
    HEDGE,
    OWNER,
    PROPOSE,
    STORY,
    TOPIC,
    capitalize,
    find_owner,
    find_person,
    parse_due,
    proposed_owner,
    proposes_own_task,
    says_what_to_do,
    split_sentences,
    task_due,
    task_title,
)


@dataclass
class SegmentIn:
    start_sec: float
    speaker: Optional[str]
    text: str


@dataclass
class DraftProposal:
    title: str
    description: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    assignee_name: Optional[str] = None  # must be one of `known_people` or None
    due_text: Optional[str] = None  # human wording, normalised ('пятница'), None = not specified
    due_date: Optional[date] = None  # resolved calendar date, None if the wording is vague
    source_quote: str = ""


@dataclass
class DraftingResult:
    summary: str = ""
    drafts: list[DraftProposal] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # topics discussed but not decided


class DraftGenerator(Protocol):
    def generate(
        self, segments: Sequence[SegmentIn], known_people: Sequence[str], today: Optional[date] = None
    ) -> DraftingResult: ...


class NoopDrafter:
    def generate(self, segments, known_people, today=None) -> DraftingResult:
        return DraftingResult()


def summarize(drafts: Sequence[DraftProposal]) -> str:
    if not drafts:
        return ""
    parts = []
    for d in drafts:
        extra = ", ".join(
            x for x in (d.assignee_name and f"исполнитель — {d.assignee_name}", d.due_text and f"срок — {d.due_text}") if x
        )
        parts.append(f"«{d.title}»" + (f" ({extra})" if extra else ""))
    return f"Предложено задач: {len(drafts)}. " + "; ".join(parts) + "."


OWNER_WINDOW = 3  # sentences: "пусть сделает X" said later than that is about something else


class RuleDrafter:
    """Rule-based drafter (ru + a bit of en): case-aware names, weekday -> date. No network, deterministic."""

    def generate(
        self, segments: Sequence[SegmentIn], known_people: Sequence[str], today: Optional[date] = None
    ) -> DraftingResult:
        result = DraftingResult()
        current: Optional[DraftProposal] = None
        structured = False  # current draft came from the "СТ-N – ..." dictation format
        position = said_at = 0  # number of this sentence, and of the last one about the current task

        def attach(draft: DraftProposal, sentence: str, owner: Optional[str]) -> None:
            due = task_due(sentence, today)
            if owner:
                draft.assignee_name = owner
            if due:
                draft.due_text, draft.due_date = due
            if owner or due:
                draft.source_quote = sentence

        for seg in segments:
            collecting_criteria = False
            for sent in split_sentences(seg.text):
                position += 1
                story = STORY.match(sent)
                if story:  # dictation format "СТ-16, выделение правил в модуль" starts a task
                    current = DraftProposal(title=capitalize(story.group(2).strip(" .,;")), source_quote=sent)
                    structured, collecting_criteria = True, False
                    result.drafts.append(current)
                    continue
                if current and structured:
                    attr = ATTR.match(sent)
                    if attr:
                        key, val = attr.group(1).lower(), attr.group(2).strip(" .,;")
                        if key == "исполнитель":
                            person = find_person(val, known_people)
                            if person:
                                current.assignee_name = person
                            else:  # said, but not a known team member: keep it visible, never assign
                                current.description += f"Исполнитель по записи: {val} (нет в команде). "
                        elif key in ("дедлайн", "срок"):
                            due = parse_due(val, today)
                            current.due_text, current.due_date = due if due else (val, None)
                        else:
                            current.description += f"{capitalize(key)}: {val}. "
                    else:  # continuation of the title / extra context of the same task
                        current.description += sent + " "
                    continue
                if HEDGE.search(sent):
                    topic = TOPIC.search(sent)
                    if topic:
                        result.skipped.append(topic.group(1).strip())
                    current, collecting_criteria = None, False
                    continue
                done_when = DONE_WHEN.match(sent)
                if done_when and current:
                    current.acceptance_criteria.append(capitalize(done_when.group(1).strip()))
                    collecting_criteria, said_at = True, position
                    continue
                if collecting_criteria and current:
                    current.acceptance_criteria.append(capitalize(sent))
                    said_at = position
                    continue
                assigns = OWNER.search(sent)
                if PROPOSE.search(sent) and (not assigns or proposes_own_task(sent, known_people)):
                    structured = False
                    current = DraftProposal(title=task_title(sent), description=sent, source_quote=sent)
                    owner_of = find_owner if assigns else proposed_owner
                    attach(current, sent, owner_of(sent, known_people))
                    result.drafts.append(current)
                    said_at = position
                elif assigns and current and position - said_at <= OWNER_WINDOW:
                    if current.assignee_name and says_what_to_do(sent, known_people):
                        continue  # the task has its owner, this one is given other work ("тестирование возьмёт Алия")
                    attach(current, sent, find_owner(sent, known_people))
                    said_at = position

        for d in result.drafts:
            d.description = d.description.strip()
        result.summary = summarize(result.drafts)
        return result


PlaceholderDrafter = RuleDrafter  # backwards-compatible alias


def get_drafter(kind: str) -> DraftGenerator:
    if kind == "none":
        return NoopDrafter()
    if kind == "llm":
        from .llm_drafting import LLMDrafter  # imports this module; also keeps httpx out of the rule-only path

        return LLMDrafter.from_settings()
    return RuleDrafter()
