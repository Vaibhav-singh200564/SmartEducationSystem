"""URL configuration for smart_edu project."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('', include('core.urls')),
    path('accounts/', include('accounts.urls')),
    path('courses/', include('courses.urls')),
    path('assessments/', include('assessments.urls')),
    path('examinations/', include('examinations.urls')),
    path('doubts/', include('doubts.urls')),
    path('attendance/', include('attendance.urls')),
    path('analytics/', include('analytics.urls')),
    path('messages/', include('messaging.urls')),
    path('ai-assistant/', include('ai_assistant.urls')),
    path('notifications/', include('notifications.urls')),
    path('payments/', include('payments.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
