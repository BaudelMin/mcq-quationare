from django.contrib import admin

from .models import Attempt, AttemptAnswer, Chapter, Question, SubChapter

admin.site.site_header = "MCQ Practice – Admin"
admin.site.site_title = "MCQ Admin"
admin.site.index_title = "Manage chapters, questions and attempts"


class SubChapterInline(admin.TabularInline):
    model = SubChapter
    extra = 0


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "order", "is_generated", "question_count")
    list_filter = ("is_generated",)
    inlines = [SubChapterInline]

    @admin.display(description="Questions")
    def question_count(self, obj):
        return Question.objects.filter(subchapter__chapter=obj).count()


@admin.register(SubChapter)
class SubChapterAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "chapter", "order")
    list_filter = ("chapter",)


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("id", "short_text", "subchapter", "number", "answer", "origin", "is_active")
    list_filter = ("origin", "is_active", "answer", "subchapter__chapter", "subchapter")
    search_fields = ("text", "option_a", "option_b", "option_c", "option_d", "explanation")
    list_editable = ("answer", "is_active")
    list_per_page = 50
    autocomplete_fields = ()
    fieldsets = (
        (None, {"fields": ("subchapter", "number", "text")}),
        ("Options", {"fields": ("option_a", "option_b", "option_c", "option_d", "answer")}),
        ("Explanation", {"fields": ("explanation",)}),
        ("Meta", {"fields": ("origin", "answer_source", "is_active")}),
    )

    @admin.display(description="Question")
    def short_text(self, obj):
        return obj.text[:90]


class AttemptAnswerInline(admin.TabularInline):
    model = AttemptAnswer
    extra = 0
    fields = ("position", "question", "chosen", "correct_answer")
    readonly_fields = ("position", "question", "chosen", "correct_answer")
    can_delete = False

    @admin.display(description="Correct")
    def correct_answer(self, obj):
        return obj.question.answer


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "title", "mode", "started_at", "submitted_at", "total", "correct", "wrong", "skipped", "score")
    list_filter = ("mode", "user")
    inlines = [AttemptAnswerInline]
