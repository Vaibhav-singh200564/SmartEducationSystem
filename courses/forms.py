"""Forms for courses, categories, modules, lessons, and study materials."""

from django import forms
from accounts.forms import StyledFormMixin
from courses.models import Category, Course, CourseModule, Lesson, StudyMaterial


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ('name', 'description', 'icon', 'color')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class CourseForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = (
            'title', 'code', 'category', 'level', 'duration_hours', 'fee_amount',
            'short_description', 'description', 'topics_tags', 'thumbnail', 'is_published',
        )
        widgets = {
            'short_description': forms.TextInput(attrs={'placeholder': 'One-line course summary'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Detailed syllabus and outcomes...'}),
            'topics_tags': forms.TextInput(attrs={'placeholder': 'e.g. Python, OOP, REST APIs, Databases'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class CourseModuleForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = CourseModule
        fields = ('title', 'order', 'description')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Module learning objectives...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_styles()


class LessonForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Lesson
        fields = ('module', 'title', 'order', 'duration_minutes', 'topic_tag', 'video_url', 'content', 'is_preview')
        widgets = {
            'content': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Lesson notes, code snippets, and key takeaways...'}),
            'video_url': forms.URLInput(attrs={'placeholder': 'https://www.youtube.com/watch?v=...'}),
        }

    def __init__(self, *args, course=None, **kwargs):
        super().__init__(*args, **kwargs)
        if course is not None:
            self.fields['module'].queryset = course.modules.all()
        self.fields['module'].required = False
        self._apply_widget_styles()


class StudyMaterialForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = StudyMaterial
        fields = ('title', 'lesson', 'material_type', 'file', 'external_url', 'content_text')
        widgets = {
            'content_text': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Paste notes or key concepts (also powers AI Quiz Generator)...'}),
        }

    def __init__(self, *args, course=None, **kwargs):
        super().__init__(*args, **kwargs)
        if course is not None:
            self.fields['lesson'].queryset = course.lessons.all()
        self.fields['lesson'].required = False
        self._apply_widget_styles()
