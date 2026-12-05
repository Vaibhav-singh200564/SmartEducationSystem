"""Platform activity logging for admin monitoring."""

from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    """Audit trail of key platform actions across students, teachers, and admins."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    action = models.CharField(max_length=120)
    category = models.CharField(max_length=50, default='general', db_index=True)
    target = models.CharField(max_length=200, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        actor_name = self.actor.display_name if self.actor else 'System'
        return f'{actor_name}: {self.action}'


def log_activity(actor, action, category='general', target='', details=''):
    """Create a concise ActivityLog entry without interrupting callers."""
    try:
        ActivityLog.objects.create(
            actor=actor if getattr(actor, 'is_authenticated', False) else None,
            action=action[:120],
            category=category[:50],
            target=str(target)[:200],
            details=details,
        )
    except Exception:
        pass
