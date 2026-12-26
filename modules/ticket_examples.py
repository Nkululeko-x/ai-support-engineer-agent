"""Sort a ticket by comparing its meaning with labelled examples.

The language model that searches the guides turns each example into numbers, and a
small classifier learns from them which wording belongs to which category and priority.
Everything runs on this computer. To teach the app a new kind of wording, add examples
to data/ticket_examples.json.
"""

import json
from pathlib import Path

import numpy as np

EXAMPLES_PATH = Path(__file__).resolve().parents[1] / "data" / "ticket_examples.json"


def load_examples(path=EXAMPLES_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def new_classifier():
    from sklearn.linear_model import LogisticRegression

    # "balanced" stops the many everyday tickets from hiding the few critical ones.
    return LogisticRegression(alpha=0.1, class_weight="balanced", max_iter=2000)


class ExampleSorter:

    def __init__(self, model, examples=None):
        self.model = model
        examples = load_examples() if examples is None else examples
        vectors = self._embed([item["description"] for item in examples])
        self.classifiers = [
            new_classifier().fit(vectors, [item[label] for item in examples])
            for label in ("category", "priority")
        ]

    def _embed(self, texts):
        vectors = np.asarray(self.model.encode(texts), dtype=float)
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(lengths, lengths, 1)

    def sort(self, parts):
        """Return (category, priority) for a ticket given as one or more parts."""

        vectors = self._embed(parts)
        return tuple(
            str(classifier.classes_[
                classifier.predict_proba(vectors).mean(axis=0).argmax()
            ])
            for classifier in self.classifiers
        )
