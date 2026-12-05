"""Notifications center, announcements publishing, and admin content report moderation."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import CustomUser
from accounts.permissions import admin_required
from core.models import log_activity
from courses.models import Enrollment
from notifications.forms import AnnouncementForm
from notifications.models import Announcement, ContentReport, Notification


@login_required
def notification_list_view(request):
    filter_mode = request.GET.get('filter', 'all')
    qs = Notification.objects.filter(recipient=request.user)
    if filter_mode == 'unread':
        qs = qs.filter(is_read=False)

    # Visible announcements relevant to current user
    ann_qs = Announcement.objects.filter(is_active=True).select_related('author', 'course')
    if request.user.is_student:
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        ann_qs = ann_qs.filter(
            Q(audience__in=[Announcement.Audience.ALL, Announcement.Audience.STUDENTS])
            | Q(course_id__in=enrolled_ids)
        )
    elif request.user.is_teacher:
        ann_qs = ann_qs.filter(
            Q(audience__in=[Announcement.Audience.ALL, Announcement.Audience.TEACHERS])
            | Q(author=request.user)
        )

    return render(
        request,
        'notifications/notifications_list.html',
        {
            'notifications_list': qs[:50],
            'announcements': ann_qs[:15],
            'filter_mode': filter_mode,
        },
    )


@login_required
def open_notification_view(request, notif_id):
    notif = get_object_or_404(Notification, pk=notif_id, recipient=request.user)
    if not notif.is_read:
        notif.is_read = True
        notif.save(update_fields=['is_read'])
    if notif.link:
        return redirect(notif.link)
    return redirect('notifications:list')


@login_required
@require_POST
def mark_notification_read_view(request, notif_id):
    notif = get_object_or_404(Notification, pk=notif_id, recipient=request.user)
    notif.is_read = True
    notif.save(update_fields=['is_read'])
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        unread = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return JsonResponse({'ok': True, 'unread_count': unread})
    if notif.link:
        return redirect(notif.link)
    return redirect('notifications:list')


@login_required
@require_POST
def mark_all_read_view(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'unread_count': 0})
    messages.success(request, 'All notifications marked as read.')
    return redirect('notifications:list')


@login_required
def announcements_manage_view(request):
    if not (request.user.is_approved_teacher or request.user.is_admin_role):
        raise PermissionDenied('Only approved teachers and administrators can post announcements.')

    form = AnnouncementForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        ann = form.save(commit=False)
        ann.author = request.user
        if request.user.is_teacher and not request.user.is_admin_role:
            ann.audience = Announcement.Audience.COURSE
        ann.save()

        # Fan out notifications to target recipients
        if ann.course:
            recipient_ids = Enrollment.objects.filter(course=ann.course).values_list('student_id', flat=True)
        elif ann.audience == Announcement.Audience.STUDENTS:
            recipient_ids = CustomUser.objects.filter(role=CustomUser.Role.STUDENT, is_active=True).values_list('id', flat=True)
        elif ann.audience == Announcement.Audience.TEACHERS:
            recipient_ids = CustomUser.objects.filter(role=CustomUser.Role.TEACHER, is_active=True).values_list('id', flat=True)
        else:
            recipient_ids = CustomUser.objects.filter(is_active=True).exclude(id=request.user.id).values_list('id', flat=True)

        Notification.objects.bulk_create([
            Notification(
                recipient_id=rid,
                title=f'Announcement: {ann.title}',
                message=ann.content[:180],
                notification_type=Notification.NotificationType.ANNOUNCEMENT,
                link='/notifications/',
            )
            for rid in recipient_ids
        ])
        log_activity(request.user, 'Published announcement', category='announcement', target=ann.title)
        messages.success(request, f'Announcement "{ann.title}" published!')
        return redirect('notifications:announcements')

    if request.user.is_admin_role:
        announcements = Announcement.objects.select_related('author', 'course').all()
    else:
        announcements = Announcement.objects.filter(author=request.user).select_related('course')

    return render(
        request,
        'notifications/announcements_manage.html',
        {'form': form, 'announcements': announcements},
    )


@login_required
@require_POST
def delete_announcement_view(request, ann_id):
    ann = get_object_or_404(Announcement, pk=ann_id)
    if ann.author != request.user and not request.user.is_admin_role:
        raise PermissionDenied('Not authorized.')
    ann.delete()
    messages.info(request, 'Announcement deleted.')
    return redirect('notifications:announcements')


@admin_required
def admin_reports_view(request):
    if request.method == 'POST':
        report_id = request.POST.get('report_id')
        report = get_object_or_404(ContentReport, pk=report_id)
        action = request.POST.get('action')
        notes = request.POST.get('admin_notes', '').strip()
        if action in (ContentReport.Status.REVIEWED, ContentReport.Status.DISMISSED):
            report.status = action
            report.admin_notes = notes
            report.resolved_by = request.user
            report.save()
            Notification.objects.create(
                recipient=report.reporter,
                title='Content Report Updated',
                message=f'Your report "{report.subject}" was marked as {report.get_status_display()}.',
                notification_type=Notification.NotificationType.SYSTEM,
                link='/notifications/',
            )
            log_activity(request.user, f'Marked report {action}', category='moderation', target=report.subject)
            messages.success(request, 'Content report status updated.')
        return redirect('notifications:admin_reports')

    reports = ContentReport.objects.select_related('reporter', 'course', 'resolved_by').all()
    return render(request, 'notifications/admin_reports.html', {'reports': reports})
