from django.urls import path
from doubts import views

app_name = 'doubts'

urlpatterns = [
    path('', views.doubt_list_view, name='doubt_list'),
    path('create/', views.doubt_create_view, name='doubt_create'),
    path('<int:doubt_id>/', views.doubt_detail_view, name='doubt_detail'),
    path('<int:doubt_id>/attachment/', views.doubt_attachment_download_view, name='doubt_attachment'),
    path('replies/<int:reply_id>/attachment/', views.doubt_reply_attachment_download_view, name='reply_attachment'),
    path('live-sessions/', views.live_session_list_view, name='live_session_list'),
    path('live-sessions/create/', views.live_session_create_view, name='live_session_create'),
    path('live-sessions/<int:session_id>/', views.live_session_detail_view, name='live_session_detail'),
    path('live-sessions/<int:session_id>/join/', views.live_session_join_view, name='live_session_join'),
]
