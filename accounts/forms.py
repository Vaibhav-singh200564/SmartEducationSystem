"""Authentication, registration, and profile settings forms."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from accounts.models import CustomUser, StudentProfile, TeacherProfile


class StyledFormMixin:
    """Apply consistent CSS form-control styling to all widgets."""

    def _apply_widget_styles(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
                widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault('class', 'form-select smart-input')
            else:
                widget.attrs.setdefault('class', 'form-control smart-input')


class CustomLoginForm(StyledFormMixin, AuthenticationForm):
    username = forms.CharField(
        label='Username or Email',
        widget=forms.TextInput(attrs={'placeholder': 'Enter username or email', 'autofocus': True}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter your password'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class RegistrationForm(StyledFormMixin, UserCreationForm):
    role = forms.ChoiceField(
        choices=[
            (CustomUser.Role.STUDENT, 'Student — Enroll in courses & track AI-guided learning'),
            (CustomUser.Role.TEACHER, 'Teacher — Create courses, quizzes & manage classes'),
        ],
        initial=CustomUser.Role.STUDENT,
    )
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)

    # Optional role-specific fields captured smoothly at registration
    program = forms.CharField(max_length=120, required=False, label='Program / Major')
    interests = forms.CharField(max_length=255, required=False, label='Learning Interests')
    department = forms.CharField(max_length=120, required=False, label='Department')
    qualification = forms.CharField(max_length=120, required=False, label='Qualification')

    class Meta:
        model = CustomUser
        fields = ('username', 'first_name', 'last_name', 'email', 'role', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()
        self.fields['username'].widget.attrs['placeholder'] = 'e.g. aarav_sharma'
        self.fields['first_name'].widget.attrs['placeholder'] = 'First name'
        self.fields['last_name'].widget.attrs['placeholder'] = 'Last name'
        self.fields['email'].widget.attrs['placeholder'] = 'you@university.edu'
        self.fields['program'].widget.attrs['placeholder'] = 'e.g. B.Tech Computer Science'
        self.fields['interests'].widget.attrs['placeholder'] = 'e.g. Python, Machine Learning, Web Dev'
        self.fields['department'].widget.attrs['placeholder'] = 'e.g. School of Computing'
        self.fields['qualification'].widget.attrs['placeholder'] = 'e.g. M.Tech / Ph.D. in AI'

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name'].strip()
        user.last_name = self.cleaned_data['last_name'].strip()
        user.role = self.cleaned_data['role']
        if commit:
            user.save()
            if user.role == CustomUser.Role.STUDENT:
                profile, _ = StudentProfile.objects.get_or_create(user=user)
                if self.cleaned_data.get('program'):
                    profile.program = self.cleaned_data['program']
                if self.cleaned_data.get('interests'):
                    profile.interests = self.cleaned_data['interests']
                profile.save()
            elif user.role == CustomUser.Role.TEACHER:
                profile, _ = TeacherProfile.objects.get_or_create(user=user)
                if self.cleaned_data.get('department'):
                    profile.department = self.cleaned_data['department']
                if self.cleaned_data.get('qualification'):
                    profile.qualification = self.cleaned_data['qualification']
                profile.approval_status = TeacherProfile.ApprovalStatus.PENDING
                profile.save()
        return user


class UserProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ('first_name', 'last_name', 'email', 'phone', 'bio', 'avatar')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Share a brief academic bio...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class StudentProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ('program', 'grade_level', 'interests', 'learning_style', 'target_weekly_hours')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class TeacherProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ('department', 'qualification', 'specialization', 'experience_years')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()
