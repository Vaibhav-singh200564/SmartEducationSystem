from django.urls import path
from examinations import views

app_name = 'examinations'

urlpatterns = [
    path('', views.exam_list_view, name='exam_list'),
    path('create/', views.exam_create_view, name='exam_create'),
    path('<int:exam_id>/edit/', views.exam_edit_view, name='exam_edit'),
    path('<int:exam_id>/questions/<int:question_id>/delete/', views.exam_delete_question_view, name='delete_question'),
    path('<int:exam_id>/attempts/', views.exam_teacher_attempts_view, name='exam_attempts'),
    path('<int:exam_id>/start/', views.exam_preflight_view, name='exam_preflight'),
    path('attempts/<int:attempt_id>/take/', views.exam_take_view, name='exam_take'),
    path('attempts/<int:attempt_id>/save-answer/', views.exam_save_answer_api, name='save_answer'),
    path('attempts/<int:attempt_id>/monitoring-event/', views.exam_monitoring_event_api, name='monitoring_event'),
    path('attempts/<int:attempt_id>/resume/', views.exam_resume_api, name='resume'),
    path('attempts/<int:attempt_id>/result/', views.exam_result_view, name='exam_result'),
]
