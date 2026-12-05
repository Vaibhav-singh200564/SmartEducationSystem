"""Dedicated Doubt Session & Live Doubt Clearing Session models."""

from datetime import timedelta
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from core.storage import private_storage, unique_upload_path
from core.validators import validate_document_file
from courses.models import Course


class Doubt(models.Model):
    """Academic doubt thread raised by a student for a specific course and topic."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        IN_PROGRESS = 'in_progress', 'In Progress'
        ANSWERED = 'answered', 'Answered'
        RESOLVED = 'resolved', 'Resolved'

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='raised_doubts',
    )
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='doubts')
    topic = models.CharField(max_length=150)
    title = models.CharField(max_length=200)
    description = models.TextField()
    attachment = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('doubt_attachments'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'


class DoubtReply(models.Model):
    """Reply inside a Doubt thread from either the student or course instructor."""

    doubt = models.ForeignKey(Doubt, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='doubt_replies',
    )
    message = models.TextField()
    attachment = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('doubt_replies'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'Reply by {self.author.display_name} on {self.doubt_id}'


class LiveDoubtSession(models.Model):
    """Scheduled live doubt-clearing session hosted by a teacher."""

    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        LIVE = 'live', 'Live Now'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='live_doubt_sessions')
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='hosted_live_sessions',
    )
    title = models.CharField(max_length=200)
    topic = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    scheduled_at = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveSmallIntegerField(default=45, validators=[MinValueValidator(10)])
    meeting_url = models.URLField(
        blank=True,
        help_text='Optional external meeting link (Zoom/Meet/Jitsi). Leave blank to use the built-in live session room.',
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['scheduled_at']

    def __str__(self):
        return f'{self.title} ({self.course.title})'

    @property
    def ends_at(self):
        return self.scheduled_at + timedelta(minutes=self.duration_minutes)

    @property
    def can_join_now(self):
        if self.status == self.Status.CANCELLED or self.status == self.Status.COMPLETED:
            return False
        if self.status == self.Status.LIVE:
            return True
        now = timezone.now()
        return (self.scheduled_at - timedelta(minutes=15)) <= now <= self.ends_at


class LiveSessionRegistration(models.Model):
    """Student registration and pre-session question for a LiveDoubtSession."""

    session = models.ForeignKey(LiveDoubtSession, on_delete=models.CASCADE, related_name='registrations')
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='live_session_registrations',
    )
    pre_session_question = models.TextField(blank=True)
    registered_at = models.DateTimeField(auto_now_add=True)
    joined_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('session', 'student')
        ordering = ['-registered_at']

    def __str__(self):
        return f'{self.student.display_name} -> {self.session.title}'
