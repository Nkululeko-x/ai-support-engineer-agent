import hashlib
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Matches below this similarity are treated as unrelated. The value comes from
# the labelled queries in tests/test_search_relevance.py.
MIN_SIMILARITY = 0.35

# Weaker matches are also dropped when they fall far behind the best one.
RELATIVE_CUTOFF = 0.6

SECTION_BREAK = re.compile(r"^-{10,}\s*$", re.M)


def load_model():
    """Load the embedding model from the local cache, or download it once."""

    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(MODEL_NAME, local_files_only=True)
    except Exception:
        return SentenceTransformer(MODEL_NAME)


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


def embedding_text(section):
    """Use the issue and its symptoms, because tickets describe symptoms."""

    symptoms = section_lines(section["document"], "Symptoms")

    if not symptoms:
        return section["document"]

    return ". ".join([section["title"], *symptoms])


class KnowledgeBase:

    def __init__(self, data_path=None, db_path=None, model=None):
        import chromadb

        self.data_path = Path(data_path or PROJECT_ROOT / "data" / "knowledge_base")
        self.client = chromadb.PersistentClient(
            path=str(db_path or PROJECT_ROOT / "data" / "chroma_db")
        )
        self.collection = self.client.get_or_create_collection(
            name="support_knowledge_v2",
            metadata={"hnsw:space": "cosine"}
        )
        self.model = model or load_model()

    def load_documents(self):
        """Bring the search index in line with the text files on disk."""

        sections = {}

        for file_path in sorted(self.data_path.glob("*.txt")):
            text = file_path.read_text(encoding="utf-8")

            for index, section in enumerate(parse_guide(text, file_path.name)):
                section["hash"] = hashlib.sha256(
                    (embedding_text(section) + section["document"]).encode("utf-8")
                ).hexdigest()
                sections[f"{file_path.stem}_{index}"] = section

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

        return len(sections)

    def search(self, query, limit=3, min_similarity=MIN_SIMILARITY):
        """Find relevant documentation, best match first."""

        total_documents = self.collection.count()

        if total_documents == 0 or not query.strip():
            return []

        results = self.collection.query(
            query_embeddings=self.model.encode([query]).tolist(),
            n_results=min(limit, total_documents)
        )

        matches = []

        for document, metadata, distance in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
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
