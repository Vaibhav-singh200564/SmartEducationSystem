from django.contrib import admin
from attendance.models import Attendance, AttendanceSession

admin.site.register(AttendanceSession)
admin.site.register(Attendance)
