
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer


class KnowledgeBase:

    def __init__(self):
        self.data_path = Path("data/knowledge_base")

        self.client = chromadb.PersistentClient(
            path="data/chroma_db"
        )

        self.collection = self.client.get_or_create_collection(
            name="support_knowledge"
        )

        self.model = SentenceTransformer(
            "sentence-transformers/all-MiniLM-L6-v2"
        )

    def load_documents(self):
        """Load text documents into the local knowledge base."""

        documents = []
        ids = []

        for file_path in self.data_path.glob("*.txt"):
            content = file_path.read_text(encoding="utf-8")

            chunks = [
                chunk.strip()
                for chunk in content.split("----------------------------------")
                if chunk.strip()
            ]

            for index, chunk in enumerate(chunks):
                documents.append(chunk)
                ids.append(f"{file_path.stem}_{index}")

        if not documents:
            return 0

        embeddings = self.model.encode(documents).tolist()

        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings
        )

        return len(documents)

    def search(self, query, limit=3):
        """Find relevant documentation with distance scores."""

        total_documents = self.collection.count()

        if total_documents == 0:
            return []

        query_embedding = self.model.encode([query]).tolist()

        results = self.collection.query(
            query_embeddings=query_embedding,
            n_results=min(limit, total_documents)
        )

        matches = []

        documents = results.get("documents", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for document, distance in zip(documents, distances):
            matches.append({
                "document": document,
                "distance": round(distance, 4)
            })

        return matches


if __name__ == "__main__":

    knowledge_base = KnowledgeBase()

    count = knowledge_base.load_documents()

    print(f"Loaded {count} knowledge-base sections.")

    results = knowledge_base.search(
        "Customer has intermittent internet connection"
    )

    print("\nSearch results:")

    for result in results:
        print("\nDocument:")
        print(result["document"])
        print("Distance:", result["distance"])
