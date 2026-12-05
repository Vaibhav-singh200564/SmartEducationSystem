"""Smart Attendance Management views with sessions, calendar, low-attendance alerts, and CSV export."""

import calendar
import csv
from datetime import date as dt_date
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.permissions import teacher_required
from analytics.services import get_student_attendance_summary
from attendance.models import Attendance, AttendanceSession
from core.models import log_activity
from courses.models import Course, Enrollment
from notifications.models import Notification


def _build_student_calendar(student, year, month):
    cal = calendar.Calendar(firstweekday=0)
    month_recs = Attendance.objects.filter(
        student=student,
        date__year=year,
        date__month=month,
    ).select_related('course')

    by_day = {}
    for rec in month_recs:
        by_day.setdefault(rec.date.day, []).append(rec)

    weeks = []
    for week in cal.monthdayscalendar(year, month):
        row = []
        for day in week:
            if day == 0:
                row.append({'day': 0, 'records': []})
            else:
                row.append({'day': day, 'records': by_day.get(day, [])})
        weeks.append(row)
    return weeks


@login_required
def attendance_home_view(request):
    if request.user.is_student:
        summary = get_student_attendance_summary(request.user)
        records = Attendance.objects.filter(student=request.user).select_related('course', 'marked_by', 'session')[:60]

        today = timezone.localdate()
        month_param = request.GET.get('month', f'{today.year}-{today.month:02d}')
        try:
            yr, mo = [int(p) for p in month_param.split('-')]
            cal_date = dt_date(yr, mo, 1)
        except Exception:
            cal_date = dt_date(today.year, today.month, 1)

        prev_month = (
            f'{cal_date.year - 1}-12' if cal_date.month == 1 else f'{cal_date.year}-{cal_date.month - 1:02d}'
        )
        next_month = (
            f'{cal_date.year + 1}-01' if cal_date.month == 12 else f'{cal_date.year}-{cal_date.month + 1:02d}'
        )
        calendar_weeks = _build_student_calendar(request.user, cal_date.year, cal_date.month)
        low_attendance_courses = [c for c in summary['per_course'] if c['total'] > 0 and c['percentage'] < 75]

        return render(
            request,
            'attendance/student_attendance.html',
            {
                'summary': summary,
                'records': records,
                'calendar_weeks': calendar_weeks,
                'month_label': cal_date.strftime('%B %Y'),
                'prev_month': prev_month,
                'next_month': next_month,
                'low_attendance_courses': low_attendance_courses,
            },
        )

    # Teacher or Admin attendance management & reporting
    if request.user.is_teacher:
        if not request.user.is_approved_teacher:
            return redirect('accounts:teacher_pending')
        courses = Course.objects.filter(teacher=request.user)
    else:
        courses = Course.objects.all()

    selected_course = None
    course_id = request.GET.get('course') or request.POST.get('course_id')
    if course_id:
        selected_course = get_object_or_404(courses, pk=course_id)
    elif courses.exists():
        selected_course = courses.first()

    selected_date_str = request.GET.get('date') or request.POST.get('date') or timezone.localdate().isoformat()
    try:
        selected_date = dt_date.fromisoformat(selected_date_str)
    except ValueError:
        selected_date = timezone.localdate()

    session_obj = None
    if selected_course:
        session_obj = AttendanceSession.objects.filter(course=selected_course, date=selected_date).first()

    if request.method == 'POST' and selected_course and (request.user.is_approved_teacher or request.user.is_admin_role):
        session_topic = request.POST.get('session_topic', '').strip()[:200]
        session_obj, _ = AttendanceSession.objects.update_or_create(
            course=selected_course,
            date=selected_date,
            defaults={'topic': session_topic, 'created_by': request.user},
        )

        enrollments = Enrollment.objects.filter(course=selected_course).select_related('student')
        marked_count = 0
        for enr in enrollments:
            status_val = request.POST.get(f'status_{enr.student_id}', Attendance.Status.PRESENT)
            if status_val not in dict(Attendance.Status.choices):
                status_val = Attendance.Status.PRESENT
            remarks_val = request.POST.get(f'remarks_{enr.student_id}', '').strip()[:255]
            Attendance.objects.update_or_create(
                course=selected_course,
                student=enr.student,
                date=selected_date,
                defaults={
                    'session': session_obj,
                    'status': status_val,
                    'remarks': remarks_val,
                    'marked_by': request.user,
                },
            )
            marked_count += 1
            if status_val == Attendance.Status.ABSENT:
                Notification.objects.create(
                    recipient=enr.student,
                    title=f'Attendance Alert: {selected_course.title}',
                    message=f'You were marked Absent on {selected_date.strftime("%b %d, %Y")}.',
                    notification_type=Notification.NotificationType.ATTENDANCE,
                    link='/attendance/',
                )

            # Check for <75% attendance warning
            s_recs = Attendance.objects.filter(course=selected_course, student=enr.student)
            s_total = s_recs.count()
            if s_total >= 2:
                s_pres = s_recs.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE]).count()
                s_pct = round((s_pres / s_total) * 100, 1)
                if s_pct < 75:
                    Notification.objects.create(
                        recipient=enr.student,
                        title=f'Low Attendance Warning: {selected_course.title}',
                        message=f'Your attendance in {selected_course.title} is currently {s_pct}% (below 75%).',
                        notification_type=Notification.NotificationType.ATTENDANCE,
                        link='/attendance/',
                    )

        log_activity(
            request.user,
            'Marked class attendance',
            category='attendance',
            target=f'{selected_course.title} ({selected_date})',
        )
        messages.success(request, f'Saved attendance for {marked_count} student(s) on {selected_date}.')
        return redirect(f'/attendance/?course={selected_course.id}&date={selected_date.isoformat()}')

    roster = []
    report_rows = []
    recent_sessions = []
    if selected_course:
        recent_sessions = AttendanceSession.objects.filter(course=selected_course)[:8]
        enrollments = Enrollment.objects.filter(course=selected_course).select_related(
            'student', 'student__student_profile'
        )
        existing_day = {
            a.student_id: a
            for a in Attendance.objects.filter(course=selected_course, date=selected_date)
        }
        all_course_records = Attendance.objects.filter(course=selected_course)

        for enr in enrollments:
            rec = existing_day.get(enr.student_id)
            roster.append({
                'student': enr.student,
                'status': rec.status if rec else Attendance.Status.PRESENT,
                'remarks': rec.remarks if rec else '',
                'saved': rec is not None,
            })

            s_recs = all_course_records.filter(student=enr.student)
            total = s_recs.count()
            present = s_recs.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE]).count()
            absent = s_recs.filter(status=Attendance.Status.ABSENT).count()
            pct = round((present / total) * 100, 1) if total > 0 else 0.0
            report_rows.append({
                'student': enr.student,
                'total': total,
                'present': present,
                'absent': absent,
                'percentage': pct,
            })

    return render(
        request,
        'attendance/manage_attendance.html',
        {
            'courses': courses,
            'selected_course': selected_course,
            'selected_date': selected_date,
            'session_obj': session_obj,
            'recent_sessions': recent_sessions,
            'roster': roster,
            'report_rows': report_rows,
            'status_choices': Attendance.Status.choices,
        },
    )


@teacher_required
def export_attendance_csv_view(request, course_id):
    course = get_object_or_404(Course, pk=course_id, teacher=request.user)
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="attendance_{course.slug}.csv"'

    writer = csv.writer(response)
    writer.writerow(['Course', 'Date', 'Session Topic', 'Student Name', 'Student Email', 'Status', 'Remarks'])
    records = Attendance.objects.filter(course=course).select_related('student', 'session').order_by('-date', 'student__first_name')
    for rec in records:
        writer.writerow([
            course.title,
            rec.date.isoformat(),
            rec.session.topic if rec.session else '',
            rec.student.display_name,
            rec.student.email,
            rec.get_status_display(),
            rec.remarks,
        ])
    return response
