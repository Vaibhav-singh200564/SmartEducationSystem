"""User and role profile models for the Smart Education System."""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from core.validators import validate_image_file


class CustomUser(AbstractUser):
    """Custom user supporting Student, Teacher, and Administrator roles."""

    class Role(models.TextChoices):
        STUDENT = 'student', 'Student'
        TEACHER = 'teacher', 'Teacher'
        ADMIN = 'admin', 'Administrator'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )
    email = models.EmailField(unique=True)
    avatar = models.ImageField(
        upload_to='avatars/',
        blank=True,
        null=True,
        validators=[validate_image_file],
    )
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_joined']

    def __str__(self):
        name = self.get_full_name() or self.username
        return f'{name} ({self.get_role_display()})'

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_approved_teacher(self):
        if not self.is_teacher:
            return False
        profile = getattr(self, 'teacher_profile', None)
        return bool(profile and profile.approval_status == TeacherProfile.ApprovalStatus.APPROVED)

    @property
    def display_name(self):
        return self.get_full_name().strip() or self.username

    @property
    def initials(self):
        parts = self.display_name.split()
        if len(parts) >= 2:
            return f'{parts[0][0]}{parts[1][0]}'.upper()
        return self.display_name[:2].upper()


class StudentProfile(models.Model):
    """Extended academic metadata for students."""

    class LearningStyle(models.TextChoices):
        VISUAL = 'visual', 'Visual & Interactive'
        READING = 'reading', 'Reading & Notes'
        PRACTICE = 'practice', 'Hands-on Practice'
        MIXED = 'mixed', 'Balanced Mix'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    student_id = models.CharField(max_length=30, unique=True, blank=True)
    program = models.CharField(max_length=120, default='Computer Science & AI', blank=True)
    grade_level = models.CharField(max_length=60, default='Undergraduate', blank=True)
    interests = models.CharField(max_length=255, blank=True, help_text='Comma-separated topics of interest')
    learning_style = models.CharField(
        max_length=20,
        choices=LearningStyle.choices,
        default=LearningStyle.MIXED,
    )
    target_weekly_hours = models.PositiveSmallIntegerField(default=10)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.student_id and self.user_id:
            self.student_id = f'STU-{self.user_id:04d}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f'StudentProfile({self.user.display_name})'


class TeacherProfile(models.Model):
    """Extended faculty metadata and admin approval state for teachers."""

    class ApprovalStatus(models.TextChoices):
        PENDING = 'pending', 'Pending Approval'
        APPROVED = 'approved', 'Approved'
        DEACTIVATED = 'deactivated', 'Deactivated'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='teacher_profile',
    )
    department = models.CharField(max_length=120, default='Computer Science', blank=True)
    qualification = models.CharField(max_length=120, blank=True)
    specialization = models.CharField(max_length=200, blank=True)
    experience_years = models.PositiveSmallIntegerField(default=1)
    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING,
        db_index=True,
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_teachers',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def approve(self, admin_user):
        self.approval_status = self.ApprovalStatus.APPROVED
        self.approved_by = admin_user
        self.approved_at = timezone.now()
        self.save(update_fields=['approval_status', 'approved_by', 'approved_at', 'updated_at'])
        if not self.user.is_active:
            self.user.is_active = True
            self.user.save(update_fields=['is_active'])

    def deactivate(self):
        self.approval_status = self.ApprovalStatus.DEACTIVATED
        self.save(update_fields=['approval_status', 'updated_at'])

    def __str__(self):
        return f'TeacherProfile({self.user.display_name} - {self.approval_status})'
