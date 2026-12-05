"""Smart Performance Analytics and Personalized Learning Recommendation engine."""

from collections import defaultdict
from datetime import timedelta
from django.db.models import Avg, Count, Q
from django.utils import timezone

from accounts.models import CustomUser, TeacherProfile
from analytics.models import LearningRecommendation
from assessments.models import Assignment, AssignmentSubmission, QuizAttempt
from attendance.models import Attendance
from core.models import ActivityLog
from courses.models import Course, Enrollment, StudyMaterial
from doubts.models import Doubt
from examinations.models import ExamAttempt


def get_student_attendance_summary(student):
    records = Attendance.objects.filter(student=student).select_related('course')
    total = records.count()
    present_equiv = records.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE]).count()
    excused = records.filter(status=Attendance.Status.EXCUSED).count()
    effective_total = max(total - excused, 0)
    percentage = round((present_equiv / effective_total) * 100, 1) if effective_total > 0 else 100.0 if total > 0 else 0.0

    per_course = []
    course_ids = records.values_list('course_id', flat=True).distinct()
    for cid in course_ids:
        c_qs = records.filter(course_id=cid)
        c_total = c_qs.count()
        c_present = c_qs.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE]).count()
        c_excused = c_qs.filter(status=Attendance.Status.EXCUSED).count()
        c_eff = max(c_total - c_excused, 0)
        c_pct = round((c_present / c_eff) * 100, 1) if c_eff > 0 else 100.0
        per_course.append({
            'course': c_qs.first().course,
            'total': c_total,
            'present': c_present,
            'absent': c_qs.filter(status=Attendance.Status.ABSENT).count(),
            'late': c_qs.filter(status=Attendance.Status.LATE).count(),
            'percentage': c_pct,
        })

    return {
        'total_sessions': total,
        'present_count': present_equiv,
        'absent_count': records.filter(status=Attendance.Status.ABSENT).count(),
        'late_count': records.filter(status=Attendance.Status.LATE).count(),
        'percentage': percentage,
        'per_course': per_course,
    }


def analyze_student_topics(student):
    """Analyze quiz attempt answer breakdowns and course scores to identify strong/weak subjects."""
    attempts = QuizAttempt.objects.filter(student=student).select_related('quiz__course')
    topic_scores = defaultdict(list)
    course_scores = defaultdict(list)

    for attempt in attempts:
        course_title = attempt.quiz.course.title
        course_scores[course_title].append(float(attempt.percentage))
        answers = attempt.answers or {}
        if isinstance(answers, dict):
            for _, detail in answers.items():
                if isinstance(detail, dict):
                    tag = detail.get('topic_tag') or course_title
                    is_correct = 100.0 if detail.get('is_correct') else 0.0
                    topic_scores[tag].append(is_correct)

    topic_averages = [
        {
            'topic': topic,
            'average': round(sum(vals) / len(vals), 1),
            'count': len(vals),
        }
        for topic, vals in topic_scores.items()
        if vals
    ]
    topic_averages.sort(key=lambda x: x['average'])

    course_averages = [
        {
            'course': cname,
            'average': round(sum(vals) / len(vals), 1),
            'attempts': len(vals),
        }
        for cname, vals in course_scores.items()
        if vals
    ]

    weak_topics = [t for t in topic_averages if t['average'] < 70]
    strong_topics = [t for t in reversed(topic_averages) if t['average'] >= 70]

    return {
        'topic_averages': topic_averages,
        'course_averages': course_averages,
        'weak_topics': weak_topics,
        'strong_topics': strong_topics,
    }


def refresh_student_recommendations(student):
    """Generate fresh personalized learning recommendations from weak topics, progress, and interests."""
    if not student.is_student:
        return LearningRecommendation.objects.none()

    LearningRecommendation.objects.filter(student=student, is_dismissed=False).delete()

    enrollments = list(Enrollment.objects.filter(student=student).select_related('course', 'course__category'))
    enrolled_course_ids = {e.course_id for e in enrollments}
    topic_analysis = analyze_student_topics(student)
    weak_topics = topic_analysis['weak_topics']

    created = []

    # 1. Recommend study materials / review lessons for weak quiz topics
    for wt in weak_topics[:3]:
        topic_name = wt['topic']
        avg_score = wt['average']
        matching_material = StudyMaterial.objects.filter(
            Q(title__icontains=topic_name) | Q(content_text__icontains=topic_name) | Q(course__topics_tags__icontains=topic_name)
        ).select_related('course', 'lesson').first()

        if matching_material:
            created.append(LearningRecommendation.objects.create(
                student=student,
                course=matching_material.course,
                lesson=matching_material.lesson,
                material=matching_material,
                title=f'Review "{matching_material.title}"',
                weak_topic=topic_name,
                reason=f'Your accuracy on "{topic_name}" is {avg_score}%. Reviewing this resource will strengthen your fundamentals.',
                recommendation_type=LearningRecommendation.RecommendationType.MATERIAL,
                priority_score=95,
            ))
        else:
            # Recommend a related course or AI practice
            related_course = Course.objects.filter(
                is_published=True
            ).filter(
                Q(title__icontains=topic_name) | Q(topics_tags__icontains=topic_name) | Q(description__icontains=topic_name)
            ).first()
            created.append(LearningRecommendation.objects.create(
                student=student,
                course=related_course,
                title=f'Practice {topic_name} with AI Tutor',
                weak_topic=topic_name,
                reason=f'Quiz accuracy on "{topic_name}" is {avg_score}%. Use step-by-step AI explanations to close this gap.',
                recommendation_type=LearningRecommendation.RecommendationType.PRACTICE,
                priority_score=92,
            ))

    # 2. Recommend incomplete enrolled lessons to maintain momentum
    for enr in enrollments:
        if not enr.is_completed and float(enr.progress_percent) < 100:
            next_lesson = enr.course.lessons.exclude(
                id__in=enr.completed_lessons.values_list('id', flat=True)
            ).first()
            if next_lesson:
                created.append(LearningRecommendation.objects.create(
                    student=student,
                    course=enr.course,
                    lesson=next_lesson,
                    title=f'Continue: {next_lesson.title}',
                    weak_topic=next_lesson.topic_tag or enr.course.title,
                    reason=f'You are {enr.progress_percent}% through {enr.course.title}. Complete this next lesson to keep momentum.',
                    recommendation_type=LearningRecommendation.RecommendationType.LESSON,
                    priority_score=85,
                ))
                if len(created) >= 5:
                    break

    # 3. Recommend new courses matching student interests or categories of enrolled courses
    profile = getattr(student, 'student_profile', None)
    interest_terms = [t.strip() for t in (profile.interests if profile else '').split(',') if t.strip()]
    candidate_courses = Course.objects.filter(is_published=True).exclude(id__in=enrolled_course_ids)
    if interest_terms:
        q_filter = Q()
        for term in interest_terms:
            q_filter |= Q(title__icontains=term) | Q(topics_tags__icontains=term) | Q(description__icontains=term)
        preferred = list(candidate_courses.filter(q_filter)[:2])
    else:
        preferred = []

    if len(preferred) < 2:
        fallback_courses = list(candidate_courses.exclude(id__in=[c.id for c in preferred])[: 2 - len(preferred)])
        preferred.extend(fallback_courses)

    for course in preferred:
        created.append(LearningRecommendation.objects.create(
            student=student,
            course=course,
            title=f'Explore Course: {course.title}',
            weak_topic=course.category.name if course.category else 'Skill Growth',
            reason=f'Recommended based on your learning profile and {course.get_level_display()} track.',
            recommendation_type=LearningRecommendation.RecommendationType.COURSE,
            priority_score=75,
        ))

    return LearningRecommendation.objects.filter(student=student, is_dismissed=False)


def get_student_weekly_activity(student, days=7):
    """Return real daily learning activity counts over the past N days from DB records."""
    today = timezone.localdate()
    labels = []
    counts = []
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        log_count = ActivityLog.objects.filter(actor=student, created_at__date=d).count()
        quiz_count = QuizAttempt.objects.filter(student=student, completed_at__date=d).count()
        exam_count = ExamAttempt.objects.filter(student=student, submitted_at__date=d).count()
        sub_count = AssignmentSubmission.objects.filter(student=student, updated_at__date=d).count()
        labels.append(d.strftime('%a %d'))
        counts.append(log_count + quiz_count + exam_count + sub_count)
    return {'labels': labels, 'counts': counts, 'total': sum(counts)}


def get_student_metrics(student):
    enrollments = Enrollment.objects.filter(student=student).select_related('course', 'course__category', 'last_lesson')
    total_enrolled = enrollments.count()
    completed_courses = enrollments.filter(is_completed=True).count()
    enrolled_course_ids = list(enrollments.values_list('course_id', flat=True))

    submitted_assignment_ids = AssignmentSubmission.objects.filter(student=student).values_list('assignment_id', flat=True)
    pending_assignments_qs = Assignment.objects.filter(
        course_id__in=enrolled_course_ids,
        is_published=True,
    ).filter(Q(assigned_students__isnull=True) | Q(assigned_students=student)).exclude(
        id__in=submitted_assignment_ids
    ).distinct().select_related('course').order_by('due_date')

    attempts = QuizAttempt.objects.filter(student=student).select_related('quiz', 'quiz__course')
    avg_quiz_score = attempts.aggregate(avg=Avg('percentage'))['avg']
    avg_quiz_score = round(float(avg_quiz_score), 1) if avg_quiz_score is not None else 0.0

    exam_attempts = ExamAttempt.objects.filter(student=student).exclude(
        status=ExamAttempt.Status.IN_PROGRESS
    ).select_related('exam', 'exam__course')
    avg_exam_score = exam_attempts.aggregate(avg=Avg('percentage'))['avg']
    avg_exam_score = round(float(avg_exam_score), 1) if avg_exam_score is not None else 0.0

    graded_submissions = AssignmentSubmission.objects.filter(
        student=student,
        marks_obtained__isnull=False,
    ).select_related('assignment', 'assignment__course')
    assignment_pcts = [
        round((float(s.marks_obtained) / float(s.assignment.max_marks)) * 100, 1)
        for s in graded_submissions
        if s.assignment.max_marks > 0
    ]
    avg_assignment_score = round(sum(assignment_pcts) / len(assignment_pcts), 1) if assignment_pcts else 0.0

    attendance_summary = get_student_attendance_summary(student)
    topic_analysis = analyze_student_topics(student)
    weekly_activity = get_student_weekly_activity(student)

    return {
        'enrollments': enrollments,
        'total_enrolled': total_enrolled,
        'completed_courses': completed_courses,
        'pending_assignments': pending_assignments_qs,
        'pending_assignments_count': pending_assignments_qs.count(),
        'avg_quiz_score': avg_quiz_score,
        'avg_exam_score': avg_exam_score,
        'avg_assignment_score': avg_assignment_score,
        'attendance_percentage': attendance_summary['percentage'],
        'attendance_summary': attendance_summary,
        'recent_attempts': attempts[:6],
        'recent_exam_attempts': exam_attempts[:6],
        'topic_analysis': topic_analysis,
        'weekly_activity': weekly_activity,
    }


def get_teacher_metrics(teacher):
    courses = Course.objects.filter(teacher=teacher).select_related('category').annotate(
        student_count=Count('enrollments', distinct=True),
        lesson_count=Count('lessons', distinct=True),
    )
    course_ids = list(courses.values_list('id', flat=True))
    total_students = Enrollment.objects.filter(course_id__in=course_ids).values('student_id').distinct().count()

    pending_submissions = AssignmentSubmission.objects.filter(
        assignment__course_id__in=course_ids,
        status=AssignmentSubmission.Status.SUBMITTED,
    ).select_related('assignment', 'assignment__course', 'student')

    recent_submissions = AssignmentSubmission.objects.filter(
        assignment__course_id__in=course_ids,
    ).select_related('assignment', 'assignment__course', 'student')[:8]

    quiz_attempts = QuizAttempt.objects.filter(quiz__course_id__in=course_ids)
    avg_class_perf = quiz_attempts.aggregate(avg=Avg('percentage'))['avg']
    avg_class_perf = round(float(avg_class_perf), 1) if avg_class_perf is not None else 0.0

    course_chart_labels = []
    course_chart_scores = []
    course_chart_completion = []
    for c in courses:
        course_chart_labels.append(c.title[:22])
        c_avg = QuizAttempt.objects.filter(quiz__course=c).aggregate(avg=Avg('percentage'))['avg']
        c_comp = Enrollment.objects.filter(course=c).aggregate(avg=Avg('progress_percent'))['avg']
        course_chart_scores.append(round(float(c_avg), 1) if c_avg is not None else 0)
        course_chart_completion.append(round(float(c_comp), 1) if c_comp is not None else 0)

    return {
        'courses': courses,
        'total_courses': courses.count(),
        'total_students': total_students,
        'pending_evaluations_count': pending_submissions.count(),
        'pending_submissions': pending_submissions[:6],
        'recent_submissions': recent_submissions,
        'avg_class_performance': avg_class_perf,
        'course_chart_labels': course_chart_labels,
        'course_chart_scores': course_chart_scores,
        'course_chart_completion': course_chart_completion,
    }


def get_admin_metrics():
    total_students = CustomUser.objects.filter(role=CustomUser.Role.STUDENT).count()
    total_teachers = CustomUser.objects.filter(role=CustomUser.Role.TEACHER).count()
    pending_teachers = CustomUser.objects.filter(
        role=CustomUser.Role.TEACHER,
        teacher_profile__approval_status=TeacherProfile.ApprovalStatus.PENDING,
    ).select_related('teacher_profile')
    total_courses = Course.objects.count()
    total_enrollments = Enrollment.objects.count()
    active_users = CustomUser.objects.filter(is_active=True).count()
    total_quizzes = QuizAttempt.objects.count()
    avg_platform_score = QuizAttempt.objects.aggregate(avg=Avg('percentage'))['avg']
    avg_platform_score = round(float(avg_platform_score), 1) if avg_platform_score is not None else 0.0

    return {
        'total_students': total_students,
        'total_teachers': total_teachers,
        'pending_teachers': pending_teachers,
        'pending_teachers_count': pending_teachers.count(),
        'total_courses': total_courses,
        'total_enrollments': total_enrollments,
        'active_users': active_users,
        'total_quiz_attempts': total_quizzes,
        'avg_platform_score': avg_platform_score,
    }
