"""Forms for quizzes, questions, AI quiz generator, assignments, and grading."""

from django import forms
from accounts.forms import StyledFormMixin
from accounts.models import CustomUser
from assessments.models import Assignment, AssignmentSubmission, Question, Quiz
from courses.models import Course, Enrollment, StudyMaterial


class QuizForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ('course', 'title', 'description', 'time_limit_minutes', 'passing_score', 'max_attempts', 'is_published')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            self.fields['course'].queryset = Course.objects.filter(teacher=teacher)
        self._apply_widget_styles()


class QuestionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Question
        fields = (
            'prompt', 'option_a', 'option_b', 'option_c', 'option_d',
            'correct_option', 'explanation', 'topic_tag', 'points',
        )
        widgets = {
            'prompt': forms.Textarea(attrs={'rows': 2}),
            'explanation': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class AIQuizGeneratorForm(StyledFormMixin, forms.Form):
    DIFFICULTY_CHOICES = [
        ('beginner', 'Beginner'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced'),
    ]

    course = forms.ModelChoiceField(queryset=Course.objects.none())
    title = forms.CharField(max_length=200, widget=forms.TextInput(attrs={'placeholder': 'e.g. Neural Networks Checkpoint Quiz'}))
    topic = forms.CharField(max_length=200, widget=forms.TextInput(attrs={'placeholder': 'e.g. Backpropagation & Gradient Descent'}))
    material = forms.ModelChoiceField(queryset=StudyMaterial.objects.none(), required=False, label='Use Existing Study Material (Optional)')
    source_text = forms.CharField(
        required=False,
        label='Or Paste Study Notes / Syllabus Excerpt (Optional)',
        widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'Paste lecture text or key concepts to base questions on...'}),
    )
    num_questions = forms.IntegerField(min_value=1, max_value=15, initial=5)
    difficulty = forms.ChoiceField(choices=DIFFICULTY_CHOICES, initial='intermediate')

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            self.fields['course'].queryset = Course.objects.filter(teacher=teacher)
            self.fields['material'].queryset = StudyMaterial.objects.filter(course__teacher=teacher).select_related('course')
        self._apply_widget_styles()


class AssignmentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Assignment
        fields = (
            'course', 'title', 'description', 'instructions', 'due_date',
            'max_marks', 'attachment', 'assigned_students',
            'allow_resubmit_before_deadline', 'allow_late_submission', 'is_published',
        )
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'instructions': forms.Textarea(attrs={'rows': 3}),
            'due_date': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'assigned_students': forms.SelectMultiple(attrs={'size': 4}),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        if teacher is not None:
            teacher_courses = Course.objects.filter(teacher=teacher)
            self.fields['course'].queryset = teacher_courses
            enrolled_student_ids = Enrollment.objects.filter(course__in=teacher_courses).values_list('student_id', flat=True)
            self.fields['assigned_students'].queryset = CustomUser.objects.filter(id__in=enrolled_student_ids).distinct()
        self.fields['assigned_students'].required = False
        self.fields['due_date'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        self._apply_widget_styles()


class AssignmentSubmissionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = AssignmentSubmission
        fields = ('submission_text', 'student_comment', 'file')
        widgets = {
            'submission_text': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write your solution, explanation, or repository notes...'}),
            'student_comment': forms.TextInput(attrs={'placeholder': 'Optional note to instructor (e.g. "Updated section 2")'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()

    def clean(self):
        cleaned = super().clean()
        text = (cleaned.get('submission_text') or '').strip()
        file = cleaned.get('file')
        if not text and not file and not (self.instance and self.instance.file):
            raise forms.ValidationError('Please enter a text response or upload a submission file.')
        return cleaned


class GradeSubmissionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = AssignmentSubmission
        fields = ('marks_obtained', 'status', 'feedback', 'graded_file')
        widgets = {
            'feedback': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Provide constructive feedback for the student...'}),
        }

    def __init__(self, *args, max_marks=100, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_marks = max_marks
        self.fields['marks_obtained'].required = False
        self._apply_widget_styles()

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get('status')
        marks = cleaned.get('marks_obtained')
        if status == AssignmentSubmission.Status.GRADED and marks is None:
            raise forms.ValidationError('Please enter marks when marking an assignment as Graded.')
        return cleaned

    def clean_marks_obtained(self):
        marks = self.cleaned_data.get('marks_obtained')
        if marks is not None and (marks < 0 or marks > self.max_marks):
            raise forms.ValidationError(f'Marks must be between 0 and {self.max_marks}.')
        return marks
