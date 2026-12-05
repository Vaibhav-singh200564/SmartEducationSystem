"""Template context processor exposing unread notification, message, and approval counts."""

from django.db.models import Q
from accounts.models import TeacherProfile
from courses.models import Category
from messaging.models import DirectMessage
from notifications.models import Notification


def unread_notifications(request):
    nav_categories = Category.objects.all()[:8]
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {
            'unread_notifications_count': 0,
            'unread_messages_count': 0,
            'recent_notifications': [],
            'pending_teachers_count': 0,
            'nav_categories': nav_categories,
        }

    unread_qs = Notification.objects.filter(recipient=request.user, is_read=False)
    unread_messages_count = (
        DirectMessage.objects.filter(is_read=False)
        .filter(Q(conversation__student=request.user) | Q(conversation__teacher=request.user))
        .exclude(sender=request.user)
        .count()
    )
    pending_teachers_count = 0
    if request.user.is_admin_role:
        pending_teachers_count = TeacherProfile.objects.filter(
            approval_status=TeacherProfile.ApprovalStatus.PENDING
        ).count()

    return {
        'unread_notifications_count': unread_qs.count(),
        'unread_messages_count': unread_messages_count,
        'recent_notifications': Notification.objects.filter(recipient=request.user)[:5],
        'pending_teachers_count': pending_teachers_count,
        'nav_categories': nav_categories,
    }
