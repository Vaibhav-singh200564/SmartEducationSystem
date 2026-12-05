from django.urls import path
from attendance import views

app_name = 'attendance'

urlpatterns = [
    path('', views.attendance_home_view, name='home'),
    path('export/<int:course_id>/', views.export_attendance_csv_view, name='export_csv'),
]
