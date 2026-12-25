"""Import MCQs into the database.

  python manage.py import_mcqs --from-pdf   # re-parse the PDFs in settings.NOTES_DIR into data/parsed/
  python manage.py import_mcqs              # load data/parsed, data/generated and data/collected JSON into the DB

For every chapter, questions in MCQ_Without_Answers are matched to MCQ_With_Answers
by question text, so each practice-book question gets its answer and explanation.
A question with no match is written to data/unanswered.json for review instead of being
imported without an answer.
"""
import json
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from quiz.models import Chapter, Question, SubChapter


class Command(BaseCommand):
    help = "Parse MCQ PDFs (optional) and load all MCQs into the database."

    def add_arguments(self, parser):
        parser.add_argument("--from-pdf", action="store_true", help="Re-parse the source PDFs first.")
        parser.add_argument("--notes-dir", default=None, help="Override settings.NOTES_DIR.")

    def handle(self, *args, **opts):
        data_dir = Path(settings.DATA_DIR)
        if opts["from_pdf"]:
            self.parse_pdfs(Path(opts["notes_dir"] or settings.NOTES_DIR), data_dir)
        self.load(data_dir)

    # ------------------------------------------------------------------ parsing
    def parse_pdfs(self, notes_dir, data_dir):
        from quiz.pdf_parser import normalize, parse_mcq_pdf

        out_dir = data_dir / "parsed"
        out_dir.mkdir(parents=True, exist_ok=True)
        unanswered = []
        for with_pdf in sorted((notes_dir / "MCQ_With_Answers").glob("Chapter_*_MCQ_With_Answers.pdf")):
            parsed = parse_mcq_pdf(with_pdf)
            by_text = {normalize(q["q"]): q for q in parsed["questions"]}
            wo_pdf = notes_dir / "MCQ_Without_Answers" / with_pdf.name.replace("With_Answers", "Without_Answers")
            matched = 0
            if wo_pdf.exists():
                wo = parse_mcq_pdf(wo_pdf)
                for q in wo["questions"]:
                    hit = by_text.get(normalize(q["q"]))
                    if hit:
                        hit["practice_book_no"] = q["n"]
                        matched += 1
                    else:
                        unanswered.append({"file": wo_pdf.name, **q})
                self.stdout.write(
                    f"{with_pdf.name}: {len(parsed['questions'])} questions; "
                    f"{matched}/{len(wo['questions'])} practice-book questions matched to an answer"
                )
            parsed["answer_file"] = with_pdf.name
            parsed["practice_file"] = wo_pdf.name if wo_pdf.exists() else ""
            (out_dir / f"chapter_{parsed['chapter']}.json").write_text(
                json.dumps(parsed, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        (data_dir / "unanswered.json").write_text(json.dumps(unanswered, ensure_ascii=False, indent=1), encoding="utf-8")
        if unanswered:
            self.stdout.write(self.style.WARNING(f"{len(unanswered)} questions had no answer: see data/unanswered.json"))
        else:
            self.stdout.write(self.style.SUCCESS("Every question in MCQ_Without_Answers has an answer."))

    # ------------------------------------------------------------------ loading
    @transaction.atomic
    def load(self, data_dir):
        total = 0
        for path in sorted((data_dir / "parsed").glob("chapter_*.json")):
            d = json.loads(path.read_text(encoding="utf-8"))
            chapter, _ = Chapter.objects.update_or_create(
                code=d["chapter"],
                defaults={
                    "title": d["title"],
                    "order": int(d["chapter"]),
                    "source": f"{d.get('answer_file', '')} / {d.get('practice_file', '')}".strip(" /"),
                    "is_generated": False,
                },
            )
            subs = {}
            for i, (code, title) in enumerate(d["subchapters"].items()):
                subs[code], _ = SubChapter.objects.update_or_create(
                    chapter=chapter, code=code, defaults={"title": title, "order": i}
                )
            for q in d["questions"]:
                self.upsert(subs[q["sub"]], q["n"], q, "original", d.get("answer_file", ""))
            total += len(d["questions"])
            self.stdout.write(f"Loaded chapter {chapter.code}: {len(d['questions'])} questions")

        for order, path in enumerate(sorted((data_dir / "generated").glob("*.json")), start=1):
            n = self.load_flat(path, 100 + order, is_generated=True, origin="generated",
                               answer_source=f"generated ({path.name})")
            total += n
            self.stdout.write(f"Loaded {path.name}: {n} new questions")

        # Questions collected from PDFs (past papers, notes practice sets): real questions, not newly written.
        for order, path in enumerate(sorted((data_dir / "collected").glob("*.json")), start=1):
            n = self.load_flat(path, 200 + order, is_generated=False, origin="original",
                               answer_source=f"worked out ({path.name})")
            total += n
            self.stdout.write(f"Loaded {path.name}: {n} collected questions")

        self.stdout.write(self.style.SUCCESS(f"Done. {total} questions loaded; {Question.objects.count()} in DB."))

    def load_flat(self, path, default_order, *, is_generated, origin, answer_source):
        """Load a {code, title, source, questions:[{sub, q, opts, ans, exp}]} file; returns the question count.

        `sub` is "<code>. <title>" (e.g. "B1. Signals ..."); questions are numbered within each sub-chapter.
        """
        d = json.loads(path.read_text(encoding="utf-8"))
        chapter, _ = Chapter.objects.update_or_create(
            code=d["code"],
            defaults={
                "title": d["title"],
                "order": int(d["code"]) if d["code"].isdigit() else default_order,
                "source": d.get("source", path.name),
                "is_generated": is_generated,
            },
        )
        subs, numbers = {}, {}
        for q in d["questions"]:
            if q["sub"] not in subs:
                m = re.match(r"^(\S+?)\.?\s+(.*)$", q["sub"])
                code, title = (m.group(1), m.group(2)) if m else (str(len(subs) + 1), q["sub"])
                subs[q["sub"]], _ = SubChapter.objects.update_or_create(
                    chapter=chapter, code=code, defaults={"title": title, "order": len(subs)}
                )
            sub = subs[q["sub"]]
            numbers[sub.pk] = numbers.get(sub.pk, 0) + 1
            self.upsert(sub, numbers[sub.pk], q, origin, answer_source)
        return len(d["questions"])

    def upsert(self, sub, number, q, origin, answer_source):
        Question.objects.update_or_create(
            subchapter=sub,
            number=number,
            origin=origin,
            defaults={
                "text": q["q"],
                "option_a": q["opts"]["a"],
                "option_b": q["opts"]["b"],
                "option_c": q["opts"]["c"],
                "option_d": q["opts"]["d"],
                "answer": q["ans"].upper(),
                "explanation": q.get("exp", ""),
                "answer_source": answer_source,
            },
        )
