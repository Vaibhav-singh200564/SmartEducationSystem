from django.urls import path
from assessments import views

app_name = 'assessments'

urlpatterns = [
    path('quizzes/', views.quiz_list_view, name='quiz_list'),
    path('quizzes/create/', views.quiz_create_view, name='quiz_create'),
    path('quizzes/ai-generate/', views.ai_quiz_generator_view, name='ai_quiz_generator'),
    path('quizzes/<int:quiz_id>/review/', views.ai_quiz_review_view, name='ai_quiz_review'),
    path('quizzes/<int:quiz_id>/edit/', views.quiz_edit_view, name='quiz_edit'),
    path('quizzes/<int:quiz_id>/questions/<int:question_id>/delete/', views.delete_question_view, name='delete_question'),
    path('quizzes/<int:quiz_id>/take/', views.take_quiz_view, name='take_quiz'),
    path('attempts/<int:attempt_id>/result/', views.quiz_result_view, name='quiz_result'),
    path('assignments/', views.assignment_list_view, name='assignment_list'),
    path('assignments/create/', views.assignment_create_view, name='assignment_create'),
    path('assignments/<int:assignment_id>/', views.assignment_detail_view, name='assignment_detail'),
    path('assignments/<int:assignment_id>/reference/', views.download_assignment_reference_view, name='assignment_reference_download'),
    path('assignments/<int:assignment_id>/evaluate/', views.assignment_evaluate_view, name='assignment_evaluate'),
    path('submissions/<int:submission_id>/download/', views.download_submission_file_view, name='submission_file_download'),
]
