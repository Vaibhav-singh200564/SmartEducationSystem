"""Online examination models with server-enforced timing and transparent camera monitoring."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from courses.models import Course


class Exam(models.Model):
    """Proctored online examination belonging to a course."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='exams')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    instructions = models.TextField(
        default='Read each question carefully. Your answers are saved automatically and graded on the server upon submission.',
    )
    rules = models.TextField(
        default='1. Do not switch tabs or exit fullscreen mode.\n2. Keep your webcam active and unobstructed when camera monitoring is required.\n3. The exam auto-submits when the countdown timer expires.',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_exams',
    )
    scheduled_start = models.DateTimeField(null=True, blank=True)
    scheduled_end = models.DateTimeField(null=True, blank=True)
    duration_minutes = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(1), MaxValueValidator(300)])
    passing_score = models.PositiveSmallIntegerField(default=60, validators=[MinValueValidator(1), MaxValueValidator(100)])
    max_attempts = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(10)])
    require_camera = models.BooleanField(default=True)
    require_fullscreen = models.BooleanField(default=True)
    max_integrity_violations = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(3)],
    )
    show_results_immediately = models.BooleanField(default=True)
    allow_answer_review = models.BooleanField(default=True)
    is_published = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['scheduled_start', '-created_at']

    def __str__(self):
        return f'{self.title} ({self.course.title})'

    @property
    def total_marks(self):
        return self.questions.aggregate(total=models.Sum('marks'))['total'] or 0

    @property
    def availability_status(self):
        now = timezone.now()
        if self.scheduled_start and now < self.scheduled_start:
            return 'upcoming'
        if self.scheduled_end and now > self.scheduled_end:
            return 'closed'
        return 'open'


class ExamQuestion(models.Model):
    """Multiple-choice question belonging to an Exam."""

    class Option(models.TextChoices):
        A = 'A', 'Option A'
        B = 'B', 'Option B'
        C = 'C', 'Option C'
        D = 'D', 'Option D'

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='questions')
    prompt = models.TextField()
    option_a = models.CharField(max_length=400)
    option_b = models.CharField(max_length=400)
    option_c = models.CharField(max_length=400)
    option_d = models.CharField(max_length=400)
    correct_option = models.CharField(max_length=1, choices=Option.choices, default=Option.A)
    explanation = models.TextField(blank=True)
    topic_tag = models.CharField(max_length=120, blank=True, default='General')
    marks = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f'Q{self.order}: {self.prompt[:60]}'

    def get_option_text(self, code):
        return {
            'A': self.option_a,
            'B': self.option_b,
            'C': self.option_c,
            'D': self.option_d,
        }.get(code, '')


class ExamAttempt(models.Model):
    """Tracks a student's live examination attempt, timing, consent, and server-side score."""

    class Status(models.TextChoices):
        IN_PROGRESS = 'in_progress', 'In Progress'
        SUBMITTED = 'submitted', 'Submitted'
        AUTO_SUBMITTED = 'auto_submitted', 'Auto-Submitted (Time Expired)'
        TERMINATED = 'terminated', 'Auto-Submitted (Integrity Violation Limit Exceeded)'

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='exam_attempts',
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS, db_index=True)
    camera_consented = models.BooleanField(default=False)
    camera_verified = models.BooleanField(default=False)
    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    paused_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_marks = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    passed = models.BooleanField(default=False)
    answers = models.JSONField(default=dict, blank=True)
    detailed_results = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f'{self.student.display_name} - {self.exam.title} ({self.status})'

    @property
    def is_expired(self):
        reference_time = self.paused_at or timezone.now()
        return reference_time >= self.expires_at

    @property
    def remaining_seconds(self):
        reference_time = self.paused_at or timezone.now()
        delta = (self.expires_at - reference_time).total_seconds()
        return max(0, int(delta))


class CameraMonitoringEvent(models.Model):
    """Audit log of camera availability, consent, and fullscreen/focus events during an exam."""

    class EventType(models.TextChoices):
        PERMISSION_GRANTED = 'permission_granted', 'Camera Permission Granted'
        PERMISSION_DENIED = 'permission_denied', 'Camera Permission Denied'
        CAMERA_DISCONNECTED = 'camera_disconnected', 'Camera Disconnected'
        CAMERA_RESTORED = 'camera_restored', 'Camera Restored'
        FULLSCREEN_ENTERED = 'fullscreen_entered', 'Fullscreen Entered'
        FULLSCREEN_EXITED = 'fullscreen_exited', 'Fullscreen Exited'
        TAB_HIDDEN = 'tab_hidden', 'Tab Switched / Window Blurred'
        EXAM_RESUMED = 'exam_resumed', 'Examination Resumed'
        EXAM_STARTED = 'exam_started', 'Examination Started'
        EXAM_SUBMITTED = 'exam_submitted', 'Examination Submitted'
        EXAM_TERMINATED = 'exam_terminated', 'Examination Terminated (Integrity Limit)'

    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='monitoring_events')
    event_type = models.CharField(max_length=32, choices=EventType.choices, db_index=True)
    details = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.attempt_id}: {self.get_event_type_display()}'
