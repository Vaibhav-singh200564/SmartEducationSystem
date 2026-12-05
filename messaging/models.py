"""General student-teacher direct messaging models (separate from academic doubt sessions)."""

from django.conf import settings
from django.db import models

from core.storage import private_storage, unique_upload_path
from core.validators import validate_document_file
from courses.models import Course


class Conversation(models.Model):
    """Direct communication thread between a student and a teacher."""

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_conversations',
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='teacher_conversations',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='conversations',
    )
    subject = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.subject}: {self.student.display_name} <-> {self.teacher.display_name}'


class DirectMessage(models.Model):
    """Individual message inside a student-teacher Conversation."""

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_direct_messages',
    )
    body = models.TextField()
    attachment = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('message_attachments'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.sender.display_name}: {self.body[:40]}'
