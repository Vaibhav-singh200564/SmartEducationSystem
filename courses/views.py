"""Course catalog, learning workspace, enrollment, and teacher/admin course CRUD views."""

import os
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import CustomUser
from accounts.permissions import admin_required, teacher_required
from analytics.services import refresh_student_recommendations
from assessments.models import Assignment, Quiz
from core.models import log_activity
from courses.forms import CategoryForm, CourseForm, CourseModuleForm, LessonForm, StudyMaterialForm
from courses.models import Category, Course, CourseBookmark, CourseModule, Enrollment, Lesson, StudyMaterial
from notifications.models import ContentReport, Notification


def _can_access_course_content(user, course):
    if not user.is_authenticated:
        return False
    if user.is_admin_role or course.teacher_id == user.id:
        return True
    if user.is_student:
        return Enrollment.objects.filter(student=user, course=course).exists()
    return False


def course_list_view(request):
    category_slug = request.GET.get('category', '').strip()
    level = request.GET.get('level', '').strip()
    query = request.GET.get('q', '').strip()
    bookmarked_only = request.GET.get('bookmarked', '').strip() == '1'

    courses_qs = Course.objects.filter(is_published=True).select_related('category', 'teacher').annotate(
        lesson_count=Count('lessons', distinct=True),
        student_count=Count('enrollments', distinct=True),
    )

    if category_slug:
        courses_qs = courses_qs.filter(category__slug=category_slug)
    if level in (Course.Level.BEGINNER, Course.Level.INTERMEDIATE, Course.Level.ADVANCED):
        courses_qs = courses_qs.filter(level=level)
    if query:
        courses_qs = courses_qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(topics_tags__icontains=query)
            | Q(code__icontains=query)
        )

    enrolled_ids = set()
    bookmarked_ids = set()
    if request.user.is_authenticated and request.user.is_student:
        enrolled_ids = set(
            Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        )
        bookmarked_ids = set(
            CourseBookmark.objects.filter(student=request.user).values_list('course_id', flat=True)
        )
        if bookmarked_only:
            courses_qs = courses_qs.filter(id__in=bookmarked_ids)

    categories = Category.objects.annotate(course_count=Count('courses', filter=Q(courses__is_published=True)))

    return render(
        request,
        'courses/course_list.html',
        {
            'courses': courses_qs,
            'categories': categories,
            'enrolled_ids': enrolled_ids,
            'bookmarked_ids': bookmarked_ids,
            'selected_category': category_slug,
            'selected_level': level,
            'search_query': query,
            'bookmarked_only': bookmarked_only,
        },
    )


def course_detail_view(request, slug):
    course = get_object_or_404(
        Course.objects.select_related('category', 'teacher', 'teacher__teacher_profile'),
        slug=slug,
    )
    if not course.is_published and (
        not request.user.is_authenticated
        or (request.user != course.teacher and not request.user.is_admin_role)
    ):
        raise PermissionDenied('This course is currently unpublished.')

    lessons = course.lessons.select_related('module').all()
    modules = course.modules.prefetch_related('lessons').all()
    materials = course.materials.select_related('lesson')
    quizzes = course.quizzes.filter(is_published=True) if not (
        request.user.is_authenticated and (request.user == course.teacher or request.user.is_admin_role)
    ) else course.quizzes.all()
    assignments = course.assignments.filter(is_published=True)

    enrollment = None
    is_bookmarked = False
    if request.user.is_authenticated and request.user.is_student:
        enrollment = Enrollment.objects.filter(student=request.user, course=course).first()
        is_bookmarked = CourseBookmark.objects.filter(student=request.user, course=course).exists()

    has_access = _can_access_course_content(request.user, course)

    return render(
        request,
        'courses/course_detail.html',
        {
            'course': course,
            'modules': modules,
            'lessons': lessons,
            'materials': materials if has_access else materials[:2],
            'materials_total': materials.count(),
            'quizzes': quizzes,
            'assignments': assignments,
            'enrollment': enrollment,
            'is_bookmarked': is_bookmarked,
            'has_access': has_access,
        },
    )


@login_required
@require_POST
def enroll_course_view(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    if not request.user.is_student:
        messages.error(request, 'Only student accounts can enroll in courses.')
        return redirect('courses:detail', slug=course.slug)

    enrollment, created = Enrollment.objects.get_or_create(student=request.user, course=course)
    if created:
        Notification.objects.create(
            recipient=request.user,
            title=f'Enrolled in {course.title}',
            message=f'You now have full access to lessons, materials, and assessments in {course.title}.',
            notification_type=Notification.NotificationType.SYSTEM,
            link=f'/courses/{course.slug}/learn/',
        )
        log_activity(request.user, 'Enrolled in course', category='course', target=course.title)
        refresh_student_recommendations(request.user)
        messages.success(request, f'Successfully enrolled in {course.title}!')
    else:
        messages.info(request, f'You are already enrolled in {course.title}.')
    return redirect('courses:learn', slug=course.slug)


@login_required
@require_POST
def toggle_bookmark_view(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    if not request.user.is_student:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'error': 'Only students can bookmark courses.'}, status=403)
        messages.error(request, 'Only student accounts can bookmark courses.')
        return redirect('courses:detail', slug=course.slug)

    bookmark = CourseBookmark.objects.filter(student=request.user, course=course).first()
    if bookmark:
        bookmark.delete()
        bookmarked = False
    else:
        CourseBookmark.objects.create(student=request.user, course=course)
        bookmarked = True

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'bookmarked': bookmarked, 'course_id': course.id})
    messages.success(
        request,
        f'{"Saved" if bookmarked else "Removed"} "{course.title}" {"to" if bookmarked else "from"} your bookmarks.',
    )
    return redirect(request.POST.get('next') or 'courses:detail', slug=course.slug)


@login_required
def download_material_view(request, slug, material_id):
    course = get_object_or_404(Course, slug=slug)
    if not _can_access_course_content(request.user, course):
        raise PermissionDenied('You do not have permission to download materials from this course.')
    material = get_object_or_404(StudyMaterial, pk=material_id, course=course)
    if not material.file:
        raise Http404('No downloadable file attached.')
    try:
        file_handle = material.file.open('rb')
    except FileNotFoundError:
        raise Http404('Material file could not be located.')
    filename = os.path.basename(material.file.name)
    return FileResponse(file_handle, as_attachment=True, filename=filename)


@login_required
def course_learn_view(request, slug, lesson_id=None):
    course = get_object_or_404(Course.objects.select_related('category', 'teacher'), slug=slug)
    if not _can_access_course_content(request.user, course):
        messages.warning(request, 'Please enroll in this course to access lessons and study materials.')
        return redirect('courses:detail', slug=course.slug)

    lessons = list(course.lessons.select_related('module').all())
    enrollment = None
    completed_ids = set()
    if request.user.is_student:
        enrollment = Enrollment.objects.filter(student=request.user, course=course).select_related('last_lesson').first()
        if enrollment:
            completed_ids = set(enrollment.completed_lessons.values_list('id', flat=True))

    current_lesson = None
    if lesson_id and lessons:
        current_lesson = next((l for l in lessons if l.id == lesson_id), None)
    if current_lesson is None and enrollment and enrollment.last_lesson_id:
        current_lesson = next((l for l in lessons if l.id == enrollment.last_lesson_id), None)
    if current_lesson is None and lessons:
        current_lesson = next((l for l in lessons if l.id not in completed_ids), lessons[0])

    if enrollment and current_lesson and enrollment.last_lesson_id != current_lesson.id:
        enrollment.last_lesson = current_lesson
        enrollment.save(update_fields=['last_lesson', 'last_accessed_at'])

    lesson_materials = (
        course.materials.filter(Q(lesson=current_lesson) | Q(lesson__isnull=True))
        if current_lesson
        else course.materials.all()
    )
    quizzes = course.quizzes.filter(is_published=True)
    assignments = course.assignments.filter(is_published=True)
    announcements = course.announcements.filter(is_active=True)[:3]

    prev_lesson = None
    next_lesson = None
    if current_lesson and lessons:
        idx = lessons.index(current_lesson)
        if idx > 0:
            prev_lesson = lessons[idx - 1]
        if idx + 1 < len(lessons):
            next_lesson = lessons[idx + 1]

    return render(
        request,
        'courses/course_learn.html',
        {
            'course': course,
            'lessons': lessons,
            'current_lesson': current_lesson,
            'prev_lesson': prev_lesson,
            'next_lesson': next_lesson,
            'lesson_materials': lesson_materials,
            'enrollment': enrollment,
            'completed_ids': completed_ids,
            'quizzes': quizzes,
            'assignments': assignments,
            'announcements': announcements,
        },
    )


@login_required
@require_POST
def toggle_lesson_complete_view(request, slug, lesson_id):
    course = get_object_or_404(Course, slug=slug)
    lesson = get_object_or_404(Lesson, pk=lesson_id, course=course)
    if not request.user.is_student:
        return JsonResponse({'error': 'Only students track lesson completion.'}, status=403)

    enrollment = get_object_or_404(Enrollment, student=request.user, course=course)
    if enrollment.completed_lessons.filter(pk=lesson.pk).exists():
        enrollment.completed_lessons.remove(lesson)
        completed = False
    else:
        enrollment.completed_lessons.add(lesson)
        completed = True

    progress = float(enrollment.recalculate_progress())
    refresh_student_recommendations(request.user)
    log_activity(
        request.user,
        'Completed lesson' if completed else 'Unmarked lesson',
        category='learning',
        target=f'{course.title}: {lesson.title}',
    )

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'completed': completed,
            'progress_percent': progress,
            'is_completed': enrollment.is_completed,
        })

    messages.success(
        request,
        f'Lesson "{lesson.title}" marked as {"completed" if completed else "incomplete"}.',
    )
    return redirect('courses:learn_lesson', slug=course.slug, lesson_id=lesson.id)


@login_required
@require_POST
def report_course_view(request, slug):
    course = get_object_or_404(Course, slug=slug)
    subject = request.POST.get('subject', '').strip() or f'Issue in {course.title}'
    reason = request.POST.get('reason', '').strip()
    if not reason:
        messages.error(request, 'Please describe the issue before submitting a report.')
        return redirect('courses:detail', slug=course.slug)

    ContentReport.objects.create(
        reporter=request.user,
        course=course,
        subject=subject[:200],
        reason=reason,
    )
    log_activity(request.user, 'Reported course content', category='moderation', target=course.title)
    messages.success(request, 'Your report has been submitted to the platform administrators.')
    return redirect('courses:detail', slug=course.slug)


# ---------------- Teacher Course Management ----------------

@teacher_required
def teacher_course_list_view(request):
    courses = Course.objects.filter(teacher=request.user).select_related('category').annotate(
        student_count=Count('enrollments', distinct=True),
        lesson_count=Count('lessons', distinct=True),
    )
    return render(request, 'courses/teacher_courses.html', {'courses': courses})


@teacher_required
def course_create_view(request):
    form = CourseForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        course = form.save(commit=False)
        course.teacher = request.user
        course.save()
        log_activity(request.user, 'Created course', category='course', target=course.title)
        messages.success(request, f'Course "{course.title}" created! Now add lessons and study materials.')
        return redirect('courses:manage_content', slug=course.slug)
    return render(request, 'courses/course_form.html', {'form': form, 'is_edit': False})


@teacher_required
def course_edit_view(request, slug):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    form = CourseForm(request.POST or None, request.FILES or None, instance=course)
    if request.method == 'POST' and form.is_valid():
        form.save()
        log_activity(request.user, 'Updated course', category='course', target=course.title)
        messages.success(request, f'Course "{course.title}" updated successfully.')
        return redirect('courses:manage_content', slug=course.slug)
    return render(request, 'courses/course_form.html', {'form': form, 'course': course, 'is_edit': True})


@teacher_required
@require_POST
def course_delete_view(request, slug):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    title = course.title
    course.delete()
    log_activity(request.user, 'Deleted course', category='course', target=title)
    messages.info(request, f'Course "{title}" was deleted.')
    return redirect('courses:teacher_courses')


@teacher_required
def course_manage_content_view(request, slug):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    module_form = CourseModuleForm(initial={'order': course.modules.count() + 1})
    lesson_form = LessonForm(course=course, initial={'order': course.lessons.count() + 1})
    material_form = StudyMaterialForm(course=course)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_module':
            module_form = CourseModuleForm(request.POST)
            if module_form.is_valid():
                mod = module_form.save(commit=False)
                mod.course = course
                mod.save()
                log_activity(request.user, 'Added module', category='course', target=f'{course.title}: {mod.title}')
                messages.success(request, f'Module "{mod.title}" added.')
                return redirect('courses:manage_content', slug=course.slug)
        elif action == 'add_lesson':
            lesson_form = LessonForm(request.POST, course=course)
            if lesson_form.is_valid():
                lesson = lesson_form.save(commit=False)
                lesson.course = course
                lesson.save()
                log_activity(request.user, 'Added lesson', category='course', target=f'{course.title}: {lesson.title}')
                messages.success(request, f'Lesson "{lesson.title}" added.')
                return redirect('courses:manage_content', slug=course.slug)
        elif action == 'add_material':
            material_form = StudyMaterialForm(request.POST, request.FILES, course=course)
            if material_form.is_valid():
                material = material_form.save(commit=False)
                material.course = course
                material.uploaded_by = request.user
                material.save()
                log_activity(request.user, 'Uploaded study material', category='course', target=material.title)
                messages.success(request, f'Material "{material.title}" uploaded securely.')
                return redirect('courses:manage_content', slug=course.slug)

    modules = course.modules.prefetch_related('lessons').all()
    lessons = course.lessons.select_related('module').all()
    materials = course.materials.select_related('lesson')
    enrollments = course.enrollments.select_related('student', 'student__student_profile')
    quizzes = Quiz.objects.filter(course=course)
    assignments = Assignment.objects.filter(course=course)

    return render(
        request,
        'courses/course_manage_content.html',
        {
            'course': course,
            'module_form': module_form,
            'lesson_form': lesson_form,
            'material_form': material_form,
            'modules': modules,
            'lessons': lessons,
            'materials': materials,
            'enrollments': enrollments,
            'quizzes': quizzes,
            'assignments': assignments,
        },
    )


@teacher_required
@require_POST
def toggle_course_publish_view(request, slug):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    course.is_published = not course.is_published
    course.save(update_fields=['is_published'])
    log_activity(
        request.user,
        'Published course' if course.is_published else 'Unpublished course',
        category='course',
        target=course.title,
    )
    messages.success(request, f'"{course.title}" is now {"published" if course.is_published else "unpublished"}.')
    return redirect('courses:manage_content', slug=course.slug)


@teacher_required
@require_POST
def delete_module_view(request, slug, module_id):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    mod = get_object_or_404(CourseModule, pk=module_id, course=course)
    mod.delete()
    messages.info(request, 'Module removed.')
    return redirect('courses:manage_content', slug=course.slug)


@teacher_required
@require_POST
def remove_enrolled_student_view(request, slug, student_id):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    enrollment = get_object_or_404(Enrollment, course=course, student_id=student_id)
    name = enrollment.student.display_name
    enrollment.delete()
    log_activity(request.user, 'Removed student from course', category='course', target=f'{name} ({course.title})')
    messages.info(request, f'Removed {name} from {course.title}.')
    return redirect('courses:manage_content', slug=course.slug)


@teacher_required
@require_POST
def delete_lesson_view(request, slug, lesson_id):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    lesson = get_object_or_404(Lesson, pk=lesson_id, course=course)
    lesson.delete()
    messages.info(request, 'Lesson removed.')
    return redirect('courses:manage_content', slug=course.slug)


@teacher_required
@require_POST
def delete_material_view(request, slug, material_id):
    course = get_object_or_404(Course, slug=slug, teacher=request.user)
    material = get_object_or_404(StudyMaterial, pk=material_id, course=course)
    material.delete()
    messages.info(request, 'Study material removed.')
    return redirect('courses:manage_content', slug=course.slug)


# ---------------- Admin Catalog Management ----------------

@admin_required
def admin_catalog_view(request):
    category_form = CategoryForm(request.POST or None)
    if request.method == 'POST' and request.POST.get('action') == 'create_category':
        if category_form.is_valid():
            cat = category_form.save()
            log_activity(request.user, 'Created category', category='admin', target=cat.name)
            messages.success(request, f'Category "{cat.name}" created.')
            return redirect('courses:admin_catalog')

    categories = Category.objects.annotate(course_count=Count('courses'))
    courses = Course.objects.select_related('category', 'teacher').annotate(
        student_count=Count('enrollments', distinct=True)
    )
    return render(
        request,
        'courses/admin_catalog.html',
        {
            'category_form': category_form,
            'categories': categories,
            'courses': courses,
        },
    )


@admin_required
@require_POST
def admin_course_action_view(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    action = request.POST.get('action')
    if action == 'toggle_publish':
        course.is_published = not course.is_published
        course.save(update_fields=['is_published'])
        messages.success(request, f'"{course.title}" is now {"published" if course.is_published else "unpublished"}.')
    elif action == 'toggle_feature':
        course.is_featured = not course.is_featured
        course.save(update_fields=['is_featured'])
        messages.success(request, f'Updated featured flag for "{course.title}".')
    elif action == 'delete':
        title = course.title
        course.delete()
        log_activity(request.user, 'Deleted course (Admin)', category='admin', target=title)
        messages.warning(request, f'Course "{title}" deleted.')
    return redirect('courses:admin_catalog')


@admin_required
@require_POST
def admin_delete_category_view(request, category_id):
    cat = get_object_or_404(Category, pk=category_id)
    cat.delete()
    messages.info(request, 'Category deleted.')
    return redirect('courses:admin_catalog')
