"""Sort a ticket by comparing its meaning with labelled examples.

The language model that searches the guides turns each example into numbers, and a
small classifier learns from them which wording belongs to which category and priority.
Everything runs on this computer. To teach the app a new kind of wording, add examples
to data/ticket_examples.json.
"""

import json
import re
from pathlib import Path

import numpy as np

from modules.utils import SEVERITY_ORDER

EXAMPLES_PATH = Path(__file__).resolve().parents[1] / "data" / "ticket_examples.json"
LABELS = ("category", "priority")

# A long ticket is judged in overlapping parts, because a fault in one sentence would
# otherwise disappear among greetings, signatures and quoted messages.
PART_WORDS = 40
PART_STEP = 25


class ExamplesError(ValueError):
    """The examples file cannot be used. The message says what to correct."""


def load_examples(path=EXAMPLES_PATH):
    name = Path(path).name

    try:
        examples = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ExamplesError(
            f"The examples file {name} could not be read: {error}"
        ) from error

    fields = ("description", *LABELS)

    if not isinstance(examples, list) or not all(
        isinstance(item, dict)
        and all(isinstance(item.get(field), str) and item[field] for field in fields)
        for item in examples
    ):
        raise ExamplesError(
            f"Each example in {name} needs a description, a category and a priority."
        )

    if unknown := {item["priority"] for item in examples} - set(SEVERITY_ORDER):
        raise ExamplesError(
            f"{name} uses an unknown priority: {', '.join(sorted(unknown))}."
        )

    if any(len({item[label] for item in examples}) < 2 for label in LABELS):
        raise ExamplesError(
            f"{name} needs examples of at least two categories and two priorities."
        )

    return examples


def new_classifier():
    from sklearn.linear_model import LogisticRegression

    # "balanced" stops the many everyday tickets from hiding the few critical ones.
    return LogisticRegression(alpha=0.1, class_weight="balanced", max_iter=2000)


def split_ticket(text):
    """Split a ticket into overlapping parts, without lines of symbols."""

    words = re.sub(r"(?:[^\w\s]|_){4,}", " ", text).split()
    last_start = max(len(words) - PART_WORDS, 0) + PART_STEP
    return [
        " ".join(words[start:start + PART_WORDS])
        for start in range(0, last_start, PART_STEP)
    ]


class ExampleSorter:

    def __init__(self, model, examples=None):
        self.model = model
        examples = load_examples() if examples is None else examples
        vectors = self._embed([item["description"] for item in examples])
        self.classifiers = {
            label: new_classifier().fit(vectors, [item[label] for item in examples])
            for label in LABELS
        }

    def _embed(self, texts):
        vectors = np.asarray(self.model.encode(texts), dtype=float)
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(lengths, lengths, 1)

    def sort(self, text):
        """Return (category, priority) of the most serious part of a ticket."""

        vectors = self._embed(split_ticket(text))
        chances = {
            label: classifier.predict_proba(vectors)
            for label, classifier in self.classifiers.items()
        }
        found = []

        for row in range(len(vectors)):
            category, priority = (
                str(self.classifiers[label].classes_[chances[label][row].argmax()])
                for label in LABELS
            )
            if category == "Other" and priority != "Critical":
                # Nothing that support has to repair
                priority = "Low"

            found.append((
                SEVERITY_ORDER.index(priority),
                chances["category"][row].max(),
                category,
                priority,
            ))

        return max(found)[2:]
