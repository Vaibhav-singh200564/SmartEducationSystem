from django.contrib import admin
from assessments.models import Assignment, AssignmentSubmission, AssignmentSubmissionHistory, Question, Quiz, QuizAttempt

admin.site.register(Quiz)
admin.site.register(Question)
admin.site.register(QuizAttempt)
admin.site.register(Assignment)
admin.site.register(AssignmentSubmission)
admin.site.register(AssignmentSubmissionHistory)
