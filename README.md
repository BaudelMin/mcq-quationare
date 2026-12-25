# MCQ Practice (Django + Jinja2)

A practice and mock-exam site for the chapter MCQ sets. The source notes folder is set by
`NOTES_DIR` in `mcqsite/settings.py`.

## Run

```
run.bat                       (or: .venv\Scripts\python manage.py runserver)
```

| Page | Address | Login |
|---|---|---|
| Website | http://127.0.0.1:8000/ | `admin` / `admin` |
| Admin panel | http://127.0.0.1:8000/admin/ | `admin` / `admin` |

## Features

- **Practice** by sub-chapter: click an option to see right or wrong, the answer and its explanation.
- **Mock exam** in the NTC pattern from `ntc_computer_syllabus.pdf`: 50 MCQs × 1 mark, 45 minutes,
  −20% of a mark per wrong answer and 0 for unanswered (all adjustable). The exam has a timer
  that submits automatically, a question palette, and answers kept after a page reload. The result
  page shows the score, a per-chapter breakdown, and a review that can show only wrong or unanswered questions.
- **History**, accuracy per sub-chapter, and **search** across all questions.
- The **Admin** panel can edit, deactivate or add questions and inspect every attempt.

## Question bank (3,239 questions)

| Source | Questions |
|---|---|
| Chapters 1–10, `MCQ_With_Answers` PDFs (answers and explanations) | 2,170 |
| New: Chapter 11 Mathematics & Statistics (written from the Chapter 11 notes and supplement B12) | 80 |
| New: NTC Gap Supplement B1–B5 (DSP, communication, telecom, architecture/VLSI, distributed & cloud) | 80 |
| New: NTC Gap Supplement B6–B13 (OS/SE/files, CGI/Java/client-server, cryptography, electronics, EM, control, management) | 88 |
| Past & Model Exam Papers: 30 papers and sections from `MCQ Questions - Collection.pdf` (Nepal Telecom and Lok Sewa, 2065–2082) | 639 |
| Chapter 12 Maths & Statistics practice sets from the NTC notes PDFs (Average, Percentage, Profit & Loss, Ratio & Proportion, Time & Work, Data Interpretation, handwritten Straight Line and Integration notes) | 182 |

Every question in `MCQ_Without_Answers` was matched by its text to its answer and explanation in
`MCQ_With_Answers`, and all 2,170 matched. Any question that fails to match on a future import
is listed in `data/unanswered.json`.

The past papers were transcribed from scans and have no official answer key, so each answer was worked out
and explained. Where an answer is uncertain, its explanation says so. Questions that need a figure, have no
options, or have no single correct option were left out. The data is in `data/collected/mcq_collection.json`. The chapter 12 practice sets keep the notes' own answer
keys, which were all rechecked; the data is in `data/collected/ntc_math_practice.json`.

## Re-importing

```
.venv\Scripts\python manage.py import_mcqs --from-pdf   # re-parse the PDFs, then load
.venv\Scripts\python manage.py import_mcqs              # load data/parsed + data/generated only
```

The import updates questions in place, so exam history is kept. To add new questions, put a JSON
file in `data/generated/` (new questions) or `data/collected/` (questions taken from PDFs) that uses the same
shape as the existing files.
