"""Dialogue and state for the fictional Lost Parcel Line."""

from dataclasses import dataclass, field
import re

GREETING = (
    "You've reached the Lost Parcel Line. I'm Ada, an AI station keeper. "
    "A parcel arrived without a name. Ask me about the parcel, the roster, "
    "the ledger, or one of the staff, then tell me who should collect it when you are ready. "
    "Please keep personal information out of the call."
)

CLUES = {
    "parcel": "The parcel was wrapped in blue paper. There is brass dust under the string.",
    "roster": "Mara repairs brass clocks. Ivo paints station signs. Nell restores paper maps.",
    "ledger": "The sender wrote: for the person fixing the platform clock, before the last train.",
}
WITNESSES = {
    "mara": "Mara here. The platform clock stopped at eleven. I sent for a brass replacement gear.",
    "ivo": "Ivo speaking. The blue paper is mine. I loaned the station a roll, so anyone could have used it.",
    "nell": "This is Nell. I logged the parcel after the last pickup. The sender asked for the clock repairer.",
}
NAMES = WITNESSES.keys()
ACTIONS = {*CLUES, "hint", "repeat", "recap", "guess", "witness", "help", "other"}


def exact_command(transcript: str) -> tuple[str, str] | None:
    """Handle unambiguous short commands without waiting for the model."""
    normalized = " ".join(transcript.lower().strip(" .?!").split())
    if normalized in {"say that again", "repeat that", "come again"}:
        return "repeat", ""
    if normalized in CLUES or normalized in {"help", "hint", "recap", "repeat"}:
        return normalized, ""
    match = re.fullmatch(r"(choose|interview) (mara|ivo|nell)", normalized)
    if match:
        command, name = match.groups()
        return ("guess" if command == "choose" else "witness"), name
    return None


@dataclass
class Mystery:
    heard: list[str] = field(default_factory=list)
    interviewed: list[str] = field(default_factory=list)
    solved: bool = False
    last_reply: str = GREETING

    def respond(self, action: str, suspect: str = "") -> str:
        if action != "repeat":
            self.last_reply = self.reply(action, suspect)
        return self.last_reply

    def reply(self, action: str, suspect: str = "") -> str:
        if action in CLUES:
            if action not in self.heard:
                self.heard.append(action)
            return CLUES[action]
        if action == "witness":
            if suspect not in WITNESSES:
                return "Who should I put on the line? Mara, Ivo, or Nell?"
            if suspect not in self.interviewed:
                self.interviewed.append(suspect)
            return WITNESSES[suspect]
        if action == "recap":
            if not self.heard and not self.interviewed:
                return "We haven't checked any clues yet. Ask me about the parcel, the roster, or the ledger."
            records = [CLUES[clue] for clue in self.heard]
            testimony = [WITNESSES[name] for name in self.interviewed]
            return " ".join(records + testimony)
        if action == "hint":
            if self.solved:
                return "You've already solved it. I can read back your clues if you'd like."
            if len(self.heard) + len(self.interviewed) < 2:
                next_clue = next(clue for clue in CLUES if clue not in self.heard)
                return f"Try asking me about the {next_clue}."
            return "The parcel's material is a lead. The sender's note tells us what work it was meant for."
        if action == "guess":
            if suspect not in NAMES:
                return "Whom do you want me to put down? Mara, Ivo, or Nell?"
            if suspect != "mara":
                return "That name doesn't fit the sender's instructions. Shall I read the ledger again?"
            if len(self.heard) + len(self.interviewed) < 2:
                return "Mara is a possibility. Check at least two different sources before I release the parcel."
            self.solved = True
            return "Mara it is. She repairs the platform clock, and the brass dust matches her trade. The parcel is signed out. Nicely done."
        if action == "help":
            return "Ask for a record, a witness, a hint, or a recap. Say repeat to hear my last reply again. When you're ready, say who should collect the parcel."
        return "I can check the parcel, the roster, or the ledger. Which would you like?"


def fallback(transcript: str) -> tuple[str, str]:
    """Recognize a small set of commands during a model outage."""
    words = set(re.findall(r"[a-z]+", transcript.lower()))
    suspects = words & NAMES
    if len(suspects) == 1 and not words & {"not", "except", "never", "isn", "wasn", "don"} and (
        len(words) == 1 or words & {"guess", "choose", "release", "collect"}
    ):
        return "guess", suspects.pop()
    if len(suspects) == 1 and words & {"speak", "interview", "talk", "question"}:
        return "witness", suspects.pop()
    for action in ("recap", "repeat", "hint", "help", *CLUES):
        if action in words:
            return action, ""
    return "other", ""
