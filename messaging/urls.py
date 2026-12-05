from django.urls import path
from messaging import views

app_name = 'messaging'

urlpatterns = [
    path('', views.inbox_view, name='inbox'),
    path('<int:conversation_id>/', views.inbox_view, name='conversation'),
    path('attachments/<int:message_id>/download/', views.message_attachment_download_view, name='attachment_download'),
]
