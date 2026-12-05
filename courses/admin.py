from django.contrib import admin
from courses.models import Category, Course, CourseBookmark, CourseModule, Enrollment, Lesson, StudyMaterial

admin.site.register(Category)
admin.site.register(Course)
admin.site.register(CourseModule)
admin.site.register(Lesson)
admin.site.register(StudyMaterial)
admin.site.register(Enrollment)
admin.site.register(CourseBookmark)
