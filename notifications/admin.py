from django.contrib import admin
from notifications.models import Announcement, ContentReport, Notification

admin.site.register(Announcement)
admin.site.register(Notification)
admin.site.register(ContentReport)
