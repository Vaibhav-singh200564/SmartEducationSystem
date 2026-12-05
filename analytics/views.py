"""Performance analytics views and DRF JSON endpoints with course and date filters."""

import json
from datetime import date as dt_date
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import CustomUser
from accounts.permissions import IsStudent
from analytics.models import LearningRecommendation
from analytics.services import (
    get_admin_metrics,
    get_student_metrics,
    get_teacher_metrics,
    refresh_student_recommendations,
)
from assessments.models import AssignmentSubmission, QuizAttempt
from attendance.models import Attendance
from courses.models import Category, Course, Enrollment
from examinations.models import ExamAttempt


def _parse_date(val):
    if not val:
        return None
    try:
        return dt_date.fromisoformat(val)
    except ValueError:
        return None


@login_required
def performance_analytics_view(request):
    user = request.user
    if user.is_teacher and not user.is_approved_teacher:
        return redirect('accounts:teacher_pending')

    course_filter = request.GET.get('course', '').strip()
    date_from = _parse_date(request.GET.get('date_from', '').strip())
    date_to = _parse_date(request.GET.get('date_to', '').strip())

    if user.is_student:
        metrics = get_student_metrics(user)
        enrollments = metrics['enrollments']
        enrolled_courses = [e.course for e in enrollments]

        attempts_qs = QuizAttempt.objects.filter(student=user).select_related('quiz', 'quiz__course').order_by('completed_at')
        exams_qs = ExamAttempt.objects.filter(student=user).exclude(status=ExamAttempt.Status.IN_PROGRESS).select_related('exam', 'exam__course').order_by('submitted_at')
        subs_qs = AssignmentSubmission.objects.filter(student=user, marks_obtained__isnull=False).select_related('assignment', 'assignment__course').order_by('updated_at')
        att_qs = Attendance.objects.filter(student=user).order_by('date')

        if course_filter:
            attempts_qs = attempts_qs.filter(quiz__course_id=course_filter)
            exams_qs = exams_qs.filter(exam__course_id=course_filter)
            subs_qs = subs_qs.filter(assignment__course_id=course_filter)
            att_qs = att_qs.filter(course_id=course_filter)
            enrollments = enrollments.filter(course_id=course_filter)
        if date_from:
            attempts_qs = attempts_qs.filter(completed_at__date__gte=date_from)
            exams_qs = exams_qs.filter(submitted_at__date__gte=date_from)
            subs_qs = subs_qs.filter(updated_at__date__gte=date_from)
            att_qs = att_qs.filter(date__gte=date_from)
        if date_to:
            attempts_qs = attempts_qs.filter(completed_at__date__lte=date_to)
            exams_qs = exams_qs.filter(submitted_at__date__lte=date_to)
            subs_qs = subs_qs.filter(updated_at__date__lte=date_to)
            att_qs = att_qs.filter(date__lte=date_to)

        attempts = list(attempts_qs)
        exams = list(exams_qs)
        subs = list(subs_qs)

        quiz_labels = [a.quiz.title[:20] for a in attempts[-10:]]
        quiz_scores = [float(a.percentage) for a in attempts[-10:]]

        exam_labels = [e.exam.title[:20] for e in exams[-10:]]
        exam_scores = [float(e.percentage) for e in exams[-10:]]

        assignment_labels = [s.assignment.title[:20] for s in subs[-10:]]
        assignment_scores = [
            round((float(s.marks_obtained) / float(s.assignment.max_marks)) * 100, 1) if s.assignment.max_marks > 0 else 0
            for s in subs[-10:]
        ]

        course_labels = [e.course.title[:22] for e in enrollments]
        course_progress = [float(e.progress_percent) for e in enrollments]

        att_dates = list(att_qs.values_list('date', flat=True).distinct())[-10:]
        att_trend_labels = [d.strftime('%b %d') for d in att_dates]
        att_trend_values = []
        for d in att_dates:
            day_qs = att_qs.filter(date=d)
            day_tot = day_qs.count()
            day_pres = day_qs.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE]).count()
            att_trend_values.append(round((day_pres / day_tot) * 100, 1) if day_tot else 0)

        topic_labels = [t['topic'] for t in metrics['topic_analysis']['topic_averages'][:8]]
        topic_scores = [t['average'] for t in metrics['topic_analysis']['topic_averages'][:8]]

        recommendations = LearningRecommendation.objects.filter(student=user, is_dismissed=False)[:6]
        if not recommendations.exists():
            recommendations = refresh_student_recommendations(user)[:6]

        chart_payload = {
            'quiz_labels': quiz_labels,
            'quiz_scores': quiz_scores,
            'exam_labels': exam_labels,
            'exam_scores': exam_scores,
            'assignment_labels': assignment_labels,
            'assignment_scores': assignment_scores,
            'course_labels': course_labels,
            'course_progress': course_progress,
            'topic_labels': topic_labels,
            'topic_scores': topic_scores,
            'att_trend_labels': att_trend_labels,
            'att_trend_values': att_trend_values,
            'weekly_labels': metrics['weekly_activity']['labels'],
            'weekly_counts': metrics['weekly_activity']['counts'],
        }
        return render(
            request,
            'analytics/performance_analytics.html',
            {
                'role_mode': 'student',
                'metrics': metrics,
                'recommendations': recommendations,
                'filter_courses': enrolled_courses,
                'course_filter': course_filter,
                'date_from': date_from.isoformat() if date_from else '',
                'date_to': date_to.isoformat() if date_to else '',
                'chart_json': json.dumps(chart_payload),
            },
        )

    if user.is_teacher:
        metrics = get_teacher_metrics(user)
        courses = metrics['courses']
        course_ids = list(courses.values_list('id', flat=True))
        enrollments_qs = Enrollment.objects.filter(course_id__in=course_ids).select_related('student', 'course')
        if course_filter:
            enrollments_qs = enrollments_qs.filter(course_id=course_filter)

        chart_payload = {
            'course_labels': metrics['course_chart_labels'],
            'course_scores': metrics['course_chart_scores'],
            'course_completion': metrics['course_chart_completion'],
        }
        return render(
            request,
            'analytics/performance_analytics.html',
            {
                'role_mode': 'teacher',
                'metrics': metrics,
                'enrollments': enrollments_qs.order_by('-progress_percent')[:25],
                'filter_courses': courses,
                'course_filter': course_filter,
                'date_from': date_from.isoformat() if date_from else '',
                'date_to': date_to.isoformat() if date_to else '',
                'chart_json': json.dumps(chart_payload),
            },
        )

    # Admin analytics
    metrics = get_admin_metrics()
    categories = Category.objects.annotate(
        course_count=Count('courses', distinct=True),
        enrollment_count=Count('courses__enrollments', distinct=True),
    )
    top_courses = Course.objects.annotate(
        student_count=Count('enrollments', distinct=True),
        avg_score=Avg('quizzes__attempts__percentage'),
    ).order_by('-student_count')[:8]

    chart_payload = {
        'category_labels': [c.name for c in categories],
        'category_enrollments': [c.enrollment_count for c in categories],
        'role_counts': [
            CustomUser.objects.filter(role=CustomUser.Role.STUDENT).count(),
            CustomUser.objects.filter(role=CustomUser.Role.TEACHER).count(),
            CustomUser.objects.filter(role=CustomUser.Role.ADMIN).count(),
        ],
    }
    return render(
        request,
        'analytics/performance_analytics.html',
        {
            'role_mode': 'admin',
            'metrics': metrics,
            'top_courses': top_courses,
            'chart_json': json.dumps(chart_payload),
        },
    )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def analytics_summary_api(request):
    user = request.user
    if user.is_student:
        metrics = get_student_metrics(user)
        return Response({
            'role': 'student',
            'total_enrolled': metrics['total_enrolled'],
            'completed_courses': metrics['completed_courses'],
            'pending_assignments': metrics['pending_assignments_count'],
            'avg_quiz_score': metrics['avg_quiz_score'],
            'avg_exam_score': metrics['avg_exam_score'],
            'avg_assignment_score': metrics['avg_assignment_score'],
            'attendance_percentage': metrics['attendance_percentage'],
            'weekly_activity_total': metrics['weekly_activity']['total'],
            'weak_topics': metrics['topic_analysis']['weak_topics'],
            'strong_topics': metrics['topic_analysis']['strong_topics'],
        })
    if user.is_approved_teacher:
        metrics = get_teacher_metrics(user)
        return Response({
            'role': 'teacher',
            'total_courses': metrics['total_courses'],
            'total_students': metrics['total_students'],
            'pending_evaluations': metrics['pending_evaluations_count'],
            'avg_class_performance': metrics['avg_class_performance'],
        })
    metrics = get_admin_metrics()
    return Response({
        'role': 'admin',
        'total_students': metrics['total_students'],
        'total_teachers': metrics['total_teachers'],
        'total_courses': metrics['total_courses'],
        'total_enrollments': metrics['total_enrollments'],
        'avg_platform_score': metrics['avg_platform_score'],
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsStudent])
def refresh_recommendations_api(request):
    recs = refresh_student_recommendations(request.user)
    return Response({
        'refreshed': True,
        'count': recs.count(),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsStudent])
def dismiss_recommendation_api(request, rec_id):
    rec = get_object_or_404(LearningRecommendation, pk=rec_id, student=request.user)
    rec.is_dismissed = True
    rec.save(update_fields=['is_dismissed'])
    return Response({'dismissed': True})
