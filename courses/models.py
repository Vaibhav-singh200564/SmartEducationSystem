"""Course catalog, lessons, study materials, and enrollment models."""

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from core.storage import private_storage, unique_upload_path
from core.validators import validate_document_file, validate_image_file


class Category(models.Model):
    """Subject category grouping courses."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, default='bi-book')
    color = models.CharField(max_length=20, default='#14b8a6')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Course(models.Model):
    """Course created by a teacher and open for student enrollment."""

    class Level(models.TextChoices):
        BEGINNER = 'beginner', 'Beginner'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        ADVANCED = 'advanced', 'Advanced'

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    code = models.CharField(max_length=24, blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        related_name='courses',
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='taught_courses',
    )
    short_description = models.CharField(max_length=280, blank=True)
    description = models.TextField()
    thumbnail = models.ImageField(
        upload_to='course_thumbnails/',
        blank=True,
        null=True,
        validators=[validate_image_file],
    )
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    duration_hours = models.PositiveSmallIntegerField(default=8, validators=[MinValueValidator(1)])
    fee_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    topics_tags = models.CharField(
        max_length=255,
        blank=True,
        help_text='Comma-separated key topics covered in this course',
    )
    is_published = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title)[:180] or 'course'
            slug = base_slug
            counter = 1
            while Course.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base_slug}-{counter}'
                counter += 1
            self.slug = slug
        if not self.short_description and self.description:
            self.short_description = self.description[:250]
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    @property
    def enrolled_count(self):
        return self.enrollments.count()

    @property
    def topic_list(self):
        """Return cleaned topic tags for display in cards and quick-preview popovers."""
        if not self.topics_tags:
            return []
        return [t.strip() for t in self.topics_tags.split(',') if t.strip()]

    @property
    def cover_image_static(self):
        """Return a themed static cover illustration path based on category/code."""
        cat_text = ((self.category.name if self.category else '') + ' ' + (self.code or '') + ' ' + self.title).lower()
        if any(k in cat_text for k in ('ai', 'machine', 'intelligence', 'neural', 'data science')):
            return 'images/cover-ai.jpg'
        if any(k in cat_text for k in ('web', 'django', 'full-stack', 'rest', 'frontend', 'javascript')):
            return 'images/cover-web.jpg'
        if any(k in cat_text for k in ('algorithm', 'structure', 'cs-', 'complexity', 'dsa')):
            return 'images/cover-dsa.jpg'
        if any(k in cat_text for k in ('database', 'sql', 'cloud', 'db-')):
            return 'images/cover-db.jpg'
        return 'images/cover-ai.jpg'


class CourseModule(models.Model):
    """Logical module/chapter grouping lessons inside a course."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='modules')
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f'{self.course.title} - Module {self.order}: {self.title}'


class Lesson(models.Model):
    """Ordered instructional unit inside a course."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='lessons')
    module = models.ForeignKey(
        CourseModule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='lessons',
    )
    title = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=1)
    content = models.TextField(blank=True)
    video_url = models.URLField(blank=True, help_text='YouTube, Vimeo, or direct video embed URL')
    duration_minutes = models.PositiveSmallIntegerField(default=15, validators=[MinValueValidator(1)])
    topic_tag = models.CharField(max_length=100, blank=True)
    is_preview = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f'{self.course.title} - {self.order}. {self.title}'

    @property
    def embed_video_url(self):
        """Convert standard YouTube/Vimeo watch links into safe embed URLs."""
        url = (self.video_url or '').strip()
        if not url:
            return ''
        if 'youtube.com/watch?v=' in url:
            video_id = url.split('watch?v=')[-1].split('&')[0]
            return f'https://www.youtube.com/embed/{video_id}'
        if 'youtu.be/' in url:
            video_id = url.split('youtu.be/')[-1].split('?')[0]
            return f'https://www.youtube.com/embed/{video_id}'
        return url


class StudyMaterial(models.Model):
    """Downloadable PDFs, lecture notes, slides, and reference links."""

    class MaterialType(models.TextChoices):
        PDF = 'pdf', 'PDF Document'
        NOTES = 'notes', 'Study Notes'
        SLIDES = 'slides', 'Presentation Slides'
        LINK = 'link', 'External Resource'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='materials')
    lesson = models.ForeignKey(
        Lesson,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='materials',
    )
    title = models.CharField(max_length=200)
    material_type = models.CharField(
        max_length=20,
        choices=MaterialType.choices,
        default=MaterialType.NOTES,
    )
    file = models.FileField(
        storage=private_storage,
        upload_to=unique_upload_path('study_materials'),
        blank=True,
        null=True,
        validators=[validate_document_file],
    )
    content_text = models.TextField(blank=True, help_text='Text notes or summary (also usable by AI Quiz Generator)')
    external_url = models.URLField(blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='uploaded_materials',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.course.title})'


class Enrollment(models.Model):
    """Tracks student course enrollment and lesson completion progress."""

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='enrollments',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='enrollments',
    )
    completed_lessons = models.ManyToManyField(Lesson, blank=True, related_name='completed_by_enrollments')
    last_lesson = models.ForeignKey(
        Lesson,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
    )
    progress_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    is_completed = models.BooleanField(default=False)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_accessed_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('student', 'course')
        ordering = ['-enrolled_at']

    def recalculate_progress(self):
        """Recompute completion percentage from completed lessons."""
        total = self.course.lessons.count()
        if total == 0:
            pct = 0
        else:
            done = self.completed_lessons.filter(course=self.course).count()
            pct = round((done / total) * 100, 2)
        self.progress_percent = pct
        if total > 0 and pct >= 100:
            self.is_completed = True
            if not self.completed_at:
                self.completed_at = timezone.now()
        else:
            self.is_completed = False
            self.completed_at = None
        self.save(update_fields=['progress_percent', 'is_completed', 'completed_at', 'last_accessed_at'])
        return self.progress_percent

    def __str__(self):
        return f'{self.student.display_name} -> {self.course.title} ({self.progress_percent}%)'


class CourseBookmark(models.Model):
    """Persisted course bookmark for students."""

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookmarked_courses',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='bookmarked_by',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'course')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.student.display_name} bookmarked {self.course.title}'
