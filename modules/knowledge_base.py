import hashlib
import os
import re
import threading
from pathlib import Path

from modules.ticket_examples import ExampleSorter, ExamplesError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GUIDES_PATH = PROJECT_ROOT / "data" / "knowledge_base"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
# The exact published version, so that a later change to the model is not picked up.
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"

# ChromaDB returns cosine distances. The app shows 1 - distance as a similarity
# score, which ranks results but is not a confidence percentage.
#
# Results below the threshold are treated as unrelated. The default was
# calibrated with the example queries in tests/test_search_relevance.py, so
# calibrate it again after changing the model or the guides. To use another
# value, set KB_MIN_SIMILARITY or pass min_similarity to KnowledgeBase.
DEFAULT_MIN_SIMILARITY = 0.35

# Weaker matches are also dropped when they fall far behind the best one.
RELATIVE_CUTOFF = 0.6

# Wording that tickets and guide titles share whatever the problem is. Left in,
# it makes "Customer has ..." match other "Customer has ..." titles.
FILLER = re.compile(
    r"^(?:the |a |our )?(?:customers?|clients?|users?)\b"
    r"(?: (?:has|have|(?:is|are) reporting|reports?|reported|says?|said)\b)?"
    r"(?: that\b)?\s*",
    re.I,
)

# The model reads only the start of a long text, so longer queries are searched in
# overlapping parts.
QUERY_WORDS = 120
QUERY_STEP = 90

SECTION_BREAK = re.compile(r"^-{10,}\s*$", re.M)


class KnowledgeBaseError(ValueError):
    """A setup problem that the user can fix, with a message that says how."""


def configured_threshold():
    """Read the relevance threshold from KB_MIN_SIMILARITY, if it is set."""

    value = os.environ.get("KB_MIN_SIMILARITY", "").strip()

    if not value:
        return DEFAULT_MIN_SIMILARITY

    try:
        threshold = float(value)
    except ValueError:
        threshold = -1

    if not 0 <= threshold <= 1:
        raise KnowledgeBaseError(
            f"KB_MIN_SIMILARITY must be a number from 0 to 1, not '{value}'."
        )

    return threshold


def load_model():
    """Load the embedding model from the local cache, or download it once."""

    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(
            MODEL_NAME, revision=MODEL_REVISION, local_files_only=True
        )
    except Exception:
        return SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION)


def section_lines(document, heading):
    """Return the list items under a heading such as 'Customer steps'."""

    match = re.search(
        rf"^{re.escape(heading)}:\s*\n(.*?)(?=\n\s*\n|\Z)", document, re.M | re.S
    )

    if not match:
        return []

    return [
        re.sub(r"^\s*(?:-|\d+\.)\s*", "", line).strip()
        for line in match[1].splitlines()
        if line.strip()
    ]


def parse_guide(text, source):
    """Split a guide into one searchable section for each issue."""

    guide = source
    sections = []

    for chunk in SECTION_BREAK.split(text):
        chunk = chunk.strip()
        header = re.match(r"(?P<title>[^\n]+)\n=+\n", chunk)

        if header:
            guide = header["title"].strip().capitalize()
            chunk = chunk[header.end():].strip()

        if not chunk:
            continue

        issue = re.match(r"Issue:\s*(.+)", chunk)

        sections.append({
            "document": chunk,
            "title": issue[1].strip() if issue else chunk.splitlines()[0],
            "guide": guide,
            "source": source,
        })

    return sections


def remove_filler(text):
    """Drop an opening such as 'Customer reports' before comparing meaning."""

    text = text.strip()
    return FILLER.sub("", text) or text


def embedding_text(section):
    """Use the issue and its symptoms, because tickets describe symptoms."""

    symptoms = section_lines(section["document"], "Symptoms")

    if not symptoms:
        return section["document"]

    return ". ".join([remove_filler(section["title"]), *symptoms])


def read_guides(data_path=GUIDES_PATH):
    """Return every section of every guide, without loading the model.

    Identical sections are returned once.
    """

    sections = {}

    for file_path in sorted(Path(data_path).glob("*.txt")):
        try:
            # utf-8-sig drops the mark that some Windows editors add.
            text = file_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as error:
            raise KnowledgeBaseError(
                f"The guide {file_path.name} is not saved as UTF-8. Open it in a "
                "text editor and save it with UTF-8 encoding."
            ) from error

        for index, section in enumerate(parse_guide(text, file_path.name)):
            section["id"] = f"{file_path.stem}_{index}"
            sections.setdefault(section["document"], section)

    return list(sections.values())


def split_query(query):
    """Split a long query into overlapping parts that the model can read."""

    words = query.split()

    if len(words) <= QUERY_WORDS:
        return [query]

    last_start = len(words) - QUERY_WORDS + QUERY_STEP
    return [
        " ".join(words[start:start + QUERY_WORDS])
        for start in range(0, last_start, QUERY_STEP)
    ]


class KnowledgeBase:

    def __init__(
        self, data_path=None, db_path=None, model=None, min_similarity=None
    ):
        import chromadb

        self.min_similarity = (
            configured_threshold() if min_similarity is None else min_similarity
        )

        self.data_path = Path(data_path or GUIDES_PATH)
        self.section_count = 0
        self.client = chromadb.PersistentClient(
            path=str(db_path or PROJECT_ROOT / "data" / "chroma_db")
        )
        self.collection = self.client.get_or_create_collection(
            name="support_knowledge_v2",
            metadata={"hnsw:space": "cosine"}
        )
        self.model = model or load_model()
        self.sorter = None
        self.sorter_lock = threading.Lock()

    def load_documents(self):
        """Bring the search index in line with the text files on disk."""

        sections = {}

        for section in read_guides(self.data_path):
            # Everything stored in the index counts, so any change updates it.
            section["hash"] = hashlib.sha256(
                "\n".join([
                    MODEL_NAME,
                    MODEL_REVISION,
                    section["guide"],
                    section["source"],
                    embedding_text(section),
                    section["document"],
                ]).encode("utf-8")
            ).hexdigest()
            sections[section["id"]] = section

        stored = self.collection.get(include=["metadatas"])
        stored_hashes = {
            item_id: (metadata or {}).get("hash")
            for item_id, metadata in zip(stored["ids"], stored["metadatas"])
        }

        removed = [item_id for item_id in stored_hashes if item_id not in sections]
        if removed:
            self.collection.delete(ids=removed)

        changed = {
            item_id: section
            for item_id, section in sections.items()
            if stored_hashes.get(item_id) != section["hash"]
        }

        if changed:
            texts = [embedding_text(section) for section in changed.values()]

            self.collection.upsert(
                ids=list(changed),
                documents=[section["document"] for section in changed.values()],
                embeddings=self.model.encode(texts).tolist(),
                metadatas=[
                    {key: section[key] for key in ("title", "guide", "source", "hash")}
                    for section in changed.values()
                ]
            )

        self.section_count = len(sections)
        return self.section_count

    def suggest_labels(self, description):
        """Return (category, priority) of similar example tickets, or None."""

        if not description.strip():
            return None

        with self.sorter_lock:
            if self.sorter is None:
                # Takes a few seconds, once for each run of the app.
                try:
                    self.sorter = ExampleSorter(self.model)
                except ExamplesError as error:
                    raise KnowledgeBaseError(str(error)) from error

        return self.sorter.sort(description)

    def search(self, query, limit=3, min_similarity=None):
        """Find relevant documentation, best match first."""

        if min_similarity is None:
            min_similarity = self.min_similarity

        total_documents = self.collection.count()

        if total_documents == 0 or not query.strip():
            return []

        results = self.collection.query(
            query_embeddings=self.model.encode(
                split_query(remove_filler(query))
            ).tolist(),
            n_results=min(limit, total_documents)
        )

        # Keep the closest distance of each section over all parts of the query.
        closest = {}

        for part in zip(
            results["ids"],
            results["documents"],
            results["metadatas"],
            results["distances"],
        ):
            for item_id, document, metadata, distance in zip(*part):
                if item_id not in closest or distance < closest[item_id][2]:
                    closest[item_id] = (document, metadata, distance)

        matches = []

        for document, metadata, distance in sorted(
            closest.values(), key=lambda item: item[2]
        )[:limit]:
            similarity = 1 - distance
            best = matches[0]["similarity"] if matches else similarity

            if similarity < max(min_similarity, best * RELATIVE_CUTOFF):
                continue

            matches.append({
                "document": document,
                "title": metadata["title"],
                "guide": metadata["guide"],
                "source": metadata["source"],
                "similarity": round(similarity, 4),
                "distance": round(distance, 4)
            })

        return matches


if __name__ == "__main__":

    knowledge_base = KnowledgeBase()

    count = knowledge_base.load_documents()

    print(f"Loaded {count} knowledge-base sections.")

    for result in knowledge_base.search(
        "Customer has intermittent internet connection"
    ):
        print(f"\n{result['title']} ({result['source']})")
        print("Similarity:", result["similarity"])
