"""Stand-ins that let tests run without the language model."""

import hashlib

import numpy as np

GUIDE = """TEST GUIDE
==========

Issue: Intermittent internet connection

Symptoms:
- Connection drops

Possible causes:
- Unstable fibre signal
- ONT fault

Causes to share with the customer:
- Loose fibre cable
- Router instability

Diagnostic checks:
1. Review internal monitoring.

Customer steps:
1. Note when the connection drops.
2. Restart the router.

----------------------------------

Issue: Disk full

Symptoms:
- No space left on device

Diagnostic checks:
1. Rotate the logs.
"""


class FakeModel:
    """Embeds text as a bag of words, so shared words mean similar vectors."""

    def __init__(self):
        self.encoded = 0

    def encode(self, texts):
        self.encoded += len(texts)
        vectors = np.zeros((len(texts), 256))

        for row, text in enumerate(texts):
            for word in text.lower().replace(".", " ").split():
                digest = hashlib.md5(word.encode()).digest()
                vectors[row, digest[0]] += 1

            vectors[row] /= np.linalg.norm(vectors[row]) or 1

        return vectors


def match(title="Intermittent internet connection", similarity=0.8, **extra):
    document = GUIDE.split("----------------------------------")[0]

    return {
        "document": document.split("==========", 1)[1].strip(),
        "title": title,
        "guide": "Test guide",
        "source": "test_guide.txt",
        "similarity": similarity,
        "distance": round(1 - similarity, 4),
        **extra,
    }


class FakeKnowledgeBase:

    def __init__(self, matches=None, labels=None):
        self.labels = labels
        self.matches = [match()] if matches is None else matches
        self.queries = []
        self.section_count = len(self.matches)

    def suggest_labels(self, description):
        return self.labels

    def search(self, query, limit=3):
        self.queries.append(query)
        return [dict(item) for item in self.matches[:limit]]
