"""Parse the chapter MCQ PDFs (With_Answers / Without_Answers) into plain dicts.

Light markup is kept so the web pages can show the question faithfully:
  ```\\n...\\n```   code block (Consolas lines)
  `x`             inline code
  ^{x}            superscript   (e.g. 10^{6})
  _{x}            subscript
"""
import re
from pathlib import Path

import pymupdf

PAGE_HEADER = "NEC Computer Engineering Licence Exam"
CODE_FONTS = ("Consolas", "Courier", "Mono")
TICK = "✔"

RE_Q = re.compile(r"^Q(\d+)\.\s+(.*)$", re.S)
RE_OPT = re.compile(r"^\(([a-d])\)\s+(.*)$", re.S)
RE_ANS = re.compile(r"^✔ Answer:\s*\(([a-d])\)\s*(.*)$", re.S)
RE_SUB = re.compile(r"^(\d+\.\d+)\s+(.+)$")


def _is_code_font(font):
    return any(f in font for f in CODE_FONTS)


def _pdf_lines(path):
    """Yield (text, is_code_line) for every visual line, with markup applied."""
    doc = pymupdf.open(path)
    for page in doc:
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                spans = [s for s in line["spans"] if s["text"]]
                if not spans:
                    continue
                main = max(spans, key=lambda s: s["size"])
                base_y, main_size = main["origin"][1], main["size"]
                is_code = all(_is_code_font(s["font"]) or not s["text"].strip() for s in spans)
                parts = []
                for s in spans:
                    t = s["text"]
                    if is_code:
                        parts.append(t)
                    elif s["flags"] & 1 and t.strip():
                        parts.append("^{" + t.strip() + "}")
                    elif s["size"] < main_size * 0.88 and s["origin"][1] > base_y + 0.8 and t.strip():
                        parts.append("_{" + t.strip() + "}")
                    elif _is_code_font(s["font"]) and t.strip():
                        lead = t[: len(t) - len(t.lstrip())]
                        trail = t[len(t.rstrip()):]
                        parts.append(f"{lead}`{t.strip()}`{trail}")
                    else:
                        parts.append(t)
                text = "".join(parts)
                yield (text.rstrip() if is_code else text.strip()), is_code


def _cover_subchapters(lines):
    """Read the 'Sub-chapter / Questions' table on the cover page."""
    subs, started = {}, False
    for text, _ in lines:
        if text == "Questions":
            started = True
            continue
        if not started:
            continue
        if text == PAGE_HEADER:
            break
        m = RE_SUB.match(text)
        if m:
            subs[m.group(1)] = m.group(2).strip()
    return subs


def _join(buf):
    """Join buffered lines; consecutive code lines become one fenced block."""
    out, code = [], []
    for text, is_code in buf:
        if is_code:
            code.append(text)
            continue
        if code:
            out.append("\n```\n" + "\n".join(code) + "\n```\n")
            code = []
        if out and not out[-1].endswith("\n"):
            out.append(" ")
        out.append(text)
    if code:
        out.append("\n```\n" + "\n".join(code) + "\n```")
    return re.sub(r"[ \t]+\n", "\n", "".join(out)).strip()


def parse_mcq_pdf(path):
    path = Path(path)
    lines = list(_pdf_lines(path))
    title_lines = [t for t, _ in lines[:6]]
    chapter_no = None
    m = re.match(r"Chapter_(\d+)_", path.name)
    if m:
        chapter_no = m.group(1)
    # Cover: "CHAPTER 1 · ANSWER BOOK", "01", "<title>", maybe wrapped title, "MCQ Practice Set..."
    title_parts = []
    for t in title_lines[2:]:
        if t.startswith("MCQ Practice Set"):
            break
        title_parts.append(t)
    chapter_title = " ".join(title_parts).strip()

    subs = _cover_subchapters(lines)
    questions, cur, field, buf = [], None, None, []
    sub_code = None
    skip = 0
    in_body = False

    def flush():
        nonlocal buf
        if cur is None or field is None:
            buf = []
            return
        text = _join(buf)
        if field == "q":
            cur["q"] = text
        elif field.startswith("opt_"):
            k = field[4:]
            if text.endswith(TICK):
                text = text[: -len(TICK)].strip()
                cur["tick"] = k
            cur["opts"][k] = text
        elif field == "ans":
            cur["exp"] = text
        buf = []

    for text, is_code in lines:
        if text == PAGE_HEADER:
            skip = 2  # "Chapter N · MCQs" + page number
            in_body = True
            continue
        if skip:
            skip -= 1
            continue
        if not in_body or (not text.strip() and not is_code):
            continue
        if field == "heading":
            if RE_Q.match(text):
                field = None
            else:
                continue  # wrapped remainder of the heading
        m = RE_SUB.match(text) if not is_code else None
        if m and m.group(1) in subs and subs[m.group(1)].startswith(m.group(2).strip()):
            flush()
            sub_code = m.group(1)
            field = "heading"
            continue
        mq = RE_Q.match(text) if not is_code else None
        if mq:
            flush()
            cur = {"n": int(mq.group(1)), "sub": sub_code, "q": "", "opts": {}, "ans": None, "exp": ""}
            questions.append(cur)
            field, buf = "q", [(mq.group(2), False)]
            continue
        mo = RE_OPT.match(text) if not is_code else None
        if mo and field in ("q",) + tuple(f"opt_{c}" for c in "abcd"):
            flush()
            field, buf = "opt_" + mo.group(1), [(mo.group(2), False)]
            continue
        ma = RE_ANS.match(text) if not is_code else None
        if ma:
            flush()
            cur["ans"] = ma.group(1)
            field, buf = "ans", [(ma.group(2), False)]
            continue
        buf.append((text, is_code))
    flush()

    for q in questions:
        q.setdefault("tick", None)
    return {
        "chapter": chapter_no,
        "title": chapter_title,
        "subchapters": subs,
        "questions": questions,
        "file": path.name,
    }


def normalize(text):
    return re.sub(r"[\s`]+|\^\{|_\{|\}", "", text or "").lower()
