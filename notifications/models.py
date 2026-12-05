"""Announcements, user notifications, and content moderation reports."""

from django.conf import settings
from django.db import models

from courses.models import Course


class Announcement(models.Model):
    """Broadcast announcement from teachers (course-scoped) or admins (platform-wide)."""

    class Audience(models.TextChoices):
        ALL = 'all', 'All Users'
        STUDENTS = 'students', 'Students Only'
        TEACHERS = 'teachers', 'Teachers Only'
        COURSE = 'course', 'Course Enrolled Students'

    class Priority(models.TextChoices):
        NORMAL = 'normal', 'Normal'
        IMPORTANT = 'important', 'Important'
        URGENT = 'urgent', 'Urgent'

    title = models.CharField(max_length=200)
    content = models.TextField()
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='announcements',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='announcements',
    )
    audience = models.CharField(max_length=20, choices=Audience.choices, default=Audience.ALL)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.NORMAL)
    is_pinned = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_pinned', '-created_at']

    def __str__(self):
        return self.title


class Notification(models.Model):
    """Per-user alert notification."""

    class NotificationType(models.TextChoices):
        ANNOUNCEMENT = 'announcement', 'Announcement'
        GRADE = 'grade', 'Grade & Feedback'
        ASSIGNMENT = 'assignment', 'Assignment'
        QUIZ = 'quiz', 'Quiz'
        EXAM = 'exam', 'Examination'
        EXAM_RESULT = 'exam_result', 'Exam Result'
        DOUBT = 'doubt', 'Doubt Session'
        LIVE_SESSION = 'live_session', 'Live Session'
        MESSAGE = 'message', 'Direct Message'
        ATTENDANCE = 'attendance', 'Attendance'
        PAYMENT = 'payment', 'Payment'
        RECOMMENDATION = 'recommendation', 'AI Recommendation'
        SYSTEM = 'system', 'System'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM,
    )
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.recipient.username}: {self.title}'


class ContentReport(models.Model):
    """Flagged courses or study materials reported for admin review."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        REVIEWED = 'reviewed', 'Resolved'
        DISMISSED = 'dismissed', 'Dismissed'

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='content_reports',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reports',
    )
    subject = models.CharField(max_length=200)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    admin_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_reports',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Report: {self.subject} ({self.status})'
