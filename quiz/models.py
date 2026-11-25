from django.conf import settings
from django.db import models


class Chapter(models.Model):
    code = models.CharField(max_length=10, unique=True, help_text="e.g. 01, 11, S1")
    title = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0)
    source = models.CharField(max_length=300, blank=True)
    is_generated = models.BooleanField(
        default=False, help_text="Questions were newly written from the notes (not in the original MCQ files)."
    )

    class Meta:
        ordering = ["order", "code"]

    def __str__(self):
        return f"{self.code}. {self.title}"


class SubChapter(models.Model):
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="subchapters")
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["chapter__order", "order"]
        unique_together = [("chapter", "code")]

    def __str__(self):
        return f"{self.code} {self.title}"


class Question(models.Model):
    ANSWER_CHOICES = [("A", "A"), ("B", "B"), ("C", "C"), ("D", "D")]
    ORIGIN_CHOICES = [
        ("original", "Original MCQ file"),
        ("generated", "New – written from notes"),
        ("manual", "Added in admin"),
    ]

    subchapter = models.ForeignKey(SubChapter, on_delete=models.CASCADE, related_name="questions")
    number = models.PositiveIntegerField(default=0, help_text="Question number in the source file")
    text = models.TextField()
    option_a = models.TextField()
    option_b = models.TextField()
    option_c = models.TextField()
    option_d = models.TextField()
    answer = models.CharField(max_length=1, choices=ANSWER_CHOICES)
    explanation = models.TextField(blank=True)
    origin = models.CharField(max_length=10, choices=ORIGIN_CHOICES, default="manual")
    answer_source = models.CharField(
        max_length=300, blank=True, help_text="Where the answer came from (file name or 'generated')."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["subchapter__chapter__order", "subchapter__order", "number", "id"]

    def __str__(self):
        return f"Q{self.number}: {self.text[:80]}"

    @property
    def chapter(self):
        return self.subchapter.chapter

    @property
    def options(self):
        return [("A", self.option_a), ("B", self.option_b), ("C", self.option_c), ("D", self.option_d)]


class Attempt(models.Model):
    MODE_CHOICES = [("exam", "Mock exam"), ("practice", "Practice")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts")
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default="exam")
    title = models.CharField(max_length=200, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    time_limit_minutes = models.PositiveIntegerField(default=45)
    negative_fraction = models.FloatField(default=0.2)
    mark_per_question = models.FloatField(default=1.0)
    total = models.PositiveIntegerField(default=0)
    correct = models.PositiveIntegerField(default=0)
    wrong = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    score = models.FloatField(default=0)
    # Kept for every exam, even after the per-question answers are pruned.
    chapter_breakdown = models.JSONField(default=list, blank=True)
    details_pruned = models.BooleanField(
        default=False, help_text="Per-question answers were removed (only the latest exams keep them)."
    )

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.user} – {self.title or self.get_mode_display()} ({self.started_at:%Y-%m-%d %H:%M})"

    @property
    def is_submitted(self):
        return self.submitted_at is not None

    @property
    def max_score(self):
        return self.total * self.mark_per_question

    @property
    def percent(self):
        return round(100 * self.score / self.max_score, 1) if self.max_score else 0

    def grade(self):
        """Score the attempt with the NTC rule: +1 right, −20% wrong, 0 unanswered."""
        answers = list(self.answers.select_related("question__subchapter__chapter"))
        rows = {}
        for a in answers:
            ch = a.question.subchapter.chapter
            row = rows.setdefault(ch.code, {"code": ch.code, "title": ch.title, "total": 0, "right": 0, "wrong": 0})
            row["total"] += 1
            if a.is_correct:
                row["right"] += 1
            elif a.chosen:
                row["wrong"] += 1
        self.chapter_breakdown = list(rows.values())
        self.total = len(answers)
        self.correct = sum(1 for a in answers if a.chosen and a.chosen == a.question.answer)
        self.skipped = sum(1 for a in answers if not a.chosen)
        self.wrong = self.total - self.correct - self.skipped
        self.score = round(
            self.correct * self.mark_per_question
            - self.wrong * self.mark_per_question * self.negative_fraction,
            2,
        )


KEEP_DETAILS_FOR_LATEST = 5


def prune_attempt_details(user, keep=KEEP_DETAILS_FOR_LATEST):
    """Keep per-question answers only for the user's latest `keep` submitted exams.

    Older exams keep their result (score, counts, chapter breakdown) but lose their answers.
    """
    old = list(
        Attempt.objects.filter(user=user, submitted_at__isnull=False, details_pruned=False)
        .order_by("-submitted_at", "-pk")
        .values_list("pk", flat=True)[keep:]
    )
    if old:
        AttemptAnswer.objects.filter(attempt_id__in=old).delete()
        Attempt.objects.filter(pk__in=old).update(details_pruned=True)
    return len(old)


class AttemptAnswer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    position = models.PositiveIntegerField(default=0)
    chosen = models.CharField(max_length=1, blank=True, choices=Question.ANSWER_CHOICES)

    class Meta:
        ordering = ["position"]
        unique_together = [("attempt", "question")]

    @property
    def is_correct(self):
        return bool(self.chosen) and self.chosen == self.question.answer
