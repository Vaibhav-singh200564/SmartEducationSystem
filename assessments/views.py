"""Views for quizzes, automated grading, AI quiz generation, and assignments."""

import os
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import student_required, teacher_required
from ai_assistant.services import generate_quiz_questions
from analytics.services import refresh_student_recommendations
from assessments.forms import (
    AIQuizGeneratorForm,
    AssignmentForm,
    AssignmentSubmissionForm,
    GradeSubmissionForm,
    QuestionForm,
    QuizForm,
)
from assessments.models import (
    Assignment,
    AssignmentSubmission,
    AssignmentSubmissionHistory,
    Question,
    Quiz,
    QuizAttempt,
)
from core.models import log_activity
from courses.models import Enrollment
from notifications.models import Notification


def _notify_course_students(course, title, message, notif_type, link):
    student_ids = Enrollment.objects.filter(course=course).values_list('student_id', flat=True)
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


@login_required
def quiz_list_view(request):
    if request.user.is_teacher:
        quizzes = Quiz.objects.filter(created_by=request.user).select_related('course')
    elif request.user.is_admin_role:
        quizzes = Quiz.objects.all().select_related('course', 'created_by')
    else:
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        quizzes = Quiz.objects.filter(course_id__in=enrolled_ids, is_published=True).select_related('course')

    attempts = (
        QuizAttempt.objects.filter(student=request.user).select_related('quiz', 'quiz__course')[:10]
        if request.user.is_student
        else []
    )
    return render(request, 'assessments/quiz_list.html', {'quizzes': quizzes, 'attempts': attempts})


@student_required
def take_quiz_view(request, quiz_id):
    quiz = get_object_or_404(Quiz.objects.select_related('course'), pk=quiz_id, is_published=True)
    is_enrolled = Enrollment.objects.filter(student=request.user, course=quiz.course).exists()
    if not is_enrolled:
        messages.warning(request, 'Please enroll in the course before attempting its quizzes.')
        return redirect('courses:detail', slug=quiz.course.slug)

    questions = list(quiz.questions.all())
    if not questions:
        messages.warning(request, 'This quiz does not have any questions yet.')
        return redirect('courses:learn', slug=quiz.course.slug)

    attempts_used = QuizAttempt.objects.filter(quiz=quiz, student=request.user).count()
    if attempts_used >= quiz.max_attempts:
        latest = QuizAttempt.objects.filter(quiz=quiz, student=request.user).first()
        messages.info(request, f'You have used all {quiz.max_attempts} attempts for this quiz.')
        return redirect('assessments:quiz_result', attempt_id=latest.id)

    if request.method == 'POST':
        total_points = 0
        earned_points = 0
        answers_detail = {}

        for q in questions:
            selected = request.POST.get(f'question_{q.id}', '').strip().upper()
            is_correct = selected == q.correct_option
            total_points += q.points
            if is_correct:
                earned_points += q.points

            answers_detail[str(q.id)] = {
                'selected': selected,
                'correct': q.correct_option,
                'is_correct': is_correct,
                'topic_tag': q.topic_tag or quiz.course.title,
                'points': q.points if is_correct else 0,
            }

        pct = round((earned_points / total_points) * 100, 2) if total_points > 0 else 0
        passed = pct >= quiz.passing_score

        attempt = QuizAttempt.objects.create(
            quiz=quiz,
            student=request.user,
            score=Decimal(str(earned_points)),
            total_points=total_points,
            percentage=Decimal(str(pct)),
            passed=passed,
            answers=answers_detail,
        )

        refresh_student_recommendations(request.user)
        Notification.objects.create(
            recipient=request.user,
            title=f'Quiz Graded: {quiz.title}',
            message=f'You scored {pct}% ({earned_points}/{total_points}). {"Passed!" if passed else "Review explanations to improve."}',
            notification_type=Notification.NotificationType.GRADE,
            link=f'/assessments/attempts/{attempt.id}/result/',
        )
        log_activity(request.user, 'Completed quiz', category='assessment', target=f'{quiz.title} ({pct}%)')
        return redirect('assessments:quiz_result', attempt_id=attempt.id)

    return render(
        request,
        'assessments/quiz_take.html',
        {
            'quiz': quiz,
            'questions': questions,
            'attempts_used': attempts_used,
        },
    )


@login_required
def quiz_result_view(request, attempt_id):
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related('quiz', 'quiz__course', 'student'),
        pk=attempt_id,
    )
    if (
        attempt.student != request.user
        and attempt.quiz.created_by != request.user
        and not request.user.is_admin_role
    ):
        raise PermissionDenied('You cannot view this quiz attempt.')

    questions = attempt.quiz.questions.all()
    answers_map = attempt.answers or {}
    review_items = []
    for q in questions:
        info = answers_map.get(str(q.id), {})
        selected = info.get('selected', '')
        is_correct = bool(info.get('is_correct', False))
        review_items.append({
            'question': q,
            'selected': selected,
            'selected_text': q.get_option_text(selected) if selected else 'Not answered',
            'correct_text': q.get_option_text(q.correct_option),
            'is_correct': is_correct,
        })

    history = QuizAttempt.objects.filter(quiz=attempt.quiz, student=attempt.student).order_by('-completed_at')

    return render(
        request,
        'assessments/quiz_result.html',
        {
            'attempt': attempt,
            'quiz': attempt.quiz,
            'review_items': review_items,
            'history': history,
        },
    )


# ---------------- Teacher Quiz & AI Quiz Generator ----------------

@teacher_required
def quiz_create_view(request):
    form = QuizForm(request.POST or None, teacher=request.user)
    if request.method == 'POST' and form.is_valid():
        quiz = form.save(commit=False)
        quiz.created_by = request.user
        quiz.save()
        log_activity(request.user, 'Created quiz', category='assessment', target=quiz.title)
        messages.success(request, f'Quiz "{quiz.title}" created. Add questions below.')
        return redirect('assessments:quiz_edit', quiz_id=quiz.id)
    return render(request, 'assessments/quiz_form.html', {'form': form, 'is_edit': False})


@teacher_required
def quiz_edit_view(request, quiz_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id, created_by=request.user)
    quiz_form = QuizForm(request.POST if request.POST.get('action') == 'update_quiz' else None, instance=quiz, teacher=request.user)
    question_form = QuestionForm(request.POST if request.POST.get('action') == 'add_question' else None)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_quiz' and quiz_form.is_valid():
            was_published = quiz.is_published
            updated = quiz_form.save()
            if updated.is_published and not was_published:
                _notify_course_students(
                    updated.course,
                    f'New Quiz Available: {updated.title}',
                    f'A new quiz has been published in {updated.course.title}.',
                    Notification.NotificationType.QUIZ,
                    f'/assessments/quizzes/{updated.id}/take/',
                )
            messages.success(request, 'Quiz settings updated.')
            return redirect('assessments:quiz_edit', quiz_id=quiz.id)
        elif action == 'add_question' and question_form.is_valid():
            q = question_form.save(commit=False)
            q.quiz = quiz
            q.order = quiz.questions.count() + 1
            q.save()
            messages.success(request, 'Question added to quiz.')
            return redirect('assessments:quiz_edit', quiz_id=quiz.id)

    questions = quiz.questions.all()
    return render(
        request,
        'assessments/quiz_edit.html',
        {
            'quiz': quiz,
            'quiz_form': quiz_form,
            'question_form': question_form,
            'questions': questions,
        },
    )


@teacher_required
@require_POST
def delete_question_view(request, quiz_id, question_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id, created_by=request.user)
    question = get_object_or_404(Question, pk=question_id, quiz=quiz)
    question.delete()
    messages.info(request, 'Question removed.')
    return redirect(request.POST.get('next') or 'assessments:quiz_edit', quiz_id=quiz.id)


@teacher_required
def ai_quiz_generator_view(request):
    form = AIQuizGeneratorForm(request.POST or None, teacher=request.user)
    if request.method == 'POST' and form.is_valid():
        course = form.cleaned_data['course']
        title = form.cleaned_data['title']
        topic = form.cleaned_data['topic']
        material = form.cleaned_data.get('material')
        source_text = form.cleaned_data.get('source_text', '')
        num_questions = form.cleaned_data['num_questions']
        difficulty = form.cleaned_data['difficulty']

        if material and material.content_text:
            source_text = f'{material.content_text}\n\n{source_text}'.strip()
        elif not source_text:
            # Include course lesson excerpts if available
            lesson_notes = '\n'.join(course.lessons.values_list('content', flat=True)[:3])
            source_text = lesson_notes

        generated_items, used_fallback = generate_quiz_questions(
            topic=topic,
            source_text=source_text,
            num_questions=num_questions,
            difficulty=difficulty,
        )

        quiz = Quiz.objects.create(
            course=course,
            title=title,
            description=f'AI-generated {difficulty} quiz covering {topic}.',
            created_by=request.user,
            is_published=False,
            is_ai_generated=True,
        )
        for idx, item in enumerate(generated_items, start=1):
            Question.objects.create(
                quiz=quiz,
                prompt=item['prompt'],
                option_a=item['option_a'],
                option_b=item['option_b'],
                option_c=item['option_c'],
                option_d=item['option_d'],
                correct_option=item['correct_option'],
                explanation=item['explanation'],
                topic_tag=item['topic_tag'],
                order=idx,
            )

        log_activity(request.user, 'Generated AI quiz draft', category='ai', target=quiz.title)
        if used_fallback:
            messages.info(
                request,
                'Generated quiz draft using Smart Offline Generator (no Gemini API key configured). Review & edit before publishing.',
            )
        else:
            messages.success(
                request,
                'AI generated your quiz questions via Gemini! Review and edit any question before publishing.',
            )
        return redirect('assessments:ai_quiz_review', quiz_id=quiz.id)

    return render(request, 'assessments/ai_quiz_generator.html', {'form': form})


@teacher_required
def ai_quiz_review_view(request, quiz_id):
    quiz = get_object_or_404(Quiz.objects.select_related('course'), pk=quiz_id, created_by=request.user)
    questions = list(quiz.questions.all())

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        for q in questions:
            if request.POST.get(f'delete_{q.id}') == '1':
                q.delete()
                continue
            q.prompt = request.POST.get(f'prompt_{q.id}', q.prompt).strip()
            q.option_a = request.POST.get(f'option_a_{q.id}', q.option_a).strip()
            q.option_b = request.POST.get(f'option_b_{q.id}', q.option_b).strip()
            q.option_c = request.POST.get(f'option_c_{q.id}', q.option_c).strip()
            q.option_d = request.POST.get(f'option_d_{q.id}', q.option_d).strip()
            correct = request.POST.get(f'correct_{q.id}', q.correct_option).strip().upper()
            if correct in ('A', 'B', 'C', 'D'):
                q.correct_option = correct
            q.explanation = request.POST.get(f'explanation_{q.id}', q.explanation).strip()
            q.topic_tag = request.POST.get(f'topic_{q.id}', q.topic_tag).strip()
            q.save()

        if action == 'publish':
            if quiz.questions.count() == 0:
                messages.error(request, 'Cannot publish a quiz with zero questions.')
                return redirect('assessments:ai_quiz_review', quiz_id=quiz.id)
            quiz.is_published = True
            quiz.save(update_fields=['is_published'])
            _notify_course_students(
                quiz.course,
                f'New Quiz Published: {quiz.title}',
                f'{request.user.display_name} published a new quiz in {quiz.course.title}.',
                Notification.NotificationType.QUIZ,
                f'/assessments/quizzes/{quiz.id}/take/',
            )
            log_activity(request.user, 'Published AI quiz', category='assessment', target=quiz.title)
            messages.success(request, f'Quiz "{quiz.title}" published to {quiz.course.title}!')
            return redirect('assessments:quiz_list')

        messages.success(request, 'Draft edits saved.')
        return redirect('assessments:ai_quiz_review', quiz_id=quiz.id)

    return render(
        request,
        'assessments/ai_quiz_review.html',
        {'quiz': quiz, 'questions': questions},
    )


# ---------------- Assignments & Submissions ----------------

@login_required
def assignment_list_view(request):
    if request.user.is_teacher:
        assignments = Assignment.objects.filter(created_by=request.user).select_related('course')
        submissions_map = {}
    elif request.user.is_admin_role:
        assignments = Assignment.objects.all().select_related('course', 'created_by')
        submissions_map = {}
    else:
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        assignments = (
            Assignment.objects.filter(course_id__in=enrolled_ids, is_published=True)
            .filter(Q(assigned_students__isnull=True) | Q(assigned_students=request.user))
            .distinct()
            .select_related('course')
        )
        subs = AssignmentSubmission.objects.filter(student=request.user, assignment__in=assignments)
        submissions_map = {s.assignment_id: s for s in subs}

    assignment_rows = [
        {'assignment': a, 'submission': submissions_map.get(a.id)}
        for a in assignments
    ]
    return render(
        request,
        'assessments/assignment_list.html',
        {'assignments': assignments, 'assignment_rows': assignment_rows},
    )


@login_required
def assignment_detail_view(request, assignment_id):
    assignment = get_object_or_404(Assignment.objects.select_related('course', 'created_by'), pk=assignment_id)

    if request.user.is_teacher and assignment.created_by == request.user:
        return redirect('assessments:assignment_evaluate', assignment_id=assignment.id)

    if request.user.is_student:
        if not Enrollment.objects.filter(student=request.user, course=assignment.course).exists():
            messages.warning(request, 'Enroll in the course to access this assignment.')
            return redirect('courses:detail', slug=assignment.course.slug)
        if assignment.assigned_students.exists() and not assignment.assigned_students.filter(pk=request.user.id).exists():
            raise PermissionDenied('This assignment was not assigned to your account.')
    elif not request.user.is_admin_role:
        raise PermissionDenied('Access denied.')

    submission = AssignmentSubmission.objects.filter(assignment=assignment, student=request.user).first()
    submission_history = submission.history.all() if submission else []

    can_submit = False
    block_reason = ''
    if request.user.is_student:
        is_returned = bool(submission and submission.status == AssignmentSubmission.Status.RESUBMIT)
        if submission and submission.status == AssignmentSubmission.Status.GRADED:
            block_reason = 'This assignment has already been graded.'
        elif submission and not is_returned and not assignment.allow_resubmit_before_deadline:
            block_reason = 'Resubmissions are disabled for this assignment.'
        elif assignment.is_overdue and not assignment.allow_late_submission and not is_returned:
            block_reason = 'The submission deadline has passed and late submissions are not accepted.'
        else:
            can_submit = True

    form = AssignmentSubmissionForm(request.POST or None, request.FILES or None, instance=submission)

    if request.method == 'POST' and request.user.is_student:
        if not can_submit:
            messages.error(request, block_reason or 'You cannot submit this assignment right now.')
            return redirect('assessments:assignment_detail', assignment_id=assignment.id)
        if form.is_valid():
            sub = form.save(commit=False)
            sub.assignment = assignment
            sub.student = request.user
            sub.status = AssignmentSubmission.Status.SUBMITTED
            sub.is_late = assignment.is_overdue
            sub.save()

            next_version = (submission.history.count() + 1) if submission else 1
            AssignmentSubmissionHistory.objects.create(
                submission=sub,
                version_number=next_version,
                submission_text=sub.submission_text,
                student_comment=sub.student_comment,
                file_name=os.path.basename(sub.file.name) if sub.file else '',
                is_late=sub.is_late,
            )

            Notification.objects.create(
                recipient=assignment.created_by,
                title='New Assignment Submission',
                message=f'{request.user.display_name} submitted "{assignment.title}" ({assignment.course.title}).',
                notification_type=Notification.NotificationType.ASSIGNMENT,
                link=f'/assessments/assignments/{assignment.id}/evaluate/',
            )
            log_activity(request.user, 'Submitted assignment', category='assessment', target=assignment.title)
            messages.success(request, 'Assignment submitted securely!')
            return redirect('assessments:assignment_detail', assignment_id=assignment.id)

    return render(
        request,
        'assessments/assignment_detail.html',
        {
            'assignment': assignment,
            'submission': submission,
            'submission_history': submission_history,
            'can_submit': can_submit,
            'block_reason': block_reason,
            'form': form,
        },
    )


@login_required
def download_assignment_reference_view(request, assignment_id):
    assignment = get_object_or_404(Assignment.objects.select_related('course'), pk=assignment_id)
    user = request.user
    allowed = (
        user.is_admin_role
        or assignment.created_by_id == user.id
        or (user.is_student and Enrollment.objects.filter(student=user, course=assignment.course).exists())
    )
    if not allowed:
        raise PermissionDenied('You do not have permission to download this reference file.')
    if not assignment.attachment:
        raise Http404('No reference file attached.')
    try:
        handle = assignment.attachment.open('rb')
    except FileNotFoundError:
        raise Http404('Reference file not found.')
    return FileResponse(handle, as_attachment=True, filename=os.path.basename(assignment.attachment.name))


@login_required
def download_submission_file_view(request, submission_id):
    submission = get_object_or_404(
        AssignmentSubmission.objects.select_related('assignment', 'assignment__course', 'student'),
        pk=submission_id,
    )
    user = request.user
    allowed = (
        user.is_admin_role
        or submission.student_id == user.id
        or submission.assignment.created_by_id == user.id
    )
    if not allowed:
        raise PermissionDenied('You do not have permission to access this submission file.')

    kind = request.GET.get('kind', 'submission')
    target_file = submission.graded_file if kind == 'graded' else submission.file
    if not target_file:
        raise Http404('Requested file is not available.')
    try:
        handle = target_file.open('rb')
    except FileNotFoundError:
        raise Http404('Submission file not found on storage.')
    return FileResponse(handle, as_attachment=True, filename=os.path.basename(target_file.name))


@teacher_required
def assignment_create_view(request):
    form = AssignmentForm(request.POST or None, request.FILES or None, teacher=request.user)
    if request.method == 'POST' and form.is_valid():
        assignment = form.save(commit=False)
        assignment.created_by = request.user
        assignment.save()
        form.save_m2m()
        if assignment.is_published:
            targeted = list(assignment.assigned_students.values_list('id', flat=True))
            if targeted:
                Notification.objects.bulk_create([
                    Notification(
                        recipient_id=sid,
                        title=f'New Assignment: {assignment.title}',
                        message=f'Due {assignment.due_date.strftime("%b %d, %Y %H:%M")} in {assignment.course.title}.',
                        notification_type=Notification.NotificationType.ASSIGNMENT,
                        link=f'/assessments/assignments/{assignment.id}/',
                    )
                    for sid in targeted
                ])
            else:
                _notify_course_students(
                    assignment.course,
                    f'New Assignment: {assignment.title}',
                    f'Due {assignment.due_date.strftime("%b %d, %Y %H:%M")} in {assignment.course.title}.',
                    Notification.NotificationType.ASSIGNMENT,
                    f'/assessments/assignments/{assignment.id}/',
                )
        log_activity(request.user, 'Created assignment', category='assessment', target=assignment.title)
        messages.success(request, f'Assignment "{assignment.title}" created.')
        return redirect('assessments:assignment_list')
    return render(request, 'assessments/assignment_form.html', {'form': form})


@teacher_required
def assignment_evaluate_view(request, assignment_id):
    assignment = get_object_or_404(Assignment.objects.select_related('course'), pk=assignment_id, created_by=request.user)
    submissions = assignment.submissions.select_related('student', 'student__student_profile').prefetch_related('history')

    if request.method == 'POST':
        sub_id = request.POST.get('submission_id')
        submission = get_object_or_404(AssignmentSubmission, pk=sub_id, assignment=assignment)
        grade_form = GradeSubmissionForm(
            request.POST,
            request.FILES,
            instance=submission,
            max_marks=assignment.max_marks,
        )
        if grade_form.is_valid():
            graded = grade_form.save(commit=False)
            graded.graded_by = request.user
            graded.graded_at = timezone.now()
            graded.save()
            notif_title = (
                f'Assignment Returned for Correction: {assignment.title}'
                if graded.status == AssignmentSubmission.Status.RESUBMIT
                else f'Assignment Graded: {assignment.title}'
            )
            score_part = f'Score: {graded.marks_obtained}/{assignment.max_marks}. ' if graded.marks_obtained is not None else ''
            Notification.objects.create(
                recipient=graded.student,
                title=notif_title,
                message=f'{score_part}Status: {graded.get_status_display()}.',
                notification_type=Notification.NotificationType.GRADE,
                link=f'/assessments/assignments/{assignment.id}/',
            )
            log_activity(
                request.user,
                'Evaluated assignment submission',
                category='assessment',
                target=f'{graded.student.display_name} - {assignment.title}',
            )
            messages.success(request, f'Saved evaluation for {graded.student.display_name}.')
            return redirect('assessments:assignment_evaluate', assignment_id=assignment.id)
        else:
            messages.error(request, 'Please check the marks, status, and feedback fields.')

    enrolled_count = Enrollment.objects.filter(course=assignment.course).count()
    return render(
        request,
        'assessments/assignment_evaluate.html',
        {
            'assignment': assignment,
            'submissions': submissions,
            'enrolled_count': enrolled_count,
        },
    )
