"""
Tests for the search: splitting notes into passages, matching them and writing the reply.
"""

from unittest.mock import AsyncMock, Mock, patch

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.connection import Base
from app.models import ConversationHistory, KnowledgeChunk, KnowledgeEmbedding, User
from app.services.embedding_service import EmbeddingService
from app.services.rag_ingestion import (
    ChunkingConfig,
    PDFExtractor,
    RAGIngestionService,
    RecursiveCharacterSplitter,
)
from app.services.shared_words import share_a_word
from app.services.technical_reasoning import TechnicalReasoningEngine

QUESTION = "How often do I look after my bike?"

# The text of each note and how similar it is to the question
NOTES = {
    "cycling.md": ("Oil your bike every 200 kilometres.", 0.45),
    "python.md": ("Create one environment per project.", 0.25),
    "git.md": ("Put unfinished work aside with stash.", 0.22),
    "bread.md": ("Feed the starter once a day.", 0.1),
}


def one_page_pdf(*lines):
    """The bytes of a small PDF. Each line is (x, y from the bottom of the page, text)."""
    text = "\n".join(f"BT /F1 11 Tf {x} {y} Td ({line}) Tj ET" for x, y, line in lines)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
        " /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        "<< /Title (Databases) >>",
    ]
    pdf = "%PDF-1.4\n"
    positions = []
    for number, content in enumerate(objects, start=1):
        positions.append(len(pdf))
        pdf += f"{number} 0 obj\n{content}\nendobj\n"
    table = "".join(f"{position:010} 00000 n \n" for position in positions)
    size = len(objects) + 1
    pdf += f"xref\n0 {size}\n0000000000 65535 f \n{table}"
    pdf += f"trailer\n<< /Size {size} /Root 1 0 R /Info 6 0 R >>\nstartxref\n{pdf.index('xref')}\n%%EOF"
    return pdf.encode("ascii")


@pytest.fixture(autouse=True)
def known_similarities(monkeypatch):
    """
    Replace the language model by vectors whose similarity to the question is known.
    Inside a longer text, a note counts only a third, because the rest waters it down.
    """
    monkeypatch.delenv("AURA_ENABLE_LLM_RESPONSES", raising=False)

    def encode(texts):
        vectors = []
        for text in texts:
            similarity = 1.0 if text == QUESTION else 0.0
            for note, value in NOTES.values():
                if note in text:
                    similarity = value if note == text else value / 3
            vectors.append([similarity, np.sqrt(1 - similarity**2)])
        return np.array(vectors, dtype=np.float32)

    with patch.object(EmbeddingService, "encode", side_effect=encode):
        yield


@pytest.fixture
def db():
    """An empty database in memory."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def user(db):
    user = User(email="reader@example.com", username="reader", password_hash="unused")
    db.add(user)
    db.commit()
    return user


def upload(db, user, *names):
    for name in names:
        RAGIngestionService.ingest_text_content(db, user.id, NOTES[name][0], name, "markdown")


def ask(db, user):
    return TechnicalReasoningEngine.process_technical_query(db, user.id, QUESTION)


class TestPassages:
    """Splitting a note into passages and sentences."""

    def test_long_paragraph_is_split_at_sentences(self):
        sentences = [f"Sentence number {i} explains one small idea." for i in range(60)]
        passages = RecursiveCharacterSplitter.split_text("# Title\n\n" + " ".join(sentences))

        assert len(passages) > 1
        assert all(len(passage) <= 512 for passage in passages)
        assert " ".join(passages) == "# Title\n\n" + " ".join(sentences)
        assert all(passage.endswith(".") for passage in passages)
        # The heading stays with the text below it
        assert passages[0].startswith("# Title\n\nSentence number 0")

    def test_short_paragraphs_stay_whole(self):
        paragraphs = [f"Paragraph {i}. " + "It has a few words. " * 10 for i in range(6)]
        passages = RecursiveCharacterSplitter.split_text("\n\n".join(paragraphs))

        for paragraph in paragraphs:
            assert any(paragraph.strip() in passage for passage in passages)

    def test_overlap_repeats_whole_words(self):
        words = [f"word{i}" for i in range(300)]
        passages = RecursiveCharacterSplitter.split_text(" ".join(words), chunk_overlap=50)

        for previous, passage in zip(passages, passages[1:]):
            first_word = passage.split()[0]
            assert first_word in words
            assert first_word in previous.split()

    @pytest.mark.parametrize("size, overlap", [(512, 0), (512, 50), (128, 128), (128, 1024)])
    @pytest.mark.parametrize("text", ["x" * 2000, "a b " * 500, "line\n" * 400])
    def test_no_passage_is_too_long(self, text, size, overlap):
        passages = RecursiveCharacterSplitter.split_text(text, size, overlap)

        assert passages
        assert all(0 < len(passage) <= size for passage in passages)

    def test_empty_text_has_no_passages(self):
        assert RecursiveCharacterSplitter.split_text(" \n\n ") == []

    def test_pdf_paragraphs_and_table_rows(self, tmp_path):
        path = tmp_path / "notes.pdf"
        path.write_bytes(
            one_page_pdf(
                (72, 720, "A primary key identifies"),
                (72, 706, "each row."),
                (72, 620, "Index"),
                (180, 620, "A sorted copy of a column"),
            )
        )

        text, metadata = PDFExtractor.extract_text_with_metadata(str(path))

        assert metadata["title"] == "Databases"
        assert metadata["pages"] == 1
        assert text.strip().split("\n\n") == [
            "[PAGE 1]",
            "A primary key identifies\neach row.",
            "Index A sorted copy of a column",
        ]

    def test_sentences(self):
        passage = "[PAGE 2]\n\nKeys and indexes\n\nA key is unique.\nIs an index\nsorted? Yes."

        assert EmbeddingService.split_sentences(passage) == [
            "Keys and indexes",
            "A key is unique.",
            "Is an index\nsorted?",
        ]

    def test_each_passage_keeps_its_own_vectors(self):
        passages = [" ".join(["This is one sentence."] * (i % 4 + 1)) for i in range(150)]
        lengths = Mock(side_effect=lambda texts: np.array([[len(text), 1] for text in texts]))
        with patch.object(EmbeddingService, "encode", lengths):
            stored = EmbeddingService.encode_passages(passages)

        assert len(stored) == len(passages)
        for passage, data in zip(passages, stored):
            vectors = np.frombuffer(data, dtype=np.float32).reshape(-1, 2)
            assert vectors[0][0] == len(passage)
            assert len(vectors) == 1 + passage.count(".")


class TestReplies:
    """Answering a question from the notes."""

    def test_strong_match_is_quoted_without_the_weaker_ones(self, db, user):
        upload(db, user, *NOTES)
        reply, confidence = ask(db, user)

        assert reply == (
            "## From your notes\n\n"
            "**cycling.md** (similarity 0.45)\n\n"
            "> Oil your bike every 200 kilometres."
        )
        assert confidence == 0.45

    def test_without_a_strong_match_the_closest_passage_gets_a_warning(self, db, user):
        upload(db, user, "git.md", "python.md", "bread.md")
        reply, confidence = ask(db, user)

        assert reply == (
            "## No clear match in your notes\n\n"
            "This passage comes closest, but it may not answer your question.\n\n"
            "**python.md** (similarity 0.25)\n\n"
            "> Create one environment per project."
        )
        assert confidence == 0.25

    @pytest.mark.parametrize("similarity, heading", [
        (0.45, "## No clear match in your notes"),
        (0.55, "## From your notes"),
    ])
    def test_without_a_shared_word_a_passage_must_be_very_similar(
        self, db, user, monkeypatch, similarity, heading
    ):
        monkeypatch.setitem(NOTES, "tyres.md", ("Check the tyre pressure.", similarity))
        upload(db, user, "tyres.md")
        reply, _ = ask(db, user)

        assert reply.startswith(heading)
        assert reply.endswith("> Check the tyre pressure.")

    def test_reply_says_so_if_nothing_matches(self, db, user):
        upload(db, user, "bread.md")
        reply, confidence = ask(db, user)

        assert reply.startswith("I found nothing about this in your notes.")
        assert confidence == 0

    def test_one_fitting_sentence_is_enough(self, db, user):
        text = f"Many people own a bicycle. {NOTES['cycling.md'][0]} It should be dry."
        RAGIngestionService.ingest_text_content(db, user.id, text, "cycling.md", "markdown")
        reply, confidence = ask(db, user)

        assert reply.startswith("## From your notes")
        assert f"> {text}" in reply
        assert confidence == 0.45

    def test_notes_stored_without_sentences_are_still_found(self, db, user):
        upload(db, user, "cycling.md")
        # Older versions stored only the vector of the passage: two float32 numbers here
        embedding = db.query(KnowledgeEmbedding).one()
        embedding.embedding_vector = embedding.embedding_vector[:8]
        db.commit()
        reply, _ = ask(db, user)

        assert "cycling.md" in reply

    def test_long_passage_is_quoted_to_the_end(self, db, user):
        text = NOTES["cycling.md"][0] + " Look after it." * 60 + " The last word is grease."
        RAGIngestionService.ingest_text_content(
            db, user.id, text, "cycling.md", "markdown", ChunkingConfig(chunk_size=2048)
        )
        reply, _ = ask(db, user)

        assert "The last word is grease." in reply

    def test_answer_is_saved_to_the_history(self, db, user):
        upload(db, user, "cycling.md")
        reply, _ = ask(db, user)

        saved = db.query(ConversationHistory).one()
        assert saved.user_message == QUESTION
        assert saved.aura_response == reply
        assert saved.retrieved_knowledge_ids == [db.query(KnowledgeChunk).one().id]


class TestSharedWords:
    """Telling a passage about the question from one that is only similar."""

    @pytest.mark.parametrize("question, passage", [
        ("Where are the packages?", "One package per project."),
        ("How do I store a key?", "Keys are stored in a safe."),
        ("Is it shared?", "All calls share the list."),
        ("How many queries are there?", "A query reads the table."),
        ("What does 403 mean?", "403 stands for no permission."),
        ("Why LOWER(email)?", "`lower(email)` switches the index off."),
    ])
    def test_same_word_in_another_form(self, question, passage):
        assert share_a_word(question, passage)

    @pytest.mark.parametrize("question, passage", [
        ("How long do I boil an egg?", "It should rest as long as you do."),
        ("What time does the library close?", "We meet at that time."),
        ("What is a class?", "Clean glass is clear."),
        ("?", "Any text."),
    ])
    def test_words_without_a_topic_do_not_count(self, question, passage):
        assert not share_a_word(question, passage)


class TestLLMAnswers:
    """Answers written by a language model, which the user has to switch on."""

    @pytest.fixture(autouse=True)
    def switch_on(self, monkeypatch):
        monkeypatch.setenv("AURA_ENABLE_LLM_RESPONSES", "true")

    def test_llm_gets_the_text_around_a_passage(self, db, user):
        text = NOTES["cycling.md"][0] + "\n\nCheck the tyre pressure once a week."
        RAGIngestionService.ingest_text_content(
            db, user.id, text, "cycling.md", "markdown", ChunkingConfig(chunk_size=40)
        )
        llm = Mock(generate=AsyncMock(return_value={"content": "Every 200 kilometres."}))
        with patch("app.services.llm_factory.LLMFactory.get_provider", return_value=llm):
            reply, confidence = ask(db, user)

        assert reply == "Every 200 kilometres."
        assert confidence == 0.45
        assert "Check the tyre pressure" in llm.generate.call_args.kwargs["prompt"]

    def test_passages_are_quoted_if_the_llm_fails(self, db, user):
        upload(db, user, "cycling.md")
        with patch(
            "app.services.llm_factory.LLMFactory.get_provider", side_effect=ValueError("no key")
        ):
            reply, _ = ask(db, user)

        assert "> Oil your bike every 200 kilometres." in reply
