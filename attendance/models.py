"""Attendance session and per-student attendance record models."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from courses.models import Course


class AttendanceSession(models.Model):
    """Represents a scheduled/held class session for a course on a specific date."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='attendance_sessions')
    date = models.DateField(default=timezone.localdate, db_index=True)
    topic = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_attendance_sessions',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('course', 'date')
        ordering = ['-date']

    def __str__(self):
        return f'{self.course.title} ({self.date})'


class Attendance(models.Model):
    """Daily class attendance record for a student in a course."""

    class Status(models.TextChoices):
        PRESENT = 'present', 'Present'
        ABSENT = 'absent', 'Absent'
        LATE = 'late', 'Late'
        EXCUSED = 'excused', 'Excused'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='attendance_records')
    session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='records',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    date = models.DateField(default=timezone.localdate, db_index=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PRESENT)
    remarks = models.CharField(max_length=255, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='marked_attendance',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('course', 'student', 'date')
        ordering = ['-date', 'course__title']

    def __str__(self):
        return f'{self.student.display_name} - {self.course.title} ({self.date}: {self.status})'
