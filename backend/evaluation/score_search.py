"""
Score the search: how often does it find the passage that answers a question?

The script loads the notes in evaluation/notes into a temporary database, asks every
question in questions.csv and counts the results. It uses the app's own code and never
touches your real database.

Run it from the backend folder:

    python evaluation/score_search.py                       # the score
    python evaluation/score_search.py --misses              # also list what went wrong
    python evaluation/score_search.py --code ../old/backend # score another version
    python evaluation/score_search.py --questions evaluation/new_questions.csv

How to read questions.csv:
- file and answer say where the answer is. A result counts only if it comes from that
  file and contains that text. Questions without a file have no answer in the notes.
- half: settings such as the cut-off may be chosen by looking at the "tune" half only.
  The "check" half then shows how the search does on questions it was not adjusted to.

new_questions.csv has 62 more questions. They played no part in choosing the settings.
"""

import argparse
import csv
import logging
import os
import secrets
import sys
import tempfile
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
HALVES = ("tune", "check")


def squeeze(text: str) -> str:
    """Lower case and single spaces, so that line breaks don't hide an answer."""
    return " ".join(text.lower().split())


def load_questions(path: Path) -> list:
    with open(path, encoding="utf-8", newline="") as handle:
        questions = list(csv.DictReader(handle))
    for row in questions:
        if row["half"] not in HALVES:
            raise SystemExit(f"Unknown half for: {row['question']}")
        if row["answer"] and squeeze(row["answer"]) in squeeze(row["question"]):
            raise SystemExit(f"The question gives its answer away: {row['question']}")
    return questions


def score(questions: list) -> None:
    """Ask every question and store the outcome in its row."""
    from app.database.connection import SessionLocal, init_db
    from app.models import KnowledgeChunk, User
    from app.services.knowledge_service import KnowledgeService
    from app.services.rag_ingestion import PDFExtractor, RAGIngestionService
    from app.services.technical_reasoning import TechnicalReasoningEngine

    init_db()
    db = SessionLocal()
    user = User(email="score@example.com", username="score", password_hash="unused")
    db.add(user)
    db.commit()

    notes = {}
    for path in sorted((HERE / "notes").iterdir()):
        if path.suffix == ".pdf":
            text, _ = PDFExtractor.extract_text_with_metadata(str(path))
            RAGIngestionService.ingest_pdf(db, user.id, str(path), path.name)
        elif path.suffix == ".md":
            text = path.read_text(encoding="utf-8")
            RAGIngestionService.ingest_text_content(db, user.id, text, path.name, "markdown")
        else:
            continue
        notes[path.name] = squeeze(text)

    for row in questions:
        if row["file"] and squeeze(row["answer"]) not in notes.get(row["file"], ""):
            raise SystemExit(f"{row['file']} doesn't contain the answer to: {row['question']}")

    for row in questions:
        results = KnowledgeService.semantic_search(db, user.id, row["question"], top_k=3)
        reply, _ = TechnicalReasoningEngine.process_technical_query(
            db, user.id, row["question"]
        )
        reply = squeeze(reply.replace("\n> ", "\n"))  # without the marks of a quotation
        hits = []
        for result in results:
            passage = db.get(KnowledgeChunk, str(result.chunk_id)).chunk_text
            hits.append(
                result.file_name == row["file"] and squeeze(row["answer"]) in squeeze(passage)
            )
        row["first"] = bool(hits) and hits[0]
        row["top3"] = any(hits)
        row["quoted"] = (
            bool(row["file"])
            and row["file"] in reply
            and squeeze(row["answer"]) in reply
        )
        row["words"] = len(reply.split())
        # Versions without this warning present every result as an answer.
        row["as_answer"] = bool(results) and "no clear match in your notes" not in reply
        row["with_warning"] = bool(results) and not row["as_answer"]
        row["found"] = ", ".join(
            f"{result.file_name} {result.similarity_score:.2f}" for result in results
        )
    db.close()


def print_table(questions: list) -> None:
    def cell(rows: list, key: str) -> str:
        if not rows:
            return "-"
        total = sum(row[key] for row in rows)
        return f"{total / len(rows):.0f}" if key == "words" else f"{total} of {len(rows)}"

    answered = [row for row in questions if row["file"]]
    unanswered = [row for row in questions if not row["file"]]
    lines = [
        ("Questions that a note answers", None, None),
        ("  right passage first", answered, "first"),
        ("  right passage in the top three", answered, "top3"),
        ("  the reply quotes the answer", answered, "quoted"),
        ("  words in a reply, on average", answered, "words"),
        ("Questions that no note answers", None, None),
        ("  a note is shown as if it did", unanswered, "as_answer"),
        ("  the closest note, with a warning", unanswered, "with_warning"),
    ]
    print(f"{'':38}{'tune half':>12}{'check half':>12}{'all':>12}")
    for label, rows, key in lines:
        if rows is None:
            print(label)
            continue
        cells = [cell([row for row in rows if row["half"] == half], key) for half in HALVES]
        cells.append(cell(rows, key))
        print(f"{label:38}" + "".join(f"{value:>12}" for value in cells))


def print_misses(questions: list) -> None:
    print("\nAnswers that the reply does not quote:")
    for row in questions:
        if row["file"] and not row["quoted"]:
            print(f"  [{row['half']}] {row['question']} -> {row['file']}, got: {row['found'] or 'nothing'}")
    print("\nNo note answers these, but the reply shows one as if it did:")
    for row in questions:
        if not row["file"] and row["as_answer"]:
            print(f"  [{row['half']}] {row['question']} -> {row['found']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the search with the test questions.")
    parser.add_argument("--misses", action="store_true", help="list the questions that went wrong")
    parser.add_argument("--code", type=Path, default=HERE.parent, help="backend folder to score")
    parser.add_argument(
        "--questions", type=Path, default=HERE / "questions.csv", help="file with the questions"
    )
    args = parser.parse_args()

    questions = load_questions(args.questions)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        # These settings have to be in place before the app is imported.
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(folder, 'score.db').as_posix()}"
        os.environ["SECRET_KEY"] = secrets.token_hex(32)
        os.environ["AURA_ENABLE_LLM_RESPONSES"] = "false"
        sys.path.insert(0, str(args.code.resolve()))
        warnings.filterwarnings("ignore")
        logging.disable(logging.WARNING)
        score(questions)

    print_table(questions)
    if args.misses:
        print_misses(questions)


if __name__ == "__main__":
    main()
