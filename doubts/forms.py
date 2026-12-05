"""Forms for doubt creation, replies, and scheduling live doubt sessions."""

from django import forms
from accounts.forms import StyledFormMixin
from courses.models import Course, Enrollment
from doubts.models import Doubt, DoubtReply, LiveDoubtSession, LiveSessionRegistration


class DoubtCreateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Doubt
        fields = ('course', 'topic', 'title', 'description', 'attachment')
        widgets = {
            'topic': forms.TextInput(attrs={'placeholder': 'e.g. Backpropagation, SQL Joins, Binary Search'}),
            'title': forms.TextInput(attrs={'placeholder': 'Short summary of your doubt'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Describe where you are stuck and what you tried...'}),
        }

    def __init__(self, *args, student=None, **kwargs):
        super().__init__(*args, **kwargs)
        if student is not None:
            enrolled_ids = Enrollment.objects.filter(student=student).values_list('course_id', flat=True)
            self.fields['course'].queryset = Course.objects.filter(id__in=enrolled_ids, is_published=True)
        self._apply_widget_styles()


class DoubtReplyForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = DoubtReply
        fields = ('message', 'attachment')
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Write your explanation or follow-up question...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class LiveDoubtSessionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = LiveDoubtSession
        fields = ('course', 'title', 'topic', 'description', 'scheduled_at', 'duration_minutes', 'meeting_url')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'scheduled_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'meeting_url': forms.URLInput(attrs={'placeholder': 'Optional external video link (leave blank for built-in live room)'}),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            self.fields['course'].queryset = Course.objects.filter(teacher=teacher)
        self.fields['scheduled_at'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        self._apply_widget_styles()


class LiveSessionRegisterForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = LiveSessionRegistration
        fields = ('pre_session_question',)
        widgets = {
            'pre_session_question': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Optional question you want covered during the live session...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()
