"""Forms for announcements and content moderation."""

from django import forms
from accounts.forms import StyledFormMixin
from courses.models import Course
from notifications.models import Announcement


class AnnouncementForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ('title', 'course', 'audience', 'priority', 'content', 'is_pinned')
        widgets = {
            'content': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write a clear announcement for your students or platform...'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.is_teacher and not user.is_admin_role:
            self.fields['course'].queryset = Course.objects.filter(teacher=user)
            self.fields['course'].required = True
            self.fields['audience'].choices = [(Announcement.Audience.COURSE, 'Course Enrolled Students')]
            self.fields['audience'].initial = Announcement.Audience.COURSE
        else:
            self.fields['course'].queryset = Course.objects.all()
            self.fields['course'].required = False
        self._apply_widget_styles()
