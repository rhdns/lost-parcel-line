"""Dialogue and state for the fictional Lost Parcel Line."""

from dataclasses import dataclass, field
import re

GREETING = (
    "You've reached the Lost Parcel Line. I'm Ada, an AI station keeper. "
    "A parcel arrived without a name. Ask me about the parcel, the roster, "
    "or the ledger, then tell me who should collect it when you are ready. "
    "Please keep personal information out of the call."
)

CLUES = {
    "parcel": "The parcel was wrapped in blue paper. There is brass dust under the string.",
    "roster": "Mara repairs brass clocks. Ivo paints station signs. Nell restores paper maps.",
    "ledger": "The sender wrote: for the person fixing the platform clock, before the last train.",
}
NAMES = {"mara", "ivo", "nell"}
ACTIONS = {*CLUES, "hint", "recap", "guess", "help", "other"}


@dataclass
class Mystery:
    heard: list[str] = field(default_factory=list)
    solved: bool = False

    def reply(self, action: str, suspect: str = "") -> str:
        if action in CLUES:
            if action not in self.heard:
                self.heard.append(action)
            return CLUES[action]
        if action == "recap":
            if not self.heard:
                return "We haven't checked any clues yet. Ask me about the parcel, the roster, or the ledger."
            return " ".join(CLUES[clue] for clue in self.heard)
        if action == "hint":
            if self.solved:
                return "You've already solved it. I can read back your clues if you'd like."
            if len(self.heard) < 2:
                next_clue = next(clue for clue in CLUES if clue not in self.heard)
                return f"Try asking me about the {next_clue}."
            return "The parcel's material is a lead. The sender's note tells us what work it was meant for."
        if action == "guess":
            if suspect not in NAMES:
                return "Whom do you want me to put down? Mara, Ivo, or Nell?"
            if suspect != "mara":
                return "That name doesn't fit the sender's instructions. Shall I read the ledger again?"
            if len(self.heard) < 2:
                return "Mara is a possibility. Check at least two different records before I release the parcel."
            self.solved = True
            return "Mara it is. She repairs the platform clock, and the brass dust matches her trade. The parcel is signed out. Nicely done."
        if action == "help":
            return "Ask for a record, a hint, or a recap. When you're ready, say your suspect's name."
        return "I can check the parcel, the roster, or the ledger. Which would you like?"


def fallback(transcript: str) -> tuple[str, str]:
    """Recognize a small set of commands during a model outage."""
    words = set(re.findall(r"[a-z]+", transcript.lower()))
    suspects = words & NAMES
    if len(suspects) == 1 and not words & {"not", "except", "never", "isn", "wasn", "don"} and (
        len(words) == 1 or words & {"guess", "choose", "release", "collect"}
    ):
        return "guess", suspects.pop()
    for action in ("recap", "hint", "help", *CLUES):
        if action in words:
            return action, ""
    return "other", ""
