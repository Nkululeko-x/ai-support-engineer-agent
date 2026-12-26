"""Measure the app on the labelled tickets in data/evaluation.

Run from the project folder:

    .\\.venv\\Scripts\\python.exe -m scripts.evaluate_tickets
"""

import json
import tempfile
from pathlib import Path

from modules.knowledge_base import KnowledgeBase
from modules.recommendations import RecommendationEngine

TICKETS_PATH = (
    Path(__file__).resolve().parent.parent
    / "data" / "evaluation" / "fresh_tickets.json"
)


def load_tickets(path=TICKETS_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evaluate(tickets, engine):
    """Compare each label with what the app returns for the ticket."""

    rows = []

    for ticket in tickets:
        result = engine.analyse_ticket({"description": ticket["description"]})
        titles = [match["title"] for match in result["recommendations"]]
        classification = result["classification"]

        rows.append({
            "ticket": ticket,
            "titles": titles,
            "category": classification["category"],
            "priority": classification["priority"],
            "category_correct": classification["category"] == ticket["category"],
            "priority_correct": classification["priority"] == ticket["priority"],
            "first_correct": titles[:1] == [ticket["guide"]],
            "listed": ticket["guide"] in titles,
        })

    return rows


def summarise(rows):
    """Count correct answers as (correct, total) for each measure."""

    related = [row for row in rows if row["ticket"]["guide"]]
    unrelated = [row for row in rows if not row["ticket"]["guide"]]

    def count(group, key):
        return sum(row[key] for row in group), len(group)

    return {
        "Correct guide first": count(related, "first_correct"),
        "Correct guide in the results": count(related, "listed"),
        "Nothing found for unrelated tickets": (
            sum(not row["titles"] for row in unrelated), len(unrelated)
        ),
        "Correct category for faults and requests": count(
            related, "category_correct"
        ),
        "Correct priority for faults and requests": count(
            related, "priority_correct"
        ),
        "Correct category for unrelated tickets": count(
            unrelated, "category_correct"
        ),
        "Correct priority for unrelated tickets": count(
            unrelated, "priority_correct"
        ),
    }


def print_report(rows):
    for name, (correct, total) in summarise(rows).items():
        share = correct / total if total else 0
        print(f"{name}: {correct} of {total} ({share:.0%})")

    print("\nWrong answers (expected -> app)")

    for row in rows:
        ticket = row["ticket"]
        problems = []

        if ticket["guide"] and not row["first_correct"]:
            first = row["titles"][0] if row["titles"] else "nothing"
            problems.append(f"guide: {ticket['guide']} -> {first}")
        elif not ticket["guide"] and row["titles"]:
            problems.append(f"guide: nothing -> {row['titles'][0]}")

        for label in ("category", "priority"):
            if not row[f"{label}_correct"]:
                problems.append(f"{label}: {ticket[label]} -> {row[label]}")

        if problems:
            print(f"\n{ticket['id']} {ticket['description']}")
            for problem in problems:
                print(f"  {problem}")


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        knowledge_base = KnowledgeBase(db_path=folder)
        # Without this the search is empty and every guide counts as missed.
        knowledge_base.load_documents()
        engine = RecommendationEngine(knowledge_base)
        print_report(evaluate(load_tickets(), engine))


if __name__ == "__main__":
    main()
