import random

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import (
    KEEP_DETAILS_FOR_LATEST,
    Attempt,
    AttemptAnswer,
    Chapter,
    Question,
    SubChapter,
    prune_attempt_details,
)

PRACTICE_PAGE_SIZE = 20


def _active():
    return Question.objects.filter(is_active=True)


@login_required
def home(request):
    chapters = Chapter.objects.annotate(
        n=Count("subchapters__questions", filter=Q(subchapters__questions__is_active=True))
    )
    attempts = request.user.attempts.filter(submitted_at__isnull=False)[:5]
    totals = {
        "questions": _active().count(),
        "original": _active().filter(origin="original").count(),
        "generated": _active().filter(origin="generated").count(),
        "attempts": request.user.attempts.filter(submitted_at__isnull=False).count(),
    }
    return render(request, "quiz/home.html", {"chapters": chapters, "attempts": attempts, "totals": totals})


@login_required
def chapter_detail(request, code):
    chapter = get_object_or_404(Chapter, code=code)
    subs = chapter.subchapters.annotate(n=Count("questions", filter=Q(questions__is_active=True)))
    # Per-subchapter accuracy from the user's submitted attempts
    stats = {}
    for row in (
        AttemptAnswer.objects.filter(
            attempt__user=request.user, attempt__submitted_at__isnull=False, question__subchapter__chapter=chapter
        )
        .values("question__subchapter", "chosen", "question__answer")
    ):
        s = stats.setdefault(row["question__subchapter"], {"seen": 0, "right": 0})
        s["seen"] += 1
        s["right"] += int(bool(row["chosen"]) and row["chosen"] == row["question__answer"])
    return render(request, "quiz/chapter.html", {"chapter": chapter, "subs": subs, "stats": stats})


@login_required
def practice(request, sub_id):
    sub = get_object_or_404(SubChapter.objects.select_related("chapter"), pk=sub_id)
    qs = _active().filter(subchapter=sub)
    page = Paginator(qs, PRACTICE_PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "quiz/practice.html", {"sub": sub, "chapter": sub.chapter, "page": page})


@login_required
def search(request):
    term = request.GET.get("q", "").strip()
    page = None
    if term:
        qs = _active().filter(
            Q(text__icontains=term) | Q(option_a__icontains=term) | Q(option_b__icontains=term)
            | Q(option_c__icontains=term) | Q(option_d__icontains=term) | Q(explanation__icontains=term)
        ).select_related("subchapter__chapter")
        page = Paginator(qs, PRACTICE_PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "quiz/search.html", {"term": term, "page": page})


@login_required
def exam_new(request):
    chapters = Chapter.objects.prefetch_related("subchapters").annotate(
        n=Count("subchapters__questions", filter=Q(subchapters__questions__is_active=True))
    )
    defaults = {
        "count": settings.EXAM_DEFAULT_QUESTIONS,
        "minutes": settings.EXAM_DEFAULT_MINUTES,
        "negative": int(settings.EXAM_NEGATIVE_FRACTION * 100),
    }
    if request.method == "POST":
        sub_ids = [int(x) for x in request.POST.getlist("sub") if x.isdigit()]
        try:
            count = max(1, min(200, int(request.POST.get("count", defaults["count"]))))
            minutes = max(1, min(300, int(request.POST.get("minutes", defaults["minutes"]))))
            negative = max(0, min(100, int(request.POST.get("negative", defaults["negative"]))))
        except ValueError:
            messages.error(request, "Please enter whole numbers for the exam settings.")
            return redirect("exam_new")
        pool = _active()
        if sub_ids:
            pool = pool.filter(subchapter_id__in=sub_ids)
        ids = list(pool.values_list("id", flat=True))
        if not ids:
            messages.error(request, "No questions match that selection.")
            return redirect("exam_new")
        picked = random.sample(ids, min(count, len(ids)))
        if sub_ids:
            names = SubChapter.objects.filter(id__in=sub_ids).select_related("chapter")
            chap_codes = sorted({s.chapter.code for s in names})
            title = "Mock exam – Ch " + ", ".join(chap_codes) if len(chap_codes) <= 4 else "Mock exam – mixed chapters"
        else:
            title = "Mock exam – all chapters"
        attempt = Attempt.objects.create(
            user=request.user,
            mode="exam",
            title=title,
            time_limit_minutes=minutes,
            negative_fraction=negative / 100,
            mark_per_question=settings.EXAM_MARK_PER_QUESTION,
            total=len(picked),
        )
        AttemptAnswer.objects.bulk_create(
            [AttemptAnswer(attempt=attempt, question_id=qid, position=i + 1) for i, qid in enumerate(picked)]
        )
        return redirect("exam_take", attempt.pk)
    preselect = request.GET.get("chapter")
    return render(request, "quiz/exam_new.html", {"chapters": chapters, "defaults": defaults, "preselect": preselect})


def _own_attempt(request, pk):
    attempt = get_object_or_404(Attempt, pk=pk)
    if attempt.user_id != request.user.pk and not request.user.is_staff:
        raise Http404
    return attempt


@login_required
def exam_take(request, pk):
    attempt = _own_attempt(request, pk)
    if attempt.is_submitted:
        return redirect("exam_result", attempt.pk)
    answers = attempt.answers.select_related("question__subchapter__chapter")
    if request.method == "POST":
        for a in answers:
            choice = request.POST.get(f"q{a.pk}", "").upper()
            a.chosen = choice if choice in "ABCD" and choice else ""
        AttemptAnswer.objects.bulk_update(answers, ["chosen"])
        attempt.submitted_at = timezone.now()
        attempt.grade()
        attempt.save()
        prune_attempt_details(attempt.user)
        return redirect("exam_result", attempt.pk)
    elapsed = (timezone.now() - attempt.started_at).total_seconds()
    remaining = max(0, int(attempt.time_limit_minutes * 60 - elapsed))
    return render(request, "quiz/exam_take.html", {"attempt": attempt, "answers": answers, "remaining": remaining})


@login_required
def exam_result(request, pk):
    attempt = _own_attempt(request, pk)
    if not attempt.is_submitted:
        return redirect("exam_take", attempt.pk)
    show = request.GET.get("show", "all")
    answers = list(attempt.answers.select_related("question__subchapter__chapter"))
    if show == "wrong":
        answers = [a for a in answers if a.chosen and not a.is_correct]
    elif show == "skipped":
        answers = [a for a in answers if not a.chosen]
    duration = (attempt.submitted_at - attempt.started_at).total_seconds() // 60
    return render(
        request,
        "quiz/exam_result.html",
        {
            "attempt": attempt,
            "answers": answers,
            "by_chapter": attempt.chapter_breakdown,
            "show": show,
            "duration": int(duration),
            "keep": KEEP_DETAILS_FOR_LATEST,
        },
    )


@login_required
def history(request):
    attempts = request.user.attempts.all()
    return render(request, "quiz/history.html", {"attempts": attempts, "keep": KEEP_DETAILS_FOR_LATEST})
