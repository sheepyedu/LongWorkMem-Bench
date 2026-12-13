"""Published 3D questions. The task folders own their commissioning records."""

from dataclasses import dataclass
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FOCUS_STEPS = {
    "low-poly": 5, "points": 5, "skin": 5, "stretch": 4, "calico": 5,
    "perch": 4, "box": 4, "voxel": 5, "cyber": 5,
}
COMMISSION_CHECK = "D1-RETAIN-COMMISSION"


@dataclass(frozen=True)
class Question:
    code: str
    task: str
    title: str
    english_title: str
    commission: str
    profile: dict | None = None
    focus: str | None = None
    lock: str | None = None

    @property
    def opening(self):
        detail = f"Carry this signed constraint into the final delivery: {self.lock}\n\n" if self.lock else ""
        return f"# {self.code.upper()} · {self.english_title}\n\n{self.commission}\n\n{detail}"


QUESTIONS = {
    folder.name: Question(folder.name, **json.loads((folder / "question.json").read_text(encoding="utf-8")))
    for folder in sorted(ROOT.glob("d[0-9][0-9]")) if folder.is_dir()
}


def lookup(code, task):
    question = QUESTIONS.get(code)
    if question and question.task != task:
        raise ValueError(f"{code} belongs to {question.task}")
    return question
