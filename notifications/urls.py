from django.urls import path
from notifications import views

app_name = 'notifications'

urlpatterns = [
    path('', views.notification_list_view, name='list'),
    path('<int:notif_id>/open/', views.open_notification_view, name='open'),
    path('<int:notif_id>/read/', views.mark_notification_read_view, name='mark_read'),
    path('read-all/', views.mark_all_read_view, name='mark_all_read'),
    path('announcements/', views.announcements_manage_view, name='announcements'),
    path('announcements/<int:ann_id>/delete/', views.delete_announcement_view, name='delete_announcement'),
    path('admin/reports/', views.admin_reports_view, name='admin_reports'),
]
