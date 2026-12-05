from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import CustomUser, StudentProfile, TeacherProfile


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'is_active', 'date_joined')
    list_filter = ('role', 'is_active', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (
        ('Role & Profile', {'fields': ('role', 'avatar', 'bio', 'phone')}),
    )


admin.site.register(StudentProfile)
admin.site.register(TeacherProfile)
