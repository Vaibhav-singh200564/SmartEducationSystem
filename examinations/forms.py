"""Forms for creating and configuring online examinations and exam questions."""

from django import forms
from accounts.forms import StyledFormMixin
from courses.models import Course
from examinations.models import Exam, ExamQuestion


class ExamForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Exam
        fields = (
            'course', 'title', 'description', 'instructions', 'rules',
            'scheduled_start', 'scheduled_end', 'duration_minutes',
            'passing_score', 'max_attempts',
            'require_camera', 'require_fullscreen', 'max_integrity_violations',
            'show_results_immediately', 'allow_answer_review', 'is_published',
        )
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
            'instructions': forms.Textarea(attrs={'rows': 3}),
            'rules': forms.Textarea(attrs={'rows': 3}),
            'scheduled_start': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'scheduled_end': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            self.fields['course'].queryset = Course.objects.filter(teacher=teacher)
        self.fields['scheduled_start'].required = False
        self.fields['scheduled_end'].required = False
        self.fields['max_integrity_violations'].label = 'Allowed integrity violations'
        self.fields['max_integrity_violations'].help_text = (
            'Tab switches and fullscreen exits are counted together. The exam auto-submits when this limit is exceeded (maximum 3).'
        )
        self.fields['scheduled_start'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        self.fields['scheduled_end'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        self._apply_widget_styles()

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('scheduled_start')
        end = cleaned.get('scheduled_end')
        if start and end and end <= start:
            raise forms.ValidationError('Scheduled end time must be after the start time.')
        return cleaned


class ExamQuestionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = ExamQuestion
        fields = (
            'prompt', 'option_a', 'option_b', 'option_c', 'option_d',
            'correct_option', 'explanation', 'topic_tag', 'marks',
        )
        widgets = {
            'prompt': forms.Textarea(attrs={'rows': 2}),
            'explanation': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()
