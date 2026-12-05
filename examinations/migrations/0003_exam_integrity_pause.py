import django.core.validators
from django.db import migrations, models


def cap_integrity_violation_limits(apps, schema_editor):
    Exam = apps.get_model('examinations', 'Exam')
    Exam.objects.filter(max_integrity_violations__gt=3).update(max_integrity_violations=3)


class Migration(migrations.Migration):

    dependencies = [
        ('examinations', '0002_exam_max_tab_switches_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='exam',
            old_name='max_tab_switches',
            new_name='max_integrity_violations',
        ),
        migrations.RunPython(cap_integrity_violation_limits, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='exam',
            name='max_integrity_violations',
            field=models.PositiveSmallIntegerField(
                default=3,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(3),
                ],
            ),
        ),
        migrations.AddField(
            model_name='examattempt',
            name='paused_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='examattempt',
            name='status',
            field=models.CharField(
                choices=[
                    ('in_progress', 'In Progress'),
                    ('submitted', 'Submitted'),
                    ('auto_submitted', 'Auto-Submitted (Time Expired)'),
                    ('terminated', 'Auto-Submitted (Integrity Violation Limit Exceeded)'),
                ],
                db_index=True,
                default='in_progress',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='cameramonitoringevent',
            name='event_type',
            field=models.CharField(
                choices=[
                    ('permission_granted', 'Camera Permission Granted'),
                    ('permission_denied', 'Camera Permission Denied'),
                    ('camera_disconnected', 'Camera Disconnected'),
                    ('camera_restored', 'Camera Restored'),
                    ('fullscreen_entered', 'Fullscreen Entered'),
                    ('fullscreen_exited', 'Fullscreen Exited'),
                    ('tab_hidden', 'Tab Switched / Window Blurred'),
                    ('exam_resumed', 'Examination Resumed'),
                    ('exam_started', 'Examination Started'),
                    ('exam_submitted', 'Examination Submitted'),
                    ('exam_terminated', 'Examination Terminated (Integrity Limit)'),
                ],
                db_index=True,
                max_length=32,
            ),
        ),
    ]
