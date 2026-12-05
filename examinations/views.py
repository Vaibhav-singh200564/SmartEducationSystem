"""Views for proctored online examinations, pre-flight camera checks, auto-save, and grading."""

import json
from datetime import timedelta
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import student_required, teacher_required
from core.models import log_activity
from courses.models import Enrollment
from examinations.forms import ExamForm, ExamQuestionForm
from examinations.models import CameraMonitoringEvent, Exam, ExamAttempt, ExamQuestion
from notifications.models import Notification


def _notify_exam_students(exam, title, message, notif_type, link):
    student_ids = Enrollment.objects.filter(course=exam.course).values_list('student_id', flat=True)
    notifications = [
        Notification(
            recipient_id=sid,
            title=title,
            message=message,
            notification_type=notif_type,
            link=link,
        )
        for sid in student_ids
    ]
    if notifications:
        Notification.objects.bulk_create(notifications)


@transaction.atomic
def finalize_exam_attempt(attempt, submitted_answers=None, auto_submitted=False, terminated_reason=None):
    """Score an ExamAttempt strictly on the server and persist results."""
    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return attempt

    answers = dict(attempt.answers or {})
    if submitted_answers:
        for qid, val in submitted_answers.items():
            clean_val = str(val).strip().upper()
            if clean_val in ('A', 'B', 'C', 'D'):
                answers[str(qid)] = clean_val

    questions = list(attempt.exam.questions.all())
    total_marks = 0
    earned_marks = 0
    detailed = {}

    for q in questions:
        selected = answers.get(str(q.id), '')
        is_correct = selected == q.correct_option
        total_marks += q.marks
        if is_correct:
            earned_marks += q.marks
        detailed[str(q.id)] = {
            'selected': selected,
            'correct': q.correct_option,
            'is_correct': is_correct,
            'marks': q.marks if is_correct else 0,
            'max_marks': q.marks,
            'topic_tag': q.topic_tag or attempt.exam.course.title,
        }

    pct = round((earned_marks / total_marks) * 100, 2) if total_marks > 0 else 0
    passed = False if terminated_reason else (pct >= attempt.exam.passing_score)

    attempt.answers = answers
    attempt.detailed_results = detailed
    attempt.score = Decimal(str(earned_marks))
    attempt.total_marks = total_marks
    attempt.percentage = Decimal(str(pct))
    attempt.passed = passed
    attempt.submitted_at = timezone.now()
    attempt.paused_at = None
    if terminated_reason:
        attempt.status = ExamAttempt.Status.TERMINATED
    elif auto_submitted:
        attempt.status = ExamAttempt.Status.AUTO_SUBMITTED
    else:
        attempt.status = ExamAttempt.Status.SUBMITTED
    attempt.save()

    if terminated_reason:
        CameraMonitoringEvent.objects.create(
            attempt=attempt,
            event_type=CameraMonitoringEvent.EventType.EXAM_TERMINATED,
            details=terminated_reason[:255],
        )
        notif_title = f'Exam Terminated: {attempt.exam.title}'
        notif_msg = f'Your exam attempt was terminated automatically: {terminated_reason}.'
        act_label = 'Exam auto-submitted (integrity violation limit)'
    else:
        CameraMonitoringEvent.objects.create(
            attempt=attempt,
            event_type=CameraMonitoringEvent.EventType.EXAM_SUBMITTED,
            details='Auto-submitted on timer expiration' if auto_submitted else 'Submitted manually by student',
        )
        notif_title = f'Exam Submitted: {attempt.exam.title}'
        notif_msg = (
            f'Score: {pct}% ({earned_marks}/{total_marks}). {"Passed!" if passed else "Keep practicing."}'
            if attempt.exam.show_results_immediately
            else 'Your examination has been submitted and recorded.'
        )
        act_label = 'Submitted examination'

    Notification.objects.create(
        recipient=attempt.student,
        title=notif_title,
        message=notif_msg,
        notification_type=Notification.NotificationType.EXAM_RESULT,
        link=f'/examinations/attempts/{attempt.id}/result/',
    )
    log_activity(
        attempt.student,
        act_label,
        category='examination',
        target=f'{attempt.exam.title} ({pct}%)',
    )
    return attempt


@login_required
def exam_list_view(request):
    if request.user.is_teacher:
        exams = Exam.objects.filter(created_by=request.user).select_related('course')
    elif request.user.is_admin_role:
        exams = Exam.objects.all().select_related('course', 'created_by')
    else:
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        exams = Exam.objects.filter(course_id__in=enrolled_ids, is_published=True).select_related('course')

    attempts = (
        ExamAttempt.objects.filter(student=request.user).select_related('exam', 'exam__course')[:10]
        if request.user.is_student
        else []
    )
    return render(request, 'examinations/exam_list.html', {'exams': exams, 'attempts': attempts})


@student_required
def exam_preflight_view(request, exam_id):
    """Pre-exam instructions, rules, explicit consent, and live camera verification."""
    exam = get_object_or_404(Exam.objects.select_related('course'), pk=exam_id, is_published=True)
    if not Enrollment.objects.filter(student=request.user, course=exam.course).exists():
        messages.warning(request, 'Please enroll in the course before taking its examination.')
        return redirect('courses:detail', slug=exam.course.slug)

    if not exam.questions.exists():
        messages.warning(request, 'This examination does not have any questions published yet.')
        return redirect('examinations:exam_list')

    # Resume active attempt if still in progress and not expired
    active_attempt = ExamAttempt.objects.filter(
        exam=exam,
        student=request.user,
        status=ExamAttempt.Status.IN_PROGRESS,
    ).first()
    if active_attempt:
        if active_attempt.is_expired:
            finalize_exam_attempt(active_attempt, auto_submitted=True)
        else:
            return redirect('examinations:exam_take', attempt_id=active_attempt.id)

    completed_attempts = ExamAttempt.objects.filter(exam=exam, student=request.user).exclude(
        status=ExamAttempt.Status.IN_PROGRESS
    )
    if completed_attempts.count() >= exam.max_attempts:
        latest = completed_attempts.first()
        messages.info(request, f'You have already used all {exam.max_attempts} attempt(s) for this examination.')
        return redirect('examinations:exam_result', attempt_id=latest.id)

    if exam.availability_status != 'open':
        msg = 'This examination has not started yet.' if exam.availability_status == 'upcoming' else 'This examination window has closed.'
        messages.warning(request, msg)
        return redirect('examinations:exam_list')

    if request.method == 'POST':
        consented = request.POST.get('camera_consented') == 'on'
        camera_verified = request.POST.get('camera_verified') == '1'

        if exam.require_camera and (not consented or not camera_verified):
            messages.error(
                request,
                'Camera permission, live preview verification, and monitoring consent are required before starting this examination.',
            )
            return redirect('examinations:exam_preflight', exam_id=exam.id)

        if not consented and not exam.require_camera:
            consented = request.POST.get('rules_accepted') == 'on'
            if not consented:
                messages.error(request, 'Please confirm that you have read and agree to the examination rules.')
                return redirect('examinations:exam_preflight', exam_id=exam.id)

        now = timezone.now()
        attempt = ExamAttempt.objects.create(
            exam=exam,
            student=request.user,
            camera_consented=consented,
            camera_verified=camera_verified if exam.require_camera else False,
            started_at=now,
            expires_at=now + timedelta(minutes=exam.duration_minutes),
        )
        CameraMonitoringEvent.objects.create(
            attempt=attempt,
            event_type=CameraMonitoringEvent.EventType.EXAM_STARTED,
            details=f'Camera required: {exam.require_camera}, verified: {camera_verified}',
        )
        if exam.require_camera and camera_verified:
            CameraMonitoringEvent.objects.create(
                attempt=attempt,
                event_type=CameraMonitoringEvent.EventType.PERMISSION_GRANTED,
                details='Pre-flight webcam verified via getUserMedia',
            )
        return redirect('examinations:exam_take', attempt_id=attempt.id)

    return render(
        request,
        'examinations/exam_preflight.html',
        {
            'exam': exam,
            'attempts_used': completed_attempts.count(),
        },
    )


@student_required
def exam_take_view(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam', 'exam__course'),
        pk=attempt_id,
        student=request.user,
    )
    exam = attempt.exam

    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return redirect('examinations:exam_result', attempt_id=attempt.id)

    # Server-enforced timeout check
    if request.method == 'GET' and attempt.is_expired:
        finalize_exam_attempt(attempt, auto_submitted=True)
        messages.info(request, 'Exam time expired; your saved answers were automatically submitted.')
        return redirect('examinations:exam_result', attempt_id=attempt.id)

    violation_count = attempt.monitoring_events.filter(
        event_type__in=[
            CameraMonitoringEvent.EventType.TAB_HIDDEN,
            CameraMonitoringEvent.EventType.FULLSCREEN_EXITED,
        ]
    ).count()
    if violation_count > exam.max_integrity_violations:
        finalize_exam_attempt(
            attempt,
            terminated_reason=(
                f'Exceeded maximum allowed integrity violations '
                f'({violation_count}/{exam.max_integrity_violations})'
            ),
        )
        messages.error(request, 'Your examination was automatically submitted because you exceeded the integrity violation limit.')
        return redirect('examinations:exam_result', attempt_id=attempt.id)

    questions = list(exam.questions.all())

    if request.method == 'POST':
        if attempt.paused_at:
            messages.warning(request, 'Resume the examination before submitting answers.')
            return redirect('examinations:exam_take', attempt_id=attempt.id)
        auto_flag = request.POST.get('auto_submit') == '1' or attempt.is_expired
        if attempt.is_expired:
            finalize_exam_attempt(attempt, auto_submitted=True)
            return redirect('examinations:exam_result', attempt_id=attempt.id)
        submitted_answers = {}
        for q in questions:
            val = request.POST.get(f'question_{q.id}', '').strip().upper()
            if val in ('A', 'B', 'C', 'D'):
                submitted_answers[str(q.id)] = val
        finalize_exam_attempt(attempt, submitted_answers=submitted_answers, auto_submitted=auto_flag)
        return redirect('examinations:exam_result', attempt_id=attempt.id)

    saved_answers = attempt.answers or {}
    return render(
        request,
        'examinations/exam_take.html',
        {
            'attempt': attempt,
            'exam': exam,
            'questions': questions,
            'saved_answers_json': json.dumps(saved_answers),
            'remaining_seconds': attempt.remaining_seconds,
            'violation_count': violation_count,
            'max_integrity_violations': exam.max_integrity_violations,
            'is_paused': bool(attempt.paused_at),
        },
    )


@student_required
@require_POST
@transaction.atomic
def exam_save_answer_api(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_for_update(),
        pk=attempt_id,
        student=request.user,
    )
    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return JsonResponse({'error': 'Exam attempt already submitted.'}, status=400)
    if attempt.paused_at:
        return JsonResponse({'error': 'Exam is paused until you return and resume.', 'paused': True}, status=409)
    if attempt.is_expired:
        finalize_exam_attempt(attempt, auto_submitted=True)
        return JsonResponse({'error': 'Time expired', 'auto_submitted': True}, status=400)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    qid = str(payload.get('question_id', '')).strip()
    option = str(payload.get('option', '')).strip().upper()
    if option not in ('A', 'B', 'C', 'D'):
        return JsonResponse({'error': 'Invalid option choice.'}, status=400)
    if not attempt.exam.questions.filter(pk=qid).exists():
        return JsonResponse({'error': 'Invalid question.'}, status=400)

    answers = dict(attempt.answers or {})
    answers[qid] = option
    attempt.answers = answers
    attempt.save(update_fields=['answers'])
    return JsonResponse({'saved': True, 'answered_count': len(answers)})


@student_required
@require_POST
@transaction.atomic
def exam_monitoring_event_api(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_for_update().select_related('exam'),
        pk=attempt_id,
        student=request.user,
    )
    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return JsonResponse({'recorded': False})
    if attempt.is_expired:
        finalize_exam_attempt(attempt, auto_submitted=True)
        return JsonResponse({
            'recorded': False,
            'auto_submitted': True,
            'redirect_url': reverse('examinations:exam_result', args=[attempt.id]),
        })

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    event_type = payload.get('event_type', '')
    valid_types = dict(CameraMonitoringEvent.EventType.choices)
    if event_type not in valid_types:
        return JsonResponse({'error': 'Unknown event type'}, status=400)

    client_event_types = {
        CameraMonitoringEvent.EventType.PERMISSION_GRANTED,
        CameraMonitoringEvent.EventType.PERMISSION_DENIED,
        CameraMonitoringEvent.EventType.CAMERA_DISCONNECTED,
        CameraMonitoringEvent.EventType.CAMERA_RESTORED,
        CameraMonitoringEvent.EventType.FULLSCREEN_ENTERED,
        CameraMonitoringEvent.EventType.FULLSCREEN_EXITED,
        CameraMonitoringEvent.EventType.TAB_HIDDEN,
    }
    if event_type not in client_event_types:
        return JsonResponse({'error': 'Event type cannot be submitted by the browser.'}, status=400)

    details = str(payload.get('details', ''))[:255]
    violation_types = {
        CameraMonitoringEvent.EventType.TAB_HIDDEN,
        CameraMonitoringEvent.EventType.FULLSCREEN_EXITED,
    }
    is_violation = event_type in violation_types

    if is_violation:
        duplicate_in_pause = attempt.paused_at and attempt.monitoring_events.filter(
            event_type=event_type,
            created_at__gte=attempt.paused_at,
        ).exists()
        if not duplicate_in_pause:
            if not attempt.paused_at:
                attempt.paused_at = timezone.now()
                attempt.save(update_fields=['paused_at'])
            CameraMonitoringEvent.objects.create(
                attempt=attempt,
                event_type=event_type,
                details=details,
            )
    else:
        CameraMonitoringEvent.objects.create(
            attempt=attempt,
            event_type=event_type,
            details=details,
        )

    violation_count = attempt.monitoring_events.filter(event_type__in=violation_types).count()
    max_violations = attempt.exam.max_integrity_violations
    terminated = is_violation and violation_count > max_violations
    if terminated:
        finalize_exam_attempt(
            attempt,
            terminated_reason=(
                f'Exceeded maximum allowed integrity violations '
                f'({violation_count}/{max_violations})'
            ),
        )

    return JsonResponse({
        'recorded': True,
        'violation_count': violation_count,
        'max_violations': max_violations,
        'paused': bool(attempt.paused_at),
        'terminated': terminated,
        'redirect_url': reverse('examinations:exam_result', args=[attempt.id]) if terminated else '',
    })


@student_required
@require_POST
@transaction.atomic
def exam_resume_api(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_for_update(),
        pk=attempt_id,
        student=request.user,
    )
    if attempt.status != ExamAttempt.Status.IN_PROGRESS:
        return JsonResponse({'error': 'Exam attempt already submitted.'}, status=400)

    if attempt.is_expired:
        finalize_exam_attempt(attempt, auto_submitted=True)
        return JsonResponse({
            'error': 'Time expired.',
            'auto_submitted': True,
            'redirect_url': reverse('examinations:exam_result', args=[attempt.id]),
        }, status=400)

    if attempt.paused_at:
        resumed_at = timezone.now()
        paused_duration = resumed_at - attempt.paused_at
        attempt.expires_at += paused_duration
        attempt.paused_at = None
        attempt.save(update_fields=['expires_at', 'paused_at'])
        CameraMonitoringEvent.objects.create(
            attempt=attempt,
            event_type=CameraMonitoringEvent.EventType.EXAM_RESUMED,
            details='Student returned to the exam and resumed the paused attempt',
        )

    return JsonResponse({
        'resumed': True,
        'remaining_seconds': attempt.remaining_seconds,
    })


@login_required
def exam_result_view(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam', 'exam__course', 'student'),
        pk=attempt_id,
    )
    is_owner = attempt.student_id == request.user.id
    is_instructor = attempt.exam.created_by_id == request.user.id
    if not (is_owner or is_instructor or request.user.is_admin_role):
        raise PermissionDenied('You do not have permission to view this examination attempt.')

    if attempt.status == ExamAttempt.Status.IN_PROGRESS:
        return redirect('examinations:exam_take', attempt_id=attempt.id)

    can_see_score = is_instructor or request.user.is_admin_role or attempt.exam.show_results_immediately
    can_review_answers = is_instructor or request.user.is_admin_role or (
        attempt.exam.show_results_immediately and attempt.exam.allow_answer_review
    )

    review_items = []
    if can_review_answers:
        detailed = attempt.detailed_results or {}
        for q in attempt.exam.questions.all():
            info = detailed.get(str(q.id), {})
            selected = info.get('selected', '')
            review_items.append({
                'question': q,
                'selected': selected,
                'selected_text': q.get_option_text(selected) if selected else 'Not answered',
                'correct_text': q.get_option_text(q.correct_option),
                'is_correct': bool(info.get('is_correct', False)),
                'marks': info.get('marks', 0),
            })

    monitoring_events = attempt.monitoring_events.all()
    disconnect_count = monitoring_events.filter(
        event_type__in=[
            CameraMonitoringEvent.EventType.CAMERA_DISCONNECTED,
            CameraMonitoringEvent.EventType.PERMISSION_DENIED,
        ]
    ).count()

    return render(
        request,
        'examinations/exam_result.html',
        {
            'attempt': attempt,
            'exam': attempt.exam,
            'can_see_score': can_see_score,
            'can_review_answers': can_review_answers,
            'review_items': review_items,
            'monitoring_events': monitoring_events,
            'disconnect_count': disconnect_count,
        },
    )


# ---------------- Teacher Exam Authoring & Review ----------------

@teacher_required
def exam_create_view(request):
    form = ExamForm(request.POST or None, teacher=request.user)
    if request.method == 'POST' and form.is_valid():
        exam = form.save(commit=False)
        exam.created_by = request.user
        exam.save()
        if exam.is_published:
            _notify_exam_students(
                exam,
                f'Upcoming Examination: {exam.title}',
                f'{exam.course.title} ({exam.duration_minutes} mins). Review rules before starting.',
                Notification.NotificationType.EXAM,
                f'/examinations/{exam.id}/start/',
            )
        log_activity(request.user, 'Created examination', category='examination', target=exam.title)
        messages.success(request, f'Exam "{exam.title}" created. Add questions below.')
        return redirect('examinations:exam_edit', exam_id=exam.id)
    return render(request, 'examinations/exam_form.html', {'form': form, 'is_edit': False})


@teacher_required
def exam_edit_view(request, exam_id):
    exam = get_object_or_404(Exam, pk=exam_id, created_by=request.user)
    exam_form = ExamForm(request.POST if request.POST.get('action') == 'update_exam' else None, instance=exam, teacher=request.user)
    question_form = ExamQuestionForm(request.POST if request.POST.get('action') == 'add_question' else None)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_exam' and exam_form.is_valid():
            was_published = exam.is_published
            updated = exam_form.save()
            if updated.is_published and not was_published:
                _notify_exam_students(
                    updated,
                    f'Examination Published: {updated.title}',
                    f'You can now review rules and attempt "{updated.title}" in {updated.course.title}.',
                    Notification.NotificationType.EXAM,
                    f'/examinations/{updated.id}/start/',
                )
            messages.success(request, 'Examination settings updated.')
            return redirect('examinations:exam_edit', exam_id=exam.id)
        elif action == 'add_question' and question_form.is_valid():
            q = question_form.save(commit=False)
            q.exam = exam
            q.order = exam.questions.count() + 1
            q.save()
            messages.success(request, 'Question added to examination.')
            return redirect('examinations:exam_edit', exam_id=exam.id)

    questions = exam.questions.all()
    return render(
        request,
        'examinations/exam_edit.html',
        {
            'exam': exam,
            'exam_form': exam_form,
            'question_form': question_form,
            'questions': questions,
        },
    )


@teacher_required
@require_POST
def exam_delete_question_view(request, exam_id, question_id):
    exam = get_object_or_404(Exam, pk=exam_id, created_by=request.user)
    question = get_object_or_404(ExamQuestion, pk=question_id, exam=exam)
    question.delete()
    messages.info(request, 'Exam question removed.')
    return redirect('examinations:exam_edit', exam_id=exam.id)


@teacher_required
def exam_teacher_attempts_view(request, exam_id):
    exam = get_object_or_404(Exam.objects.select_related('course'), pk=exam_id, created_by=request.user)
    attempts = (
        exam.attempts.select_related('student')
        .prefetch_related('monitoring_events')
        .order_by('-started_at')
    )
    return render(
        request,
        'examinations/exam_attempts.html',
        {'exam': exam, 'attempts': attempts},
    )
