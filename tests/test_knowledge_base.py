import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules.knowledge_base import (
    DEFAULT_MIN_SIMILARITY,
    PROJECT_ROOT,
    QUERY_WORDS,
    KnowledgeBase,
    KnowledgeBaseError,
    configured_threshold,
    parse_guide,
    read_guides,
    remove_filler,
    section_lines,
    split_query,
)
from tests.fakes import GUIDE, FakeModel


class TestGuides(unittest.TestCase):

    def test_parse_guide(self):
        sections = parse_guide(GUIDE, "guide.txt")
        self.assertEqual(
            [item["title"] for item in sections],
            ["Intermittent internet connection", "Disk full"],
        )
        self.assertEqual(sections[1]["guide"], "Test guide")
        self.assertNotIn("TEST GUIDE", sections[0]["document"])

    def test_remove_filler(self):
        cases = {
            "Customer has intermittent connection": "intermittent connection",
            "The customer reports that WiFi is slow": "WiFi is slow",
            "Customers are reporting an outage": "an outage",
            "Router is slow": "Router is slow",
            "Customer": "Customer",
        }
        for text, expected in cases.items():
            self.assertEqual(remove_filler(text), expected)

    def test_section_lines(self):
        document = parse_guide(GUIDE, "guide.txt")[0]["document"]
        self.assertEqual(
            section_lines(document, "Customer steps"),
            ["Note when the connection drops.", "Restart the router."],
        )
        self.assertEqual(section_lines(document, "Missing"), [])

    def test_every_real_guide_section_is_complete(self):
        titles = []

        for path in (PROJECT_ROOT / "data" / "knowledge_base").glob("*.txt"):
            for section in parse_guide(path.read_text(encoding="utf-8"), path.name):
                titles.append(section["title"])
                self.assertTrue(section["document"].startswith("Issue:"), path.name)
                for heading in (
                    "Symptoms",
                    "Possible causes",
                    "Diagnostic checks",
                    "Troubleshooting steps",
                    "Escalation",
                ):
                    self.assertTrue(
                        section_lines(section["document"], heading),
                        f"{section['title']}: {heading}",
                    )

        self.assertEqual(len(titles), len(set(titles)))
        self.assertGreaterEqual(len(titles), 25)


    def test_long_queries_are_split_without_losing_words(self):
        self.assertEqual(split_query("short query"), ["short query"])

        for count in (QUERY_WORDS + 1, 500):
            words = [f"w{number}" for number in range(count)]
            parts = [part.split() for part in split_query(" ".join(words))]
            self.assertLessEqual(max(map(len, parts)), QUERY_WORDS)
            self.assertEqual({word for part in parts for word in part}, set(words))


class TestIndex(unittest.TestCase):

    def setUp(self):
        # Chroma keeps its files open on Windows until the process ends.
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.guides = Path(folder.name) / "guides"
        self.guides.mkdir()
        (self.guides / "guide.txt").write_text(GUIDE, encoding="utf-8")
        self.model = FakeModel()
        self.knowledge_base = KnowledgeBase(
            self.guides, Path(folder.name) / "db", self.model
        )

    def test_search_returns_source(self):
        self.assertEqual(self.knowledge_base.load_documents(), 2)
        results = self.knowledge_base.search("no space left on device")
        self.assertEqual(results[0]["title"], "Disk full")
        self.assertEqual(results[0]["source"], "guide.txt")
        self.assertAlmostEqual(
            results[0]["similarity"] + results[0]["distance"], 1, places=3
        )

    def test_unrelated_and_empty_queries_return_nothing(self):
        self.knowledge_base.load_documents()
        self.assertEqual(self.knowledge_base.search("pizza recipe"), [])
        self.assertEqual(self.knowledge_base.search("   "), [])

    def test_threshold_can_be_changed(self):
        self.knowledge_base.load_documents()
        query = "disk is almost full today"
        score = self.knowledge_base.search(query, min_similarity=0)[0]["similarity"]

        self.knowledge_base.min_similarity = score - 0.01
        self.assertEqual(len(self.knowledge_base.search(query)), 1)
        self.knowledge_base.min_similarity = score + 0.01
        self.assertEqual(self.knowledge_base.search(query), [])

    def test_threshold_from_environment(self):
        for value, expected in (("", DEFAULT_MIN_SIMILARITY), ("0.5", 0.5)):
            with patch.dict("os.environ", KB_MIN_SIMILARITY=value):
                self.assertEqual(configured_threshold(), expected)

        for value in ("high", "35", "-1", "nan"):
            with (
                self.subTest(value=value),
                patch.dict("os.environ", KB_MIN_SIMILARITY=value),
                self.assertRaises(ValueError),
            ):
                configured_threshold()

    def test_missing_guides_folder(self):
        self.knowledge_base.data_path = self.guides / "missing"
        self.assertEqual(self.knowledge_base.load_documents(), 0)
        self.assertEqual(self.knowledge_base.search("disk full"), [])
        self.assertEqual(read_guides(self.guides / "missing"), [])

    def test_search_before_loading(self):
        self.assertEqual(self.knowledge_base.search("disk"), [])

    def test_unchanged_guides_are_not_embedded_again(self):
        self.knowledge_base.load_documents()
        self.knowledge_base.load_documents()
        self.assertEqual(self.model.encoded, 2)

    def test_problem_at_the_end_of_a_long_ticket_is_found(self):
        self.knowledge_base.load_documents()
        query = "hello " * 400 + "no space left on device " * 10
        results = self.knowledge_base.search(query)
        self.assertEqual([item["title"] for item in results], ["Disk full"])

    def test_renamed_guide_is_updated(self):
        self.knowledge_base.load_documents()
        (self.guides / "guide.txt").write_text(
            GUIDE.replace("TEST GUIDE", "RENAMED GUIDE"), encoding="utf-8"
        )
        self.knowledge_base.load_documents()
        result = self.knowledge_base.search("no space left on device")[0]
        self.assertEqual(result["guide"], "Renamed guide")

    def test_identical_guides_are_indexed_once(self):
        (self.guides / "second.txt").write_text(GUIDE, encoding="utf-8")
        self.assertEqual(self.knowledge_base.load_documents(), 2)
        self.assertEqual(len(read_guides(self.guides)), 2)

    def test_byte_order_mark_is_ignored(self):
        (self.guides / "guide.txt").write_text(GUIDE, encoding="utf-8-sig")
        self.assertEqual(read_guides(self.guides)[0]["guide"], "Test guide")

    def test_guide_with_another_encoding_is_named(self):
        (self.guides / "old.txt").write_bytes("Issue: Caf\u00e9".encode("cp1252"))
        with self.assertRaisesRegex(KnowledgeBaseError, "old.txt"):
            self.knowledge_base.load_documents()

    def test_removed_guides_leave_the_index(self):
        self.knowledge_base.load_documents()
        (self.guides / "guide.txt").unlink()
        self.assertEqual(self.knowledge_base.load_documents(), 0)
        self.assertEqual(self.knowledge_base.search("disk full"), [])


if __name__ == "__main__":
    unittest.main()
