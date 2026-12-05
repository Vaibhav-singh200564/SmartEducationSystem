"""AI Study Assistant chat history models."""

from django.conf import settings
from django.db import models

from courses.models import Course


class AIChatSession(models.Model):
    """Conversational study session between a user and the AI Study Assistant."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_sessions',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ai_sessions',
    )
    title = models.CharField(max_length=200, default='New Study Session')
    subject = models.CharField(max_length=120, blank=True, default='General Studies')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.user.username} - {self.title}'


class AIChatMessage(models.Model):
    """Individual prompt or AI response inside an AIChatSession."""

    class Sender(models.TextChoices):
        USER = 'user', 'Student'
        ASSISTANT = 'assistant', 'AI Tutor'

    session = models.ForeignKey(
        AIChatSession,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.CharField(max_length=20, choices=Sender.choices)
    mode = models.CharField(max_length=30, default='general')
    content = models.TextField()
    used_fallback = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.sender}: {self.content[:50]}'
