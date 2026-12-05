"""Personalized learning recommendations model."""

from django.conf import settings
from django.db import models

from courses.models import Course, Lesson, StudyMaterial


class LearningRecommendation(models.Model):
    """Stores smart personalized learning recommendations for a student."""

    class RecommendationType(models.TextChoices):
        COURSE = 'course', 'Recommended Course'
        LESSON = 'lesson', 'Review Lesson'
        MATERIAL = 'material', 'Study Material'
        PRACTICE = 'practice', 'Targeted Practice'

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='recommendations',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='recommendations',
    )
    lesson = models.ForeignKey(
        Lesson,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='recommendations',
    )
    material = models.ForeignKey(
        StudyMaterial,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='recommendations',
    )
    title = models.CharField(max_length=220)
    weak_topic = models.CharField(max_length=140, blank=True)
    reason = models.TextField()
    recommendation_type = models.CharField(
        max_length=20,
        choices=RecommendationType.choices,
        default=RecommendationType.COURSE,
    )
    priority_score = models.PositiveSmallIntegerField(default=80)
    is_dismissed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority_score', '-created_at']

    def __str__(self):
        return f'{self.student.display_name}: {self.title}'
