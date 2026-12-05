"""Views for separate Doubt Sessions and Live Doubt Clearing Sessions."""

import os
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import student_required, teacher_required
from core.models import log_activity
from courses.models import Course, Enrollment
from doubts.forms import DoubtCreateForm, DoubtReplyForm, LiveDoubtSessionForm, LiveSessionRegisterForm
from doubts.models import Doubt, DoubtReply, LiveDoubtSession, LiveSessionRegistration
from notifications.models import Notification


def _can_access_doubt(user, doubt):
    if user.is_admin_role:
        return True
    if doubt.student_id == user.id:
        return True
    if user.is_teacher and doubt.course.teacher_id == user.id:
        return True
    return False


@login_required
def doubt_list_view(request):
    status_filter = request.GET.get('status', '').strip()
    course_filter = request.GET.get('course', '').strip()
    query = request.GET.get('q', '').strip()

    if request.user.is_student:
        doubts_qs = Doubt.objects.filter(student=request.user).select_related('course', 'course__teacher')
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        courses = Course.objects.filter(id__in=enrolled_ids)
    elif request.user.is_teacher:
        if not request.user.is_approved_teacher:
            return redirect('accounts:teacher_pending')
        doubts_qs = Doubt.objects.filter(course__teacher=request.user).select_related('course', 'student')
        courses = Course.objects.filter(teacher=request.user)
    else:
        doubts_qs = Doubt.objects.all().select_related('course', 'student')
        courses = Course.objects.all()

    if status_filter in dict(Doubt.Status.choices):
        doubts_qs = doubts_qs.filter(status=status_filter)
    if course_filter:
        doubts_qs = doubts_qs.filter(course_id=course_filter)
    if query:
        doubts_qs = doubts_qs.filter(
            Q(title__icontains=query) | Q(topic__icontains=query) | Q(description__icontains=query)
        )

    return render(
        request,
        'doubts/doubt_list.html',
        {
            'doubts': doubts_qs,
            'courses': courses,
            'status_choices': Doubt.Status.choices,
            'status_filter': status_filter,
            'course_filter': course_filter,
            'search_query': query,
        },
    )


@student_required
def doubt_create_view(request):
    form = DoubtCreateForm(request.POST or None, request.FILES or None, student=request.user)
    if request.method == 'POST' and form.is_valid():
        doubt = form.save(commit=False)
        doubt.student = request.user
        doubt.save()

        Notification.objects.create(
            recipient=doubt.course.teacher,
            title=f'New Student Doubt: {doubt.title}',
            message=f'{request.user.display_name} asked about "{doubt.topic}" in {doubt.course.title}.',
            notification_type=Notification.NotificationType.DOUBT,
            link=f'/doubts/{doubt.id}/',
        )
        log_activity(request.user, 'Created doubt', category='doubt', target=doubt.title)
        messages.success(request, 'Your doubt has been submitted to the course instructor.')
        return redirect('doubts:doubt_detail', doubt_id=doubt.id)
    return render(request, 'doubts/doubt_form.html', {'form': form})


@login_required
def doubt_detail_view(request, doubt_id):
    doubt = get_object_or_404(
        Doubt.objects.select_related('course', 'course__teacher', 'student'),
        pk=doubt_id,
    )
    if not _can_access_doubt(request.user, doubt):
        raise PermissionDenied('You do not have permission to view this doubt.')

    reply_form = DoubtReplyForm(request.POST or None, request.FILES or None)

    if request.method == 'POST':
        action = request.POST.get('action', 'reply')
        if action == 'resolve':
            doubt.status = Doubt.Status.RESOLVED
            doubt.resolved_at = timezone.now()
            doubt.save(update_fields=['status', 'resolved_at', 'updated_at'])
            target_user = doubt.student if request.user == doubt.course.teacher else doubt.course.teacher
            Notification.objects.create(
                recipient=target_user,
                title=f'Doubt Resolved: {doubt.title}',
                message=f'{request.user.display_name} marked this doubt as resolved.',
                notification_type=Notification.NotificationType.DOUBT,
                link=f'/doubts/{doubt.id}/',
            )
            messages.success(request, 'Doubt marked as resolved.')
            return redirect('doubts:doubt_detail', doubt_id=doubt.id)

        if action == 'reopen' and request.user == doubt.student:
            doubt.status = Doubt.Status.OPEN
            doubt.resolved_at = None
            doubt.save(update_fields=['status', 'resolved_at', 'updated_at'])
            Notification.objects.create(
                recipient=doubt.course.teacher,
                title=f'Doubt Reopened: {doubt.title}',
                message=f'{request.user.display_name} reopened this doubt for further clarification.',
                notification_type=Notification.NotificationType.DOUBT,
                link=f'/doubts/{doubt.id}/',
            )
            messages.info(request, 'Doubt reopened.')
            return redirect('doubts:doubt_detail', doubt_id=doubt.id)

        if action == 'set_status' and (request.user == doubt.course.teacher or request.user.is_admin_role):
            new_status = request.POST.get('status')
            if new_status in dict(Doubt.Status.choices):
                doubt.status = new_status
                doubt.resolved_at = timezone.now() if new_status == Doubt.Status.RESOLVED else None
                doubt.save(update_fields=['status', 'resolved_at', 'updated_at'])
                messages.success(request, f'Status updated to {doubt.get_status_display()}.')
            return redirect('doubts:doubt_detail', doubt_id=doubt.id)

        if action == 'reply' and reply_form.is_valid():
            reply = reply_form.save(commit=False)
            reply.doubt = doubt
            reply.author = request.user
            reply.save()

            if request.user == doubt.course.teacher:
                doubt.status = Doubt.Status.ANSWERED
                recipient = doubt.student
                notif_msg = f'{request.user.display_name} answered your doubt "{doubt.title}".'
            else:
                if doubt.status == Doubt.Status.RESOLVED:
                    doubt.status = Doubt.Status.OPEN
                    doubt.resolved_at = None
                elif doubt.status == Doubt.Status.ANSWERED:
                    doubt.status = Doubt.Status.IN_PROGRESS
                recipient = doubt.course.teacher
                notif_msg = f'{request.user.display_name} posted a follow-up on "{doubt.title}".'

            doubt.save(update_fields=['status', 'resolved_at', 'updated_at'])
            Notification.objects.create(
                recipient=recipient,
                title=f'Doubt Update: {doubt.title}',
                message=notif_msg,
                notification_type=Notification.NotificationType.DOUBT,
                link=f'/doubts/{doubt.id}/',
            )
            log_activity(request.user, 'Replied to doubt', category='doubt', target=doubt.title)
            messages.success(request, 'Reply posted.')
            return redirect('doubts:doubt_detail', doubt_id=doubt.id)

    replies = doubt.replies.select_related('author').all()
    return render(
        request,
        'doubts/doubt_detail.html',
        {
            'doubt': doubt,
            'replies': replies,
            'reply_form': reply_form,
            'status_choices': Doubt.Status.choices,
        },
    )


@login_required
def doubt_attachment_download_view(request, doubt_id):
    doubt = get_object_or_404(Doubt.objects.select_related('course'), pk=doubt_id)
    if not _can_access_doubt(request.user, doubt):
        raise PermissionDenied('Access denied.')
    if not doubt.attachment:
        raise Http404('No attachment available.')
    return FileResponse(doubt.attachment.open('rb'), as_attachment=True, filename=os.path.basename(doubt.attachment.name))


@login_required
def doubt_reply_attachment_download_view(request, reply_id):
    reply = get_object_or_404(DoubtReply.objects.select_related('doubt', 'doubt__course'), pk=reply_id)
    if not _can_access_doubt(request.user, reply.doubt):
        raise PermissionDenied('Access denied.')
    if not reply.attachment:
        raise Http404('No attachment available.')
    return FileResponse(reply.attachment.open('rb'), as_attachment=True, filename=os.path.basename(reply.attachment.name))


# ---------------- Live Doubt Sessions ----------------

@login_required
def live_session_list_view(request):
    if request.user.is_teacher:
        if not request.user.is_approved_teacher:
            return redirect('accounts:teacher_pending')
        sessions = LiveDoubtSession.objects.filter(teacher=request.user).select_related('course')
        registered_ids = set()
    elif request.user.is_admin_role:
        sessions = LiveDoubtSession.objects.all().select_related('course', 'teacher')
        registered_ids = set()
    else:
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        sessions = LiveDoubtSession.objects.filter(course_id__in=enrolled_ids).select_related('course', 'teacher')
        registered_ids = set(
            LiveSessionRegistration.objects.filter(student=request.user).values_list('session_id', flat=True)
        )

    return render(
        request,
        'doubts/live_session_list.html',
        {'sessions': sessions, 'registered_ids': registered_ids},
    )


@teacher_required
def live_session_create_view(request):
    form = LiveDoubtSessionForm(request.POST or None, teacher=request.user)
    if request.method == 'POST' and form.is_valid():
        session = form.save(commit=False)
        session.teacher = request.user
        session.save()

        student_ids = Enrollment.objects.filter(course=session.course).values_list('student_id', flat=True)
        Notification.objects.bulk_create([
            Notification(
                recipient_id=sid,
                title=f'Live Doubt Session Scheduled: {session.title}',
                message=f'{session.course.title} on {session.scheduled_at.strftime("%b %d, %Y %H:%M")}. Register to submit questions.',
                notification_type=Notification.NotificationType.LIVE_SESSION,
                link=f'/doubts/live-sessions/{session.id}/',
            )
            for sid in student_ids
        ])
        log_activity(request.user, 'Scheduled live doubt session', category='doubt', target=session.title)
        messages.success(request, f'Live doubt session "{session.title}" scheduled and students notified.')
        return redirect('doubts:live_session_detail', session_id=session.id)
    return render(request, 'doubts/live_session_form.html', {'form': form})


@login_required
def live_session_detail_view(request, session_id):
    session = get_object_or_404(
        LiveDoubtSession.objects.select_related('course', 'teacher'),
        pk=session_id,
    )
    user = request.user
    if user.is_student:
        if not Enrollment.objects.filter(student=user, course=session.course).exists():
            messages.warning(request, 'Please enroll in the course to access its live doubt sessions.')
            return redirect('courses:detail', slug=session.course.slug)
    elif user.is_teacher and session.teacher_id != user.id:
        raise PermissionDenied('You do not host this session.')

    registration = None
    reg_form = None
    if user.is_student:
        registration = LiveSessionRegistration.objects.filter(session=session, student=user).first()
        reg_form = LiveSessionRegisterForm(request.POST or None, instance=registration)
        if request.method == 'POST' and request.POST.get('action') == 'register' and reg_form.is_valid():
            reg = reg_form.save(commit=False)
            reg.session = session
            reg.student = user
            reg.save()
            messages.success(request, 'Registered for live doubt session!')
            return redirect('doubts:live_session_detail', session_id=session.id)

    if request.method == 'POST' and (user == session.teacher or user.is_admin_role):
        new_status = request.POST.get('status')
        if new_status in dict(LiveDoubtSession.Status.choices):
            session.status = new_status
            session.save(update_fields=['status'])
            if new_status == LiveDoubtSession.Status.LIVE:
                reg_ids = session.registrations.values_list('student_id', flat=True)
                Notification.objects.bulk_create([
                    Notification(
                        recipient_id=sid,
                        title=f'Live Session Started: {session.title}',
                        message=f'Your instructor has started the live doubt session for {session.course.title}. Join now!',
                        notification_type=Notification.NotificationType.LIVE_SESSION,
                        link=f'/doubts/live-sessions/{session.id}/',
                    )
                    for sid in reg_ids
                ])
            messages.success(request, f'Session status updated to {session.get_status_display()}.')
            return redirect('doubts:live_session_detail', session_id=session.id)

    registrations = session.registrations.select_related('student').all()
    return render(
        request,
        'doubts/live_session_detail.html',
        {
            'session': session,
            'registration': registration,
            'reg_form': reg_form,
            'registrations': registrations,
        },
    )


@student_required
@require_POST
def live_session_join_view(request, session_id):
    session = get_object_or_404(LiveDoubtSession.objects.select_related('course'), pk=session_id)
    if not Enrollment.objects.filter(student=request.user, course=session.course).exists():
        raise PermissionDenied('Enroll in this course first.')
    if not session.can_join_now:
        messages.warning(request, 'This session is not open for joining yet.')
        return redirect('doubts:live_session_detail', session_id=session.id)

    reg, _ = LiveSessionRegistration.objects.get_or_create(session=session, student=request.user)
    if not reg.joined_at:
        reg.joined_at = timezone.now()
        reg.save(update_fields=['joined_at'])

    if session.meeting_url:
        return redirect(session.meeting_url)
    messages.success(request, 'Joined live doubt room! Your attendance in this session has been recorded.')
    return redirect('doubts:live_session_detail', session_id=session.id)
