"""Quiz, Question, QuizAttempt, Assignment, and AssignmentSubmission models."""

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone

from core.storage import private_storage, unique_upload_path
from core.validators import validate_document_file
from courses.models import Course, Lesson


class Quiz(models.Model):
    """Assessment quiz belonging to a course."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='quizzes')
    lesson = models.ForeignKey(
        Lesson,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='quizzes',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_quizzes',
    )
    time_limit_minutes = models.PositiveSmallIntegerField(default=20, validators=[MinValueValidator(1)])
    passing_score = models.PositiveSmallIntegerField(
        default=60,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    max_attempts = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1)])
    is_published = models.BooleanField(default=True, db_index=True)
    is_ai_generated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Quizzes'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.course.title})'

    @property
    def total_points(self):
        return self.questions.aggregate(total=models.Sum('points'))['total'] or 0


class Question(models.Model):
    """Four-option multiple choice question with answer explanation."""

    class Option(models.TextChoices):
        A = 'A', 'Option A'
        B = 'B', 'Option B'
        C = 'C', 'Option C'
        D = 'D', 'Option D'

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    prompt = models.TextField()
    option_a = models.CharField(max_length=400)
    option_b = models.CharField(max_length=400)
    option_c = models.CharField(max_length=400)
    option_d = models.CharField(max_length=400)
    correct_option = models.CharField(max_length=1, choices=Option.choices, default=Option.A)
    explanation = models.TextField(blank=True)
    topic_tag = models.CharField(max_length=120, blank=True, default='General')
    points = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f'Q{self.order}: {self.prompt[:60]}'

    def get_option_text(self, code):
        mapping = {
            'A': self.option_a,
            'B': self.option_b,
            'C': self.option_c,
            'D': self.option_d,
        }
        return mapping.get(code, '')


class QuizAttempt(models.Model):
    """Records a student's automated quiz evaluation and answer breakdown."""

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='quiz_attempts',
    )
    score = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_points = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    passed = models.BooleanField(default=False)
    answers = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-completed_at']

    def __str__(self):
        return f'{self.student.display_name} - {self.quiz.title} ({self.percentage}%)'


class Assignment(models.Model):
    """Course assignment created by a teacher."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='assignments')
    title = models.CharField(max_length=200)
    description = models.TextField()
    instructions = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_assignments',
    )
    due_date = models.DateTimeField()
    max_marks = models.PositiveSmallIntegerField(default=100, validators=[MinValueValidator(1)])
    attachment = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('assignment_attachments'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    assigned_students = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='targeted_assignments',
        help_text='Optional: leave blank to assign to all enrolled students in the course.',
    )
    allow_resubmit_before_deadline = models.BooleanField(default=True)
    allow_late_submission = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['due_date']

    def __str__(self):
        return f'{self.title} ({self.course.title})'

    @property
    def is_overdue(self):
        return timezone.now() > self.due_date


class AssignmentSubmission(models.Model):
    """Student submission for an assignment and teacher evaluation."""

    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Submitted (Pending Review)'
        GRADED = 'graded', 'Graded'
        RESUBMIT = 'resubmit', 'Returned for Correction'

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assignment_submissions',
    )
    submission_text = models.TextField(blank=True)
    student_comment = models.CharField(max_length=500, blank=True)
    file = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('assignment_submissions'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    graded_file = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('assignment_graded'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    is_late = models.BooleanField(default=False)
    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='graded_submissions',
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('assignment', 'student')
        ordering = ['-submitted_at']

    def __str__(self):
        return f'{self.student.display_name} -> {self.assignment.title}'


class AssignmentSubmissionHistory(models.Model):
    """Immutable audit history of student assignment submission versions."""

    submission = models.ForeignKey(
        AssignmentSubmission,
        on_delete=models.CASCADE,
        related_name='history',
    )
    version_number = models.PositiveIntegerField(default=1)
    submission_text = models.TextField(blank=True)
    student_comment = models.CharField(max_length=500, blank=True)
    file_name = models.CharField(max_length=255, blank=True)
    is_late = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-version_number', '-submitted_at']

    def __str__(self):
        return f'{self.submission} (v{self.version_number})'
