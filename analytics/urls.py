from django.urls import path
from analytics import views

app_name = 'analytics'

urlpatterns = [
    path('', views.performance_analytics_view, name='home'),
    path('api/summary/', views.analytics_summary_api, name='api_summary'),
    path('api/recommendations/refresh/', views.refresh_recommendations_api, name='api_refresh_recs'),
    path('api/recommendations/<int:rec_id>/dismiss/', views.dismiss_recommendation_api, name='api_dismiss_rec'),
]
