from django.urls import path
from courses import views

app_name = 'courses'

urlpatterns = [
    path('', views.course_list_view, name='list'),
    path('manage/', views.teacher_course_list_view, name='teacher_courses'),
    path('manage/create/', views.course_create_view, name='create'),
    path('manage/<slug:slug>/edit/', views.course_edit_view, name='edit'),
    path('manage/<slug:slug>/delete/', views.course_delete_view, name='delete'),
    path('manage/<slug:slug>/content/', views.course_manage_content_view, name='manage_content'),
    path('manage/<slug:slug>/toggle-publish/', views.toggle_course_publish_view, name='toggle_publish'),
    path('manage/<slug:slug>/modules/<int:module_id>/delete/', views.delete_module_view, name='delete_module'),
    path('manage/<slug:slug>/lessons/<int:lesson_id>/delete/', views.delete_lesson_view, name='delete_lesson'),
    path('manage/<slug:slug>/materials/<int:material_id>/delete/', views.delete_material_view, name='delete_material'),
    path('manage/<slug:slug>/students/<int:student_id>/remove/', views.remove_enrolled_student_view, name='remove_student'),
    path('admin/catalog/', views.admin_catalog_view, name='admin_catalog'),
    path('admin/courses/<int:course_id>/action/', views.admin_course_action_view, name='admin_course_action'),
    path('admin/categories/<int:category_id>/delete/', views.admin_delete_category_view, name='admin_delete_category'),
    path('<slug:slug>/', views.course_detail_view, name='detail'),
    path('<slug:slug>/enroll/', views.enroll_course_view, name='enroll'),
    path('<slug:slug>/bookmark/', views.toggle_bookmark_view, name='bookmark'),
    path('<slug:slug>/materials/<int:material_id>/download/', views.download_material_view, name='download_material'),
    path('<slug:slug>/report/', views.report_course_view, name='report'),
    path('<slug:slug>/learn/', views.course_learn_view, name='learn'),
    path('<slug:slug>/learn/<int:lesson_id>/', views.course_learn_view, name='learn_lesson'),
    path('<slug:slug>/learn/<int:lesson_id>/toggle/', views.toggle_lesson_complete_view, name='toggle_lesson'),
]
