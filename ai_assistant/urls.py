from django.urls import path
from ai_assistant import views

app_name = 'ai_assistant'

urlpatterns = [
    path('', views.ai_study_assistant_view, name='home'),
    path('session/new/', views.create_session_view, name='new_session'),
    path('session/<int:session_id>/', views.ai_study_assistant_view, name='session'),
    path('session/<int:session_id>/delete/', views.delete_session_view, name='delete_session'),
    path('api/ask/', views.ask_ai_api, name='api_ask'),
]
