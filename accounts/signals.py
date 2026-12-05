"""Automatic profile provisioning for newly created users."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import CustomUser, StudentProfile, TeacherProfile


@receiver(post_save, sender=CustomUser)
def ensure_role_profile(sender, instance, created, **kwargs):
    """Ensure every student or teacher has their corresponding profile record."""
    if instance.role == CustomUser.Role.STUDENT:
        StudentProfile.objects.get_or_create(
            user=instance,
            defaults={'student_id': f'STU-{instance.pk:04d}'},
        )
    elif instance.role == CustomUser.Role.TEACHER:
        default_status = (
            TeacherProfile.ApprovalStatus.APPROVED
            if instance.is_superuser
            else TeacherProfile.ApprovalStatus.PENDING
        )
        TeacherProfile.objects.get_or_create(
            user=instance,
            defaults={'approval_status': default_status},
        )
