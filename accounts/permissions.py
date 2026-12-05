"""Role-based access control decorators and DRF permission classes."""

from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from rest_framework.permissions import BasePermission


def role_required(*allowed_roles):
    """Enforce that the logged-in user holds one of the allowed roles."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser and 'admin' in allowed_roles:
                return view_func(request, *args, **kwargs)

            if user.role not in allowed_roles:
                messages.error(request, 'You do not have permission to access that section.')
                raise PermissionDenied('Insufficient role permissions.')

            if user.role == 'teacher' and not user.is_approved_teacher:
                return redirect('accounts:teacher_pending')

            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


student_required = role_required('student')
teacher_required = role_required('teacher')
admin_required = role_required('admin')


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_student)


class IsApprovedTeacher(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_approved_teacher
        )


class IsPlatformAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_admin_role)
