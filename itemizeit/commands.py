"""Translates review input (CLI text or web requests) into explicit commands for the backend."""
from dataclasses import dataclass
from typing import Optional, Sequence, Union


@dataclass(frozen=True)
class Choose:
    category: str


@dataclass(frozen=True)
class Create:
    category: str


@dataclass(frozen=True)
class Skip:
    pass


@dataclass(frozen=True)
class Quit:
    pass


@dataclass(frozen=True)
class Invalid:
    reason: str


Command = Union[Choose, Create, Skip, Quit, Invalid]


def translate(line: Optional[str], suggestion: Optional[str], active: Sequence[str]) -> Command:
    """Map one input line (None at end of input) to a command."""
    if line is None:
        return Quit()
    text = line.strip()
    if not text:
        return Choose(suggestion) if suggestion else Skip()
    if text.lower() == "s":
        return Skip()
    if text.lower() == "q":
        return Quit()
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(active):
            return Choose(active[index - 1])
        return Invalid(f"No category numbered {index}.")
    if text.startswith("+"):
        name = text[1:].strip()
        return Create(name) if name else Invalid("Enter a name after +.")
    for name in active:
        if name.casefold() == text.casefold():
            return Choose(name)
    return Invalid(f"Unknown category '{text}'. Use +{text} to create it.")


def from_request(data) -> Command:
    """Map a web choose, create, or skip request to a command."""
    if not isinstance(data, dict) or data.get("command") not in ("choose", "create", "skip"):
        return Invalid("command must be 'choose', 'create', or 'skip'")
    if data["command"] == "skip":
        return Skip()
    name = data.get("category")
    if not isinstance(name, str) or not name.strip():
        return Invalid("category is required")
    return (Choose if data["command"] == "choose" else Create)(name.strip())


def apply(store, tid, command: Command) -> None:
    """Categorize or skip a transaction."""
    if isinstance(command, Skip):
        store.skip(tid)
        return
    name = store.create_category(command.category) if isinstance(command, Create) else command.category
    store.set_category(tid, name)
