"""Forms for starting conversations and sending direct messages."""

from django import forms
from accounts.forms import StyledFormMixin
from accounts.models import CustomUser
from courses.models import Course, Enrollment
from messaging.models import DirectMessage


class NewConversationForm(StyledFormMixin, forms.Form):
    recipient = forms.ModelChoiceField(queryset=CustomUser.objects.none(), label='Recipient')
    course = forms.ModelChoiceField(queryset=Course.objects.none(), required=False, label='Related Course (Optional)')
    subject = forms.CharField(max_length=200, widget=forms.TextInput(attrs={'placeholder': 'Subject (e.g. Schedule or syllabus question)'}))
    body = forms.CharField(widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write your message...'}), label='Message')
    attachment = forms.FileField(required=False)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            if user.is_student:
                enrolled_courses = Course.objects.filter(enrollments__student=user).distinct()
                teacher_ids = enrolled_courses.values_list('teacher_id', flat=True)
                self.fields['recipient'].queryset = CustomUser.objects.filter(id__in=teacher_ids)
                self.fields['course'].queryset = enrolled_courses
            elif user.is_teacher:
                taught_courses = Course.objects.filter(teacher=user)
                student_ids = Enrollment.objects.filter(course__in=taught_courses).values_list('student_id', flat=True)
                self.fields['recipient'].queryset = CustomUser.objects.filter(id__in=student_ids).distinct()
                self.fields['course'].queryset = taught_courses
            else:
                self.fields['recipient'].queryset = CustomUser.objects.exclude(pk=user.id)
                self.fields['course'].queryset = Course.objects.all()
        self._apply_widget_styles()


class DirectMessageForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = DirectMessage
        fields = ('body', 'attachment')
        widgets = {
            'body': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Type your reply...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()
