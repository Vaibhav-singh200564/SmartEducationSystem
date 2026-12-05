"""Landing page, role-aware dashboard router, and role dashboards."""

import json
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.models import CustomUser
from accounts.permissions import admin_required, student_required, teacher_required
from analytics.models import LearningRecommendation
from analytics.services import (
    get_admin_metrics,
    get_student_metrics,
    get_teacher_metrics,
    refresh_student_recommendations,
)
from assessments.models import QuizAttempt
from core.models import ActivityLog
from courses.models import Category, Course, CourseBookmark, Enrollment, Lesson
from doubts.models import Doubt, LiveDoubtSession
from examinations.models import Exam
from notifications.models import Announcement, ContentReport, Notification


def landing_view(request):
    published_courses = (
        Course.objects.filter(is_published=True)
        .select_related('category', 'teacher')
        .annotate(student_count=Count('enrollments', distinct=True), lesson_count=Count('lessons', distinct=True))
    )
    featured_courses = published_courses.order_by('-is_featured', '-created_at')[:8]
    free_courses = published_courses.filter(level=Course.Level.BEGINNER).order_by('-is_featured', '-created_at')[:4]
    if not free_courses.exists():
        free_courses = published_courses.order_by('-created_at')[:4]

    categories = Category.objects.annotate(
        course_count=Count('courses', filter=Q(courses__is_published=True))
    ).order_by('name')

    enrolled_ids = set()
    bookmarked_ids = set()
    if request.user.is_authenticated and request.user.is_student:
        enrolled_ids = set(
            Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        )
        bookmarked_ids = set(
            CourseBookmark.objects.filter(student=request.user).values_list('course_id', flat=True)
        )

    stats = {
        'courses': Course.objects.filter(is_published=True).count(),
        'students': CustomUser.objects.filter(role=CustomUser.Role.STUDENT).count(),
        'teachers': CustomUser.objects.filter(role=CustomUser.Role.TEACHER).count(),
        'categories': Category.objects.count(),
        'lessons': Lesson.objects.count(),
        'enrollments': Enrollment.objects.count(),
    }
    return render(
        request,
        'core/landing.html',
        {
            'featured_courses': featured_courses,
            'free_courses': free_courses,
            'categories': categories,
            'enrolled_ids': enrolled_ids,
            'bookmarked_ids': bookmarked_ids,
            'stats': stats,
        },
    )


@login_required
def dashboard_router_view(request):
    user = request.user
    if user.is_admin_role:
        return redirect('core:admin_dashboard')
    if user.is_teacher:
        if not user.is_approved_teacher:
            return redirect('accounts:teacher_pending')
        return redirect('core:teacher_dashboard')
    return redirect('core:student_dashboard')


@student_required
def student_dashboard_view(request):
    metrics = get_student_metrics(request.user)
    recommendations = LearningRecommendation.objects.filter(
        student=request.user, is_dismissed=False
    ).select_related('course', 'lesson')
    if not recommendations.exists():
        recommendations = refresh_student_recommendations(request.user).select_related('course', 'lesson')

    enrolled_ids = list(metrics['enrollments'].values_list('course_id', flat=True))
    recommended_courses = (
        Course.objects.filter(is_published=True)
        .exclude(id__in=enrolled_ids)
        .select_related('category', 'teacher')[:4]
    )

    recent_announcements = Announcement.objects.filter(is_active=True).filter(
        Q(audience__in=[Announcement.Audience.ALL, Announcement.Audience.STUDENTS])
        | Q(course_id__in=enrolled_ids)
    ).select_related('course', 'author')[:4]

    upcoming_deadlines = metrics['pending_assignments'].filter(due_date__gte=timezone.now())[:5]
    if not upcoming_deadlines.exists():
        upcoming_deadlines = metrics['pending_assignments'][:5]

    upcoming_exams = Exam.objects.filter(
        course_id__in=enrolled_ids,
        is_published=True,
    ).filter(Q(scheduled_end__isnull=True) | Q(scheduled_end__gte=timezone.now())).select_related('course')[:4]

    recent_doubts = Doubt.objects.filter(student=request.user).select_related('course')[:4]
    upcoming_live_sessions = LiveDoubtSession.objects.filter(
        course_id__in=enrolled_ids,
        status__in=[LiveDoubtSession.Status.SCHEDULED, LiveDoubtSession.Status.LIVE],
    ).select_related('course', 'teacher')[:3]

    recent_notifications = Notification.objects.filter(recipient=request.user)[:4]
    bookmarked_courses = CourseBookmark.objects.filter(student=request.user).select_related('course')[:4]

    progress_labels = [e.course.title[:18] for e in metrics['enrollments'][:6]]
    progress_values = [float(e.progress_percent) for e in metrics['enrollments'][:6]]

    chart_data = {
        'progress_labels': progress_labels,
        'progress_values': progress_values,
        'weekly_labels': metrics['weekly_activity']['labels'],
        'weekly_counts': metrics['weekly_activity']['counts'],
    }

    return render(
        request,
        'core/student_dashboard.html',
        {
            'metrics': metrics,
            'recommendations': recommendations[:4],
            'recommended_courses': recommended_courses,
            'upcoming_deadlines': upcoming_deadlines,
            'upcoming_exams': upcoming_exams,
            'recent_doubts': recent_doubts,
            'upcoming_live_sessions': upcoming_live_sessions,
            'recent_announcements': recent_announcements,
            'recent_notifications': recent_notifications,
            'bookmarked_courses': bookmarked_courses,
            'chart_json': json.dumps(chart_data),
        },
    )


@teacher_required
def teacher_dashboard_view(request):
    metrics = get_teacher_metrics(request.user)
    course_ids = list(metrics['courses'].values_list('id', flat=True))

    upcoming_exams = Exam.objects.filter(
        created_by=request.user,
        is_published=True,
    ).select_related('course')[:4]
    open_doubts = Doubt.objects.filter(
        course_id__in=course_ids,
    ).exclude(status=Doubt.Status.RESOLVED).select_related('course', 'student')[:5]
    upcoming_live_sessions = LiveDoubtSession.objects.filter(
        teacher=request.user,
        status__in=[LiveDoubtSession.Status.SCHEDULED, LiveDoubtSession.Status.LIVE],
    ).select_related('course')[:4]
    recent_activities = ActivityLog.objects.filter(
        Q(actor=request.user) | Q(category__in=['course', 'assessment', 'examination', 'doubt'])
    ).select_related('actor')[:6]

    chart_data = {
        'course_labels': metrics['course_chart_labels'],
        'course_scores': metrics['course_chart_scores'],
        'course_completion': metrics['course_chart_completion'],
    }
    return render(
        request,
        'core/teacher_dashboard.html',
        {
            'metrics': metrics,
            'upcoming_exams': upcoming_exams,
            'open_doubts': open_doubts,
            'open_doubts_count': Doubt.objects.filter(course_id__in=course_ids).exclude(status=Doubt.Status.RESOLVED).count(),
            'upcoming_live_sessions': upcoming_live_sessions,
            'recent_activities': recent_activities,
            'chart_json': json.dumps(chart_data),
        },
    )


@admin_required
def admin_dashboard_view(request):
    metrics = get_admin_metrics()
    recent_activities = ActivityLog.objects.select_related('actor')[:10]
    open_reports = ContentReport.objects.filter(status=ContentReport.Status.OPEN).select_related('reporter', 'course')[:5]
    categories = Category.objects.annotate(course_count=Count('courses', distinct=True))

    chart_data = {
        'category_labels': [c.name for c in categories],
        'category_counts': [c.course_count for c in categories],
        'role_counts': [
            metrics['total_students'],
            metrics['total_teachers'],
            CustomUser.objects.filter(role=CustomUser.Role.ADMIN).count(),
        ],
    }

    return render(
        request,
        'core/admin_dashboard.html',
        {
            'metrics': metrics,
            'recent_activities': recent_activities,
            'open_reports': open_reports,
            'open_reports_count': ContentReport.objects.filter(status=ContentReport.Status.OPEN).count(),
            'chart_json': json.dumps(chart_data),
        },
    )


@admin_required
def admin_activity_log_view(request):
    category = request.GET.get('category', '').strip()
    logs = ActivityLog.objects.select_related('actor')
    if category:
        logs = logs.filter(category=category)
    categories = ActivityLog.objects.values_list('category', flat=True).distinct()
    return render(
        request,
        'core/admin_activity.html',
        {'logs': logs[:100], 'categories': categories, 'selected_category': category},
    )
