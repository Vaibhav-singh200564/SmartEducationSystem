"""End-to-end tests for authentication, RBAC, LMS workflows, assessments, attendance, and AI."""

import json
from datetime import timedelta
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser, TeacherProfile
from assessments.models import (
    Assignment,
    AssignmentSubmission,
    AssignmentSubmissionHistory,
    Question,
    Quiz,
    QuizAttempt,
)
from attendance.models import Attendance, AttendanceSession
from courses.models import Category, Course, CourseBookmark, CourseModule, Enrollment, Lesson
from doubts.models import Doubt, DoubtReply, LiveDoubtSession, LiveSessionRegistration
from examinations.models import CameraMonitoringEvent, Exam, ExamAttempt, ExamQuestion
from messaging.models import Conversation, DirectMessage
from notifications.models import Notification
from payments.models import PaymentTransaction


class SmartEducationPlatformTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo_data')

    def setUp(self):
        self.student = CustomUser.objects.get(username='student_demo')
        self.teacher = CustomUser.objects.get(username='teacher_demo')
        self.pending_teacher = CustomUser.objects.get(username='teacher_pending')
        self.admin = CustomUser.objects.get(username='admin_demo')

    def test_public_and_role_dashboards_render(self):
        # Landing & Auth pages
        self.assertEqual(self.client.get(reverse('core:landing')).status_code, 200)
        self.assertEqual(self.client.get(reverse('accounts:login')).status_code, 200)
        self.assertEqual(self.client.get(reverse('accounts:register')).status_code, 200)
        self.assertEqual(self.client.get(reverse('courses:list')).status_code, 200)

        # Student pages
        self.client.force_login(self.student)
        for url_name in (
            'core:student_dashboard',
            'attendance:home',
            'analytics:home',
            'ai_assistant:home',
            'accounts:profile',
            'notifications:list',
            'assessments:quiz_list',
            'assessments:assignment_list',
            'examinations:exam_list',
            'doubts:doubt_list',
            'doubts:live_session_list',
            'messaging:inbox',
            'payments:home',
        ):
            res = self.client.get(reverse(url_name))
            self.assertEqual(res.status_code, 200, f'Failed for student route {url_name}')

        # Teacher pages
        self.client.force_login(self.teacher)
        for url_name in (
            'core:teacher_dashboard',
            'courses:teacher_courses',
            'assessments:ai_quiz_generator',
            'attendance:home',
            'analytics:home',
            'notifications:announcements',
            'examinations:exam_list',
            'doubts:doubt_list',
            'doubts:live_session_list',
            'messaging:inbox',
            'payments:home',
        ):
            res = self.client.get(reverse(url_name))
            self.assertEqual(res.status_code, 200, f'Failed for teacher route {url_name}')

        # Admin pages
        self.client.force_login(self.admin)
        for url_name in (
            'core:admin_dashboard',
            'accounts:admin_users',
            'courses:admin_catalog',
            'notifications:admin_reports',
            'core:admin_activity',
            'analytics:home',
        ):
            res = self.client.get(reverse(url_name))
            self.assertEqual(res.status_code, 200, f'Failed for admin route {url_name}')

    def test_rbac_enforcement_and_teacher_approval(self):
        # Student cannot access teacher or admin dashboards
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('core:teacher_dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('core:admin_dashboard')).status_code, 403)

        # Pending teacher is redirected to pending page
        self.client.force_login(self.pending_teacher)
        res = self.client.get(reverse('core:teacher_dashboard'))
        self.assertRedirects(res, reverse('accounts:teacher_pending'))

        # Admin approves pending teacher
        self.client.force_login(self.admin)
        self.client.post(
            reverse('accounts:admin_teacher_action', args=[self.pending_teacher.id]),
            {'action': 'approve'},
        )
        self.pending_teacher.refresh_from_db()
        self.assertTrue(self.pending_teacher.is_approved_teacher)

        # Now approved teacher can access teacher dashboard
        self.client.force_login(self.pending_teacher)
        self.assertEqual(self.client.get(reverse('core:teacher_dashboard')).status_code, 200)

    def test_enrollment_lesson_toggle_and_unauthorized_course_block(self):
        db_course = Course.objects.get(code='DB-210')
        # Student is not enrolled in DB-210 yet -> redirected from learn view to detail
        self.client.force_login(self.student)
        res = self.client.get(reverse('courses:learn', args=[db_course.slug]))
        self.assertRedirects(res, reverse('courses:detail', args=[db_course.slug]))

        # Enroll and access learning page
        self.client.post(reverse('courses:enroll', args=[db_course.slug]))
        self.assertTrue(Enrollment.objects.filter(student=self.student, course=db_course).exists())
        learn_res = self.client.get(reverse('courses:learn', args=[db_course.slug]))
        self.assertEqual(learn_res.status_code, 200)

        # Toggle first lesson complete via AJAX
        lesson = db_course.lessons.first()
        toggle_res = self.client.post(
            reverse('courses:toggle_lesson', args=[db_course.slug, lesson.id]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(toggle_res.status_code, 200)
        data = toggle_res.json()
        self.assertTrue(data['completed'])
        self.assertGreater(data['progress_percent'], 0)

    def test_automated_quiz_evaluation_and_ai_quiz_generator(self):
        # Teacher generates an AI quiz and publishes it after review
        self.client.force_login(self.teacher)
        course = Course.objects.get(code='AI-301')
        gen_res = self.client.post(reverse('assessments:ai_quiz_generator'), {
            'course': course.id,
            'title': 'Backpropagation Quick Check',
            'topic': 'Backpropagation',
            'source_text': 'Backpropagation computes gradients via the chain rule across layers.',
            'num_questions': 3,
            'difficulty': 'intermediate',
        })
        quiz = Quiz.objects.get(title='Backpropagation Quick Check')
        self.assertEqual(quiz.questions.count(), 3)
        self.assertFalse(quiz.is_published)
        self.assertRedirects(gen_res, reverse('assessments:ai_quiz_review', args=[quiz.id]))

        # Teacher reviews & publishes
        post_data = {'action': 'publish'}
        for q in quiz.questions.all():
            post_data[f'prompt_{q.id}'] = q.prompt
            post_data[f'option_a_{q.id}'] = q.option_a
            post_data[f'option_b_{q.id}'] = q.option_b
            post_data[f'option_c_{q.id}'] = q.option_c
            post_data[f'option_d_{q.id}'] = q.option_d
            post_data[f'correct_{q.id}'] = q.correct_option
            post_data[f'explanation_{q.id}'] = q.explanation
            post_data[f'topic_{q.id}'] = q.topic_tag
        self.client.post(reverse('assessments:ai_quiz_review', args=[quiz.id]), post_data)
        quiz.refresh_from_db()
        self.assertTrue(quiz.is_published)

        # Student takes the quiz and receives immediate automated evaluation
        self.client.force_login(self.student)
        answers = {f'question_{q.id}': q.correct_option for q in quiz.questions.all()}
        take_res = self.client.post(reverse('assessments:take_quiz', args=[quiz.id]), answers)
        attempt = QuizAttempt.objects.filter(quiz=quiz, student=self.student).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(float(attempt.percentage), 100.0)
        self.assertRedirects(take_res, reverse('assessments:quiz_result', args=[attempt.id]))

    def test_assignment_submission_and_teacher_grading(self):
        assignment = Assignment.objects.filter(course__code='AI-301').first()
        self.client.force_login(self.student)
        self.client.post(reverse('assessments:assignment_detail', args=[assignment.id]), {
            'submission_text': 'Completed gradient descent comparison across all 3 learning rates.',
        })
        sub = AssignmentSubmission.objects.get(assignment=assignment, student=self.student)
        self.assertEqual(sub.status, AssignmentSubmission.Status.SUBMITTED)

        self.client.force_login(self.teacher)
        self.client.post(reverse('assessments:assignment_evaluate', args=[assignment.id]), {
            'submission_id': sub.id,
            'marks_obtained': '94',
            'status': 'graded',
            'feedback': 'Well structured convergence charts!',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.status, AssignmentSubmission.Status.GRADED)
        self.assertEqual(float(sub.marks_obtained), 94.0)

    def test_attendance_marking_and_ai_assistant_api(self):
        course = Course.objects.get(code='WEB-204')
        self.client.force_login(self.teacher)
        today_str = timezone.localdate().isoformat()
        self.client.post(reverse('attendance:home'), {
            'course_id': course.id,
            'date': today_str,
            f'status_{self.student.id}': Attendance.Status.PRESENT,
            f'remarks_{self.student.id}': 'Participated actively',
        })
        self.assertTrue(
            Attendance.objects.filter(course=course, student=self.student, date=timezone.localdate()).exists()
        )

        # AI Study Assistant AJAX endpoint (works with Gemini or offline fallback)
        self.client.force_login(self.student)
        ai_res = self.client.post(
            reverse('ai_assistant:api_ask'),
            data=json.dumps({
                'question': 'Explain Big-O notation with an example',
                'subject': 'Algorithms',
                'mode': 'steps',
            }),
            content_type='application/json',
        )
        self.assertEqual(ai_res.status_code, 200)
        ai_json = ai_res.json()
        self.assertTrue(len(ai_json['reply']) > 40)
        self.assertIn('session_id', ai_json)

    def test_course_bookmarks_modules_and_password_reset_views(self):
        self.assertEqual(self.client.get(reverse('accounts:password_reset')).status_code, 200)

        course = Course.objects.get(code='AI-301')
        self.assertTrue(course.modules.exists())

        self.client.force_login(self.student)
        self.client.post(reverse('courses:bookmark', args=[course.slug]))
        self.assertTrue(CourseBookmark.objects.filter(student=self.student, course=course).exists())
        self.client.post(reverse('courses:bookmark', args=[course.slug]))
        self.assertFalse(CourseBookmark.objects.filter(student=self.student, course=course).exists())

    def test_online_examination_camera_monitoring_autosave_and_timeout(self):
        exam = Exam.objects.first()
        self.assertIsNotNone(exam)
        self.assertTrue(exam.require_camera)

        self.client.force_login(self.student)
        # Pre-flight renders
        self.assertEqual(self.client.get(reverse('examinations:exam_preflight', args=[exam.id])).status_code, 200)

        # Cannot start without camera verification & consent
        blocked_res = self.client.post(reverse('examinations:exam_preflight', args=[exam.id]), {
            'camera_consented': '',
            'camera_verified': '0',
        })
        self.assertRedirects(blocked_res, reverse('examinations:exam_preflight', args=[exam.id]))
        self.assertEqual(ExamAttempt.objects.filter(exam=exam, student=self.student).count(), 0)

        # Start exam with camera verified and explicit consent
        start_res = self.client.post(reverse('examinations:exam_preflight', args=[exam.id]), {
            'camera_consented': 'on',
            'camera_verified': '1',
        })
        attempt = ExamAttempt.objects.get(exam=exam, student=self.student)
        self.assertRedirects(start_res, reverse('examinations:exam_take', args=[attempt.id]))
        self.assertTrue(attempt.camera_consented)
        self.assertTrue(attempt.camera_verified)
        self.assertTrue(attempt.monitoring_events.filter(event_type=CameraMonitoringEvent.EventType.EXAM_STARTED).exists())

        # AJAX answer auto-save
        q1 = exam.questions.first()
        save_res = self.client.post(
            reverse('examinations:save_answer', args=[attempt.id]),
            data=json.dumps({'question_id': q1.id, 'option': q1.correct_option}),
            content_type='application/json',
        )
        self.assertEqual(save_res.status_code, 200)
        self.assertTrue(save_res.json()['saved'])

        # Camera disconnection monitoring event recorded
        mon_res = self.client.post(
            reverse('examinations:monitoring_event', args=[attempt.id]),
            data=json.dumps({'event_type': 'camera_disconnected', 'details': 'Test camera unplug'}),
            content_type='application/json',
        )
        self.assertEqual(mon_res.status_code, 200)
        self.assertTrue(
            attempt.monitoring_events.filter(event_type=CameraMonitoringEvent.EventType.CAMERA_DISCONNECTED).exists()
        )

        # Simulate timer expiry -> automatic submission on server
        attempt.expires_at = timezone.now() - timedelta(seconds=5)
        attempt.save(update_fields=['expires_at'])
        take_res = self.client.get(reverse('examinations:exam_take', args=[attempt.id]))
        self.assertRedirects(take_res, reverse('examinations:exam_result', args=[attempt.id]))

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, ExamAttempt.Status.AUTO_SUBMITTED)
        self.assertGreater(float(attempt.score), 0)

        # Other student cannot view another student's exam result
        maya = CustomUser.objects.get(username='student_maya')
        self.client.force_login(maya)
        self.assertEqual(self.client.get(reverse('examinations:exam_result', args=[attempt.id])).status_code, 403)

        # Teacher can review attempts
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse('examinations:exam_attempts', args=[exam.id])).status_code, 200)

    def test_exam_combined_integrity_violations_pause_and_auto_submit(self):
        exam = Exam.objects.first()
        self.client.force_login(self.student)
        self.client.post(reverse('examinations:exam_preflight', args=[exam.id]), {
            'camera_consented': 'on',
            'camera_verified': '1',
        })
        attempt = ExamAttempt.objects.filter(exam=exam, student=self.student, status=ExamAttempt.Status.IN_PROGRESS).first()
        self.assertIsNotNone(attempt)

        violation_types = ('tab_hidden', 'fullscreen_exited', 'tab_hidden')
        for i, event_type in enumerate(violation_types, start=1):
            res = self.client.post(
                reverse('examinations:monitoring_event', args=[attempt.id]),
                data=json.dumps({'event_type': event_type, 'details': f'Violation {i}'}),
                content_type='application/json',
            )
            self.assertEqual(res.status_code, 200)
            self.assertFalse(res.json()['terminated'])
            self.assertEqual(res.json()['violation_count'], i)
            self.assertTrue(res.json()['paused'])

            if i == 1:
                paused_page = self.client.get(reverse('examinations:exam_take', args=[attempt.id]))
                self.assertEqual(paused_page.status_code, 200)
                self.assertContains(paused_page, 'Examination Paused')

                duplicate = self.client.post(
                    reverse('examinations:monitoring_event', args=[attempt.id]),
                    data=json.dumps({'event_type': event_type, 'details': 'Duplicate signal'}),
                    content_type='application/json',
                )
                self.assertEqual(duplicate.json()['violation_count'], 1)

                q1 = exam.questions.first()
                save_res = self.client.post(
                    reverse('examinations:save_answer', args=[attempt.id]),
                    data=json.dumps({'question_id': q1.id, 'option': q1.correct_option}),
                    content_type='application/json',
                )
                self.assertEqual(save_res.status_code, 409)
                self.assertTrue(save_res.json()['paused'])

            attempt.refresh_from_db()
            expires_before_resume = attempt.expires_at
            resume_res = self.client.post(reverse('examinations:resume', args=[attempt.id]))
            self.assertEqual(resume_res.status_code, 200)
            self.assertTrue(resume_res.json()['resumed'])
            attempt.refresh_from_db()
            self.assertGreater(attempt.expires_at, expires_before_resume)

        # The fourth combined violation automatically submits the attempt.
        res4 = self.client.post(
            reverse('examinations:monitoring_event', args=[attempt.id]),
            data=json.dumps({'event_type': 'fullscreen_exited', 'details': 'Violation 4'}),
            content_type='application/json',
        )
        self.assertEqual(res4.status_code, 200)
        data4 = res4.json()
        self.assertTrue(data4['terminated'])
        self.assertEqual(data4['violation_count'], 4)
        self.assertEqual(data4['redirect_url'], reverse('examinations:exam_result', args=[attempt.id]))

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, ExamAttempt.Status.TERMINATED)
        self.assertFalse(attempt.passed)
        self.assertTrue(
            attempt.monitoring_events.filter(event_type=CameraMonitoringEvent.EventType.EXAM_TERMINATED).exists()
        )

    def test_private_assignment_upload_history_and_protected_downloads(self):
        assignment = Assignment.objects.filter(course__code='AI-301').first()
        self.client.force_login(self.student)
        upload = SimpleUploadedFile('solution.txt', b'Gradient descent convergence analysis.', content_type='text/plain')
        self.client.post(reverse('assessments:assignment_detail', args=[assignment.id]), {
            'submission_text': 'Attached full convergence report.',
            'student_comment': 'Initial submission',
            'file': upload,
        })
        sub = AssignmentSubmission.objects.get(assignment=assignment, student=self.student)
        self.assertTrue(bool(sub.file))
        self.assertEqual(sub.history.count(), 1)

        # Owner student can download protected submission file
        dl_owner = self.client.get(reverse('assessments:submission_file_download', args=[sub.id]))
        self.assertEqual(dl_owner.status_code, 200)
        dl_owner.close()

        # Another student cannot download it
        maya = CustomUser.objects.get(username='student_maya')
        self.client.force_login(maya)
        self.assertEqual(self.client.get(reverse('assessments:submission_file_download', args=[sub.id])).status_code, 403)

        # Teacher can download & return assignment for correction
        self.client.force_login(self.teacher)
        dl_teacher = self.client.get(reverse('assessments:submission_file_download', args=[sub.id]))
        self.assertEqual(dl_teacher.status_code, 200)
        dl_teacher.close()

        self.client.post(reverse('assessments:assignment_evaluate', args=[assignment.id]), {
            'submission_id': sub.id,
            'status': AssignmentSubmission.Status.RESUBMIT,
            'feedback': 'Please add the 0.5 learning rate divergence plot.',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.status, AssignmentSubmission.Status.RESUBMIT)

    def test_doubts_live_sessions_messaging_analytics_and_payments(self):
        course = Course.objects.get(code='AI-301')
        self.client.force_login(self.student)

        # Create a separate doubt
        self.client.post(reverse('doubts:doubt_create'), {
            'course': course.id,
            'topic': 'Overfitting',
            'title': 'How does L2 lambda affect bias?',
            'description': 'Does increasing lambda always increase bias?',
        })
        doubt = Doubt.objects.get(title='How does L2 lambda affect bias?')

        # Teacher replies & student resolves
        self.client.force_login(self.teacher)
        self.client.post(reverse('doubts:doubt_detail', args=[doubt.id]), {
            'action': 'reply',
            'message': 'Yes, higher L2 penalty shrinks weights, reducing variance and slightly increasing bias.',
        })
        doubt.refresh_from_db()
        self.assertEqual(doubt.status, Doubt.Status.ANSWERED)

        self.client.force_login(self.student)
        self.client.post(reverse('doubts:doubt_detail', args=[doubt.id]), {'action': 'resolve'})
        doubt.refresh_from_db()
        self.assertEqual(doubt.status, Doubt.Status.RESOLVED)

        # Live doubt session scheduling, registration, and joining
        self.client.force_login(self.teacher)
        local_now = timezone.localtime(timezone.now())
        self.client.post(reverse('doubts:live_session_create'), {
            'course': course.id,
            'title': 'Live Exam Prep Session',
            'topic': 'Bias-Variance Tradeoff',
            'description': 'Q&A before exam',
            'scheduled_at': local_now.strftime('%Y-%m-%dT%H:%M'),
            'duration_minutes': 30,
        })
        session = LiveDoubtSession.objects.get(title='Live Exam Prep Session')

        self.client.force_login(self.student)
        self.client.post(reverse('doubts:live_session_detail', args=[session.id]), {
            'action': 'register',
            'pre_session_question': 'Can we review ridge vs lasso?',
        })
        self.assertTrue(LiveSessionRegistration.objects.filter(session=session, student=self.student).exists())
        self.client.post(reverse('doubts:live_session_join', args=[session.id]))
        reg = LiveSessionRegistration.objects.get(session=session, student=self.student)
        self.assertIsNotNone(reg.joined_at)

        # Direct messaging (separate from doubts) & RBAC check
        self.client.post(reverse('messaging:inbox'), {
            'action': 'new_conversation',
            'recipient': self.teacher.id,
            'course': course.id,
            'subject': 'Office Hours Request',
            'body': 'May I meet after Thursday lecture?',
        })
        conv = Conversation.objects.get(subject='Office Hours Request')
        maya = CustomUser.objects.get(username='student_maya')
        self.client.force_login(maya)
        self.assertEqual(self.client.get(reverse('messaging:conversation', args=[conv.id])).status_code, 403)

        # Analytics with course filter + Attendance calendar + Payments receipt isolation
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('analytics:home'), {'course': course.id}).status_code, 200)
        self.assertEqual(self.client.get(reverse('attendance:home')).status_code, 200)
        self.assertEqual(self.client.get(reverse('payments:home')).status_code, 200)

        tx = PaymentTransaction.objects.filter(student=self.student).first()
        self.assertEqual(self.client.get(reverse('payments:receipt', args=[tx.id])).status_code, 200)
        self.client.force_login(maya)
        self.assertEqual(self.client.get(reverse('payments:receipt', args=[tx.id])).status_code, 403)
