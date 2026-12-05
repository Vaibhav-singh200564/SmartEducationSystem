from django.contrib import admin
from examinations.models import CameraMonitoringEvent, Exam, ExamAttempt, ExamQuestion

admin.site.register(Exam)
admin.site.register(ExamQuestion)
admin.site.register(ExamAttempt)
admin.site.register(CameraMonitoringEvent)
