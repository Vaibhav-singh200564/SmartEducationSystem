"""Authentication, registration, profile settings, and admin user management views."""

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.forms import (
    CustomLoginForm,
    RegistrationForm,
    StudentProfileForm,
    TeacherProfileForm,
    UserProfileForm,
)
from accounts.models import CustomUser, StudentProfile, TeacherProfile
from accounts.permissions import admin_required
from core.models import log_activity
from notifications.models import Notification


def login_view(request):
    if request.user.is_authenticated:
        return redirect('core:dashboard')

    form = CustomLoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        log_activity(user, 'Signed in', category='auth', target=user.role)
        messages.success(request, f'Welcome back, {user.display_name}!')
        next_url = request.GET.get('next')
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
        return redirect('core:dashboard')

    return render(request, 'accounts/login.html', {'form': form})


def register_view(request):
    if request.user.is_authenticated:
        return redirect('core:dashboard')

    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='accounts.backends.UsernameOrEmailBackend')
        log_activity(user, 'Registered account', category='auth', target=user.role)
        if user.role == CustomUser.Role.TEACHER:
            messages.info(
                request,
                'Your teacher account has been created and is awaiting administrator approval.',
            )
            return redirect('accounts:teacher_pending')
        messages.success(request, f'Welcome to EduPulse AI, {user.display_name}!')
        return redirect('core:dashboard')

    return render(request, 'accounts/register.html', {'form': form})


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        log_activity(request.user, 'Signed out', category='auth')
    logout(request)
    messages.info(request, 'You have been logged out securely.')
    return redirect('core:landing')


@login_required
def teacher_pending_view(request):
    if not request.user.is_teacher:
        return redirect('core:dashboard')
    if request.user.is_approved_teacher:
        return redirect('core:teacher_dashboard')
    profile = getattr(request.user, 'teacher_profile', None)
    return render(request, 'accounts/teacher_pending.html', {'teacher_profile': profile})


@login_required
def profile_settings_view(request):
    user = request.user
    role_form = None
    user_form = UserProfileForm(instance=user)
    password_form = PasswordChangeForm(user)
    for field in password_form.fields.values():
        field.widget.attrs.setdefault('class', 'form-control smart-input')

    if user.is_student:
        profile, _ = StudentProfile.objects.get_or_create(user=user)
        role_form = StudentProfileForm(instance=profile)
    elif user.is_teacher:
        profile, _ = TeacherProfile.objects.get_or_create(user=user)
        role_form = TeacherProfileForm(instance=profile)

    if request.method == 'POST':
        action = request.POST.get('action', 'profile')
        if action == 'password':
            password_form = PasswordChangeForm(user, request.POST)
            for field in password_form.fields.values():
                field.widget.attrs.setdefault('class', 'form-control smart-input')
            if password_form.is_valid():
                updated_user = password_form.save()
                update_session_auth_hash(request, updated_user)
                log_activity(user, 'Updated password', category='auth')
                messages.success(request, 'Your password has been updated.')
                return redirect('accounts:profile')
        else:
            user_form = UserProfileForm(request.POST, request.FILES, instance=user)
            role_valid = True
            if user.is_student:
                profile, _ = StudentProfile.objects.get_or_create(user=user)
                role_form = StudentProfileForm(request.POST, instance=profile)
                role_valid = role_form.is_valid()
            elif user.is_teacher:
                profile, _ = TeacherProfile.objects.get_or_create(user=user)
                role_form = TeacherProfileForm(request.POST, instance=profile)
                role_valid = role_form.is_valid()

            if user_form.is_valid() and role_valid:
                user_form.save()
                if role_form is not None:
                    role_form.save()
                log_activity(user, 'Updated profile settings', category='account')
                messages.success(request, 'Profile settings saved successfully.')
                return redirect('accounts:profile')

    return render(
        request,
        'accounts/profile.html',
        {
            'user_form': user_form,
            'role_form': role_form,
            'password_form': password_form,
        },
    )


@admin_required
def admin_user_management_view(request):
    role_filter = request.GET.get('role', 'all')
    status_filter = request.GET.get('status', 'all')
    query = request.GET.get('q', '').strip()

    users_qs = CustomUser.objects.select_related('student_profile', 'teacher_profile').all()
    if role_filter in (CustomUser.Role.STUDENT, CustomUser.Role.TEACHER, CustomUser.Role.ADMIN):
        users_qs = users_qs.filter(role=role_filter)
    if status_filter == 'pending_teachers':
        users_qs = users_qs.filter(
            role=CustomUser.Role.TEACHER,
            teacher_profile__approval_status=TeacherProfile.ApprovalStatus.PENDING,
        )
    elif status_filter == 'inactive':
        users_qs = users_qs.filter(is_active=False)
    elif status_filter == 'active':
        users_qs = users_qs.filter(is_active=True)

    if query:
        users_qs = users_qs.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
        )

    pending_teachers = CustomUser.objects.filter(
        role=CustomUser.Role.TEACHER,
        teacher_profile__approval_status=TeacherProfile.ApprovalStatus.PENDING,
    ).select_related('teacher_profile')

    return render(
        request,
        'accounts/admin_users.html',
        {
            'users_list': users_qs,
            'pending_teachers': pending_teachers,
            'role_filter': role_filter,
            'status_filter': status_filter,
            'search_query': query,
        },
    )


@admin_required
@require_POST
def admin_teacher_action_view(request, user_id):
    teacher_user = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.Role.TEACHER)
    profile, _ = TeacherProfile.objects.get_or_create(user=teacher_user)
    action = request.POST.get('action')

    if action == 'approve':
        profile.approve(request.user)
        Notification.objects.create(
            recipient=teacher_user,
            title='Teacher Account Approved',
            message='Your faculty account has been approved by the administrator. You can now create courses and assessments.',
            notification_type=Notification.NotificationType.SYSTEM,
            link='/dashboard/teacher/',
        )
        log_activity(request.user, 'Approved teacher account', category='admin', target=teacher_user.username)
        messages.success(request, f'Approved teacher account for {teacher_user.display_name}.')
    elif action == 'deactivate':
        profile.deactivate()
        teacher_user.is_active = False
        teacher_user.save(update_fields=['is_active'])
        log_activity(request.user, 'Deactivated teacher account', category='admin', target=teacher_user.username)
        messages.warning(request, f'Deactivated teacher account for {teacher_user.display_name}.')
    elif action == 'reactivate':
        profile.approve(request.user)
        log_activity(request.user, 'Reactivated teacher account', category='admin', target=teacher_user.username)
        messages.success(request, f'Reactivated teacher account for {teacher_user.display_name}.')

    return redirect(request.POST.get('next') or 'accounts:admin_users')


@admin_required
@require_POST
def admin_toggle_user_active_view(request, user_id):
    target_user = get_object_or_404(CustomUser, pk=user_id)
    if target_user == request.user:
        messages.error(request, 'You cannot deactivate your own active administrator account.')
        return redirect('accounts:admin_users')

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=['is_active'])
    state = 'activated' if target_user.is_active else 'deactivated'
    log_activity(request.user, f'{state.title()} user account', category='admin', target=target_user.username)
    messages.info(request, f'User {target_user.display_name} has been {state}.')
    return redirect(request.POST.get('next') or 'accounts:admin_users')
