"""Management command to populate realistic demo data for EduPulse AI."""

from datetime import timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import CustomUser, StudentProfile, TeacherProfile
from ai_assistant.models import AIChatMessage, AIChatSession
from analytics.services import refresh_student_recommendations
from assessments.models import Assignment, AssignmentSubmission, Question, Quiz, QuizAttempt
from attendance.models import Attendance, AttendanceSession
from core.models import log_activity
from courses.models import Category, Course, CourseBookmark, CourseModule, Enrollment, Lesson, StudyMaterial
from doubts.models import Doubt, DoubtReply, LiveDoubtSession
from examinations.models import Exam, ExamQuestion
from messaging.models import Conversation, DirectMessage
from notifications.models import Announcement, ContentReport, Notification
from payments.models import PaymentTransaction


class Command(BaseCommand):
    help = 'Seed realistic demo users, courses, quizzes, assignments, attendance, and AI sessions.'

    def handle(self, *args, **options):
        self.stdout.write('Seeding EduPulse AI demo data...')

        # 1. Users
        admin_user, _ = CustomUser.objects.get_or_create(
            username='admin_demo',
            defaults={
                'email': 'admin@edupulse.ai',
                'first_name': 'Sophia',
                'last_name': 'Lin',
                'role': CustomUser.Role.ADMIN,
                'is_staff': True,
                'is_superuser': True,
            },
        )
        admin_user.set_password('DemoPass123!')
        admin_user.save()

        teacher_user, _ = CustomUser.objects.get_or_create(
            username='teacher_demo',
            defaults={
                'email': 'elena.vance@edupulse.ai',
                'first_name': 'Elena',
                'last_name': 'Vance',
                'role': CustomUser.Role.TEACHER,
                'bio': 'Associate Professor of Machine Learning & Software Systems.',
            },
        )
        teacher_user.set_password('DemoPass123!')
        teacher_user.save()
        t_prof, _ = TeacherProfile.objects.get_or_create(user=teacher_user)
        t_prof.department = 'Computer Science & AI'
        t_prof.qualification = 'Ph.D. in Machine Learning'
        t_prof.specialization = 'Deep Learning, Python & Distributed Systems'
        t_prof.experience_years = 8
        t_prof.approve(admin_user)

        pending_teacher, _ = CustomUser.objects.get_or_create(
            username='teacher_pending',
            defaults={
                'email': 'marcus.reed@edupulse.ai',
                'first_name': 'Marcus',
                'last_name': 'Reed',
                'role': CustomUser.Role.TEACHER,
            },
        )
        pending_teacher.set_password('DemoPass123!')
        pending_teacher.save()
        pt_prof, _ = TeacherProfile.objects.get_or_create(user=pending_teacher)
        pt_prof.department = 'Data Engineering'
        pt_prof.qualification = 'M.S. Data Science'
        pt_prof.approval_status = TeacherProfile.ApprovalStatus.PENDING
        pt_prof.save()

        student_user, _ = CustomUser.objects.get_or_create(
            username='student_demo',
            defaults={
                'email': 'aarav.sharma@edupulse.ai',
                'first_name': 'Aarav',
                'last_name': 'Sharma',
                'role': CustomUser.Role.STUDENT,
                'bio': 'B.Tech CS student exploring full-stack engineering and applied AI.',
            },
        )
        student_user.set_password('DemoPass123!')
        student_user.save()
        sp1, _ = StudentProfile.objects.get_or_create(user=student_user)
        sp1.program = 'B.Tech Computer Science'
        sp1.interests = 'Python, Machine Learning, Django, Algorithms'
        sp1.save()

        student_two, _ = CustomUser.objects.get_or_create(
            username='student_maya',
            defaults={
                'email': 'maya.patel@edupulse.ai',
                'first_name': 'Maya',
                'last_name': 'Patel',
                'role': CustomUser.Role.STUDENT,
            },
        )
        student_two.set_password('DemoPass123!')
        student_two.save()
        sp2, _ = StudentProfile.objects.get_or_create(user=student_two)
        sp2.program = 'B.Sc Data Science'
        sp2.interests = 'Neural Networks, SQL, Analytics'
        sp2.save()

        # 2. Categories
        cat_ai, _ = Category.objects.get_or_create(
            name='Artificial Intelligence & ML',
            defaults={'description': 'Machine learning, neural networks, and applied generative AI.'},
        )
        cat_web, _ = Category.objects.get_or_create(
            name='Full-Stack Web Engineering',
            defaults={'description': 'Modern backend APIs, Django architecture, and responsive UI.'},
        )
        cat_dsa, _ = Category.objects.get_or_create(
            name='Data Structures & Algorithms',
            defaults={'description': 'Problem solving, algorithmic complexity, and graph algorithms.'},
        )
        cat_db, _ = Category.objects.get_or_create(
            name='Database & Cloud Systems',
            defaults={'description': 'Relational modeling, query optimization, and scalable systems.'},
        )

        # 3. Courses + Lessons + Materials
        courses_spec = [
            {
                'title': 'Applied Machine Learning with Python',
                'code': 'AI-301',
                'category': cat_ai,
                'level': Course.Level.INTERMEDIATE,
                'duration_hours': 18,
                'is_featured': True,
                'topics_tags': 'Supervised Learning, Gradient Descent, Overfitting, Neural Networks',
                'description': 'Master supervised and unsupervised learning algorithms from linear regression to gradient boosting and neural networks with hands-on evaluation workflows.',
                'lessons': [
                    ('Foundations of Supervised Learning', 22, 'Supervised Learning', 'https://www.youtube.com/watch?v=ukzFI9rgwfU', 'Supervised learning maps labeled input features X to target outputs Y by minimizing prediction loss.'),
                    ('Gradient Descent & Optimization', 28, 'Gradient Descent', 'https://www.youtube.com/watch?v=IHZwWFHWa-w', 'Gradient descent iteratively updates weights in the opposite direction of the loss gradient using a learning rate alpha.'),
                    ('Bias-Variance Tradeoff & Regularization', 24, 'Overfitting', '', 'High variance causes overfitting on training data. L1/L2 regularization and cross-validation improve generalization.'),
                ],
            },
            {
                'title': 'Full-Stack Django & REST API Mastery',
                'code': 'WEB-204',
                'category': cat_web,
                'level': Course.Level.INTERMEDIATE,
                'duration_hours': 16,
                'is_featured': True,
                'topics_tags': 'Django ORM, REST APIs, Authentication, Security',
                'description': 'Design production-grade web applications using Django ORM, role-based permissions, Django REST Framework, and responsive templates.',
                'lessons': [
                    ('Django MVT Architecture & Models', 20, 'Django ORM', 'https://www.youtube.com/watch?v=F5mRW0jo-U4', 'Models define database schema and business rules while views coordinate queries and templates render HTML.'),
                    ('Building Secure REST APIs with DRF', 26, 'REST APIs', '', 'Serializers validate JSON payloads and permission classes enforce authenticated role access.'),
                    ('Authentication & CSRF Protection', 18, 'Security', '', 'Django hashes passwords with PBKDF2 and verifies CSRF tokens on every state-changing POST request.'),
                ],
            },
            {
                'title': 'Algorithms & Complexity Analysis',
                'code': 'CS-201',
                'category': cat_dsa,
                'level': Course.Level.BEGINNER,
                'duration_hours': 14,
                'is_featured': True,
                'topics_tags': 'Big-O Notation, Binary Search, Trees, Dynamic Programming',
                'description': 'Develop algorithmic intuition through asymptotic analysis, recursion, divide-and-conquer, and dynamic programming.',
                'lessons': [
                    ('Asymptotic Notation & Time Complexity', 25, 'Big-O Notation', '', 'Big-O notation expresses worst-case growth rate as input size n approaches infinity.'),
                    ('Binary Search & Divide and Conquer', 20, 'Binary Search', '', 'Binary search halves a sorted array each step, achieving O(log n) lookup time.'),
                ],
            },
            {
                'title': 'Relational Databases & SQL Tuning',
                'code': 'DB-210',
                'category': cat_db,
                'level': Course.Level.BEGINNER,
                'duration_hours': 12,
                'is_featured': False,
                'topics_tags': 'Normalization, SQL Joins, Indexing, PostgreSQL',
                'description': 'Learn schema normalization, ACID transactions, B-tree indexing, and SQL performance diagnostics compatible with SQLite and PostgreSQL.',
                'lessons': [
                    ('Normalization & Foreign Key Design', 22, 'Normalization', '', 'Third Normal Form removes transitive dependencies to prevent update anomalies.'),
                    ('Indexes & Query Execution Plans', 25, 'Indexing', '', 'B-tree indexes accelerate WHERE and JOIN predicates at a modest write overhead.'),
                ],
            },
        ]

        created_courses = []
        for spec in courses_spec:
            course, _ = Course.objects.get_or_create(
                title=spec['title'],
                defaults={
                    'code': spec['code'],
                    'category': spec['category'],
                    'teacher': teacher_user,
                    'level': spec['level'],
                    'duration_hours': spec['duration_hours'],
                    'is_featured': spec['is_featured'],
                    'topics_tags': spec['topics_tags'],
                    'description': spec['description'],
                    'is_published': True,
                },
            )
            created_courses.append(course)

            if course.lessons.count() == 0:
                for idx, (l_title, dur, tag, video, content) in enumerate(spec['lessons'], start=1):
                    lesson = Lesson.objects.create(
                        course=course,
                        title=l_title,
                        order=idx,
                        duration_minutes=dur,
                        topic_tag=tag,
                        video_url=video,
                        content=content,
                    )
                    if idx == 1:
                        StudyMaterial.objects.create(
                            course=course,
                            lesson=lesson,
                            title=f'{l_title} — Study Summary',
                            material_type=StudyMaterial.MaterialType.NOTES,
                            content_text=f'{content} Key concept: {tag}. Practice evaluating real examples.',
                            uploaded_by=teacher_user,
                        )

        c_ml, c_web, c_dsa, c_db = created_courses
        if c_ml.fee_amount == 0:
            c_ml.fee_amount = Decimal('1499.00')
            c_ml.save(update_fields=['fee_amount'])
        if c_web.fee_amount == 0:
            c_web.fee_amount = Decimal('1299.00')
            c_web.save(update_fields=['fee_amount'])

        for course in created_courses:
            if not course.modules.exists():
                mod = CourseModule.objects.create(
                    course=course,
                    title='Core Foundations',
                    order=1,
                    description=f'Essential foundations and practical concepts for {course.title}.',
                )
                course.lessons.filter(module__isnull=True).update(module=mod)

        CourseBookmark.objects.get_or_create(student=student_user, course=c_db)

        # 4. Enrollments & Progress
        enr_ml, _ = Enrollment.objects.get_or_create(student=student_user, course=c_ml)
        if enr_ml.completed_lessons.count() == 0:
            enr_ml.completed_lessons.add(*list(c_ml.lessons.all()[:2]))
            enr_ml.recalculate_progress()

        enr_web, _ = Enrollment.objects.get_or_create(student=student_user, course=c_web)
        if enr_web.completed_lessons.count() == 0:
            enr_web.completed_lessons.add(*list(c_web.lessons.all()))
            enr_web.recalculate_progress()

        enr_dsa, _ = Enrollment.objects.get_or_create(student=student_user, course=c_dsa)
        if enr_dsa.completed_lessons.count() == 0:
            first_dsa = c_dsa.lessons.first()
            if first_dsa:
                enr_dsa.completed_lessons.add(first_dsa)
                enr_dsa.recalculate_progress()

        Enrollment.objects.get_or_create(student=student_two, course=c_ml)
        Enrollment.objects.get_or_create(student=student_two, course=c_web)

        # 5. Quizzes & Automated Attempts
        quiz_ml, created_q = Quiz.objects.get_or_create(
            course=c_ml,
            title='Machine Learning Core Concepts Quiz',
            defaults={
                'description': 'Assess understanding of supervised learning, optimization, and generalization.',
                'created_by': teacher_user,
                'time_limit_minutes': 15,
                'passing_score': 60,
                'is_published': True,
            },
        )
        if created_q:
            q1 = Question.objects.create(
                quiz=quiz_ml, order=1, topic_tag='Gradient Descent',
                prompt='What happens if the learning rate in gradient descent is set far too high?',
                option_a='The loss may overshoot the minimum and diverge',
                option_b='Training always converges in one iteration',
                option_c='The model automatically removes all noise',
                option_d='Regularization becomes unnecessary',
                correct_option='A',
                explanation='An overly large step size causes updates to jump past the minimum and oscillate or diverge.',
            )
            q2 = Question.objects.create(
                quiz=quiz_ml, order=2, topic_tag='Overfitting',
                prompt='Which symptom indicates that a machine learning model is overfitting?',
                option_a='High training accuracy but poor validation accuracy',
                option_b='Low accuracy on both training and test sets',
                option_c='Fast inference speed on unseen data',
                option_d='Zero weights across all features',
                correct_option='A',
                explanation='Overfitting occurs when a model memorizes training noise and fails to generalize to validation data.',
            )
            q3 = Question.objects.create(
                quiz=quiz_ml, order=3, topic_tag='Supervised Learning',
                prompt='Which task is a classic example of supervised classification?',
                option_a='Predicting whether an email is spam or not spam using labeled examples',
                option_b='Grouping unlabeled customer records into clusters',
                option_c='Reducing 100 features into 2 principal components',
                option_d='Generating random noise vectors',
                correct_option='A',
                explanation='Classification predicts discrete categories from labeled training examples.',
            )
            if not QuizAttempt.objects.filter(quiz=quiz_ml, student=student_user).exists():
                QuizAttempt.objects.create(
                    quiz=quiz_ml,
                    student=student_user,
                    score=Decimal('2.00'),
                    total_points=3,
                    percentage=Decimal('66.67'),
                    passed=True,
                    answers={
                        str(q1.id): {'selected': 'B', 'correct': 'A', 'is_correct': False, 'topic_tag': 'Gradient Descent', 'points': 0},
                        str(q2.id): {'selected': 'A', 'correct': 'A', 'is_correct': True, 'topic_tag': 'Overfitting', 'points': 1},
                        str(q3.id): {'selected': 'A', 'correct': 'A', 'is_correct': True, 'topic_tag': 'Supervised Learning', 'points': 1},
                    },
                )

        quiz_web, created_qw = Quiz.objects.get_or_create(
            course=c_web,
            title='Django Architecture & Security Check',
            defaults={
                'description': 'Verify mastery of Django models, REST serializers, and CSRF security.',
                'created_by': teacher_user,
                'time_limit_minutes': 15,
                'passing_score': 60,
                'is_published': True,
            },
        )
        if created_qw:
            qw1 = Question.objects.create(
                quiz=quiz_web, order=1, topic_tag='Django ORM',
                prompt='Which QuerySet method efficiently fetches related ForeignKey objects in the same SQL query?',
                option_a='select_related()',
                option_b='only_raw()',
                option_c='sleep_query()',
                option_d='ignore_fk()',
                correct_option='A',
                explanation='select_related() performs an SQL JOIN to fetch single-valued relationships and prevent N+1 queries.',
            )
            qw2 = Question.objects.create(
                quiz=quiz_web, order=2, topic_tag='Security',
                prompt='Why does Django require {% csrf_token %} inside HTML POST forms?',
                option_a='To protect users against Cross-Site Request Forgery attacks',
                option_b='To compress CSS stylesheets',
                option_c='To bypass user login checks',
                option_d='To store passwords in plain text',
                correct_option='A',
                explanation='CSRF tokens ensure state-changing requests originate from your trusted site rather than a third-party form.',
            )
            if not QuizAttempt.objects.filter(quiz=quiz_web, student=student_user).exists():
                QuizAttempt.objects.create(
                    quiz=quiz_web,
                    student=student_user,
                    score=Decimal('2.00'),
                    total_points=2,
                    percentage=Decimal('100.00'),
                    passed=True,
                    answers={
                        str(qw1.id): {'selected': 'A', 'correct': 'A', 'is_correct': True, 'topic_tag': 'Django ORM', 'points': 1},
                        str(qw2.id): {'selected': 'A', 'correct': 'A', 'is_correct': True, 'topic_tag': 'Security', 'points': 1},
                    },
                )

        # 6. Assignments & Submissions
        assign_ml, _ = Assignment.objects.get_or_create(
            course=c_ml,
            title='Gradient Descent Experiment Report',
            defaults={
                'description': 'Compare convergence behavior across learning rates 0.001, 0.05, and 0.5 on linear regression.',
                'instructions': 'Include loss curves and a short reflection on divergence.',
                'created_by': teacher_user,
                'due_date': timezone.now() + timedelta(days=5),
                'max_marks': 100,
                'is_published': True,
            },
        )
        assign_web, _ = Assignment.objects.get_or_create(
            course=c_web,
            title='Build a Role-Protected REST Endpoint',
            defaults={
                'description': 'Implement a Django REST Framework view with custom role permission checks.',
                'instructions': 'Submit your code summary or attach a zipped module.',
                'created_by': teacher_user,
                'due_date': timezone.now() + timedelta(days=3),
                'max_marks': 50,
                'is_published': True,
            },
        )
        AssignmentSubmission.objects.get_or_create(
            assignment=assign_web,
            student=student_two,
            defaults={
                'submission_text': 'Implemented IsApprovedTeacher permission class and verified 403 response for student accounts.',
                'status': AssignmentSubmission.Status.SUBMITTED,
            },
        )

        # 7. Attendance Records
        today = timezone.localdate()
        for offset, st in [(4, Attendance.Status.PRESENT), (3, Attendance.Status.PRESENT), (2, Attendance.Status.LATE), (1, Attendance.Status.PRESENT)]:
            Attendance.objects.get_or_create(
                course=c_ml,
                student=student_user,
                date=today - timedelta(days=offset),
                defaults={'status': st, 'marked_by': teacher_user},
            )
            Attendance.objects.get_or_create(
                course=c_ml,
                student=student_two,
                date=today - timedelta(days=offset),
                defaults={'status': Attendance.Status.PRESENT, 'marked_by': teacher_user},
            )
        Attendance.objects.get_or_create(
            course=c_web,
            student=student_user,
            date=today - timedelta(days=1),
            defaults={'status': Attendance.Status.PRESENT, 'marked_by': teacher_user},
        )

        # 8. Announcements, Notifications, Reports, AI Session & Recommendations
        Announcement.objects.get_or_create(
            title='Welcome to the Fall 2026 Smart Learning Term',
            defaults={
                'content': 'Explore the AI Study Assistant on your sidebar for instant step-by-step concept breakdowns and practice examples.',
                'author': admin_user,
                'audience': Announcement.Audience.ALL,
                'priority': Announcement.Priority.IMPORTANT,
                'is_pinned': True,
            },
        )
        Announcement.objects.get_or_create(
            title='ML Lab Office Hours & Quiz Window',
            defaults={
                'content': 'Review the Gradient Descent notes before Friday. Reach out via AI Tutor or office hours if you need extra examples.',
                'course': c_ml,
                'author': teacher_user,
                'audience': Announcement.Audience.COURSE,
                'priority': Announcement.Priority.NORMAL,
            },
        )

        if not Notification.objects.filter(recipient=student_user).exists():
            Notification.objects.create(
                recipient=student_user,
                title='Welcome to EduPulse AI',
                message='Your personalized learning path and analytics are live.',
                notification_type=Notification.NotificationType.SYSTEM,
                link='/dashboard/student/',
            )

        ContentReport.objects.get_or_create(
            reporter=student_two,
            course=c_dsa,
            subject='Typo check in Lesson 1 slide notes',
            defaults={'reason': 'Minor formatting typo in Big-O table example.'},
        )

        if not AIChatSession.objects.filter(user=student_user).exists():
            sess = AIChatSession.objects.create(
                user=student_user,
                course=c_ml,
                title='Understanding Gradient Descent',
                subject=c_ml.title,
            )
            AIChatMessage.objects.create(
                session=sess,
                sender=AIChatMessage.Sender.USER,
                mode='explain',
                content='Can you explain why learning rate matters in Gradient Descent?',
            )
            AIChatMessage.objects.create(
                session=sess,
                sender=AIChatMessage.Sender.ASSISTANT,
                mode='explain',
                content='Think of walking down a foggy valley to find the lowest point. The **learning rate** is your step size:\n- Too small: you take tiny steps and take forever to reach the bottom.\n- Too large: you leap right across the valley and miss the minimum completely!',
                used_fallback=True,
            )

        refresh_student_recommendations(student_user)

        # 9. Online Examination with Camera Monitoring
        exam_ml, created_ex = Exam.objects.get_or_create(
            course=c_ml,
            title='Applied Machine Learning Mid-Term Examination',
            defaults={
                'description': 'Proctored examination covering supervised learning, gradient descent, and regularization.',
                'created_by': teacher_user,
                'duration_minutes': 25,
                'passing_score': 60,
                'max_attempts': 2,
                'require_camera': True,
                'require_fullscreen': True,
                'show_results_immediately': True,
                'allow_answer_review': True,
                'is_published': True,
            },
        )
        if created_ex:
            ExamQuestion.objects.create(
                exam=exam_ml, order=1, topic_tag='Gradient Descent', marks=2,
                prompt='In gradient descent, in which direction are model weights updated relative to the loss gradient?',
                option_a='In the opposite direction of the gradient',
                option_b='In the same direction as the gradient',
                option_c='At a 90-degree angle to the gradient',
                option_d='Weights remain constant',
                correct_option='A',
                explanation='Subtracting a fraction of the gradient moves parameters downhill toward lower loss.',
            )
            ExamQuestion.objects.create(
                exam=exam_ml, order=2, topic_tag='Overfitting', marks=2,
                prompt='Which technique penalizes large weights to reduce overfitting?',
                option_a='L2 Regularization (Ridge)',
                option_b='Removing validation data',
                option_c='Increasing model depth infinitely',
                option_d='Setting learning rate to zero',
                correct_option='A',
                explanation='L2 regularization adds a squared weight penalty to discourage overly complex models.',
            )

        # 10. Separate Doubt Sessions & Live Doubt Session
        doubt_ml, created_d = Doubt.objects.get_or_create(
            student=student_user,
            course=c_ml,
            title='Choosing Learning Rate vs Momentum in Practice',
            defaults={
                'topic': 'Gradient Descent',
                'description': 'When training with mini-batch SGD, how should I tell if oscillations come from too high a learning rate or noisy batches?',
                'status': Doubt.Status.ANSWERED,
            },
        )
        if created_d:
            DoubtReply.objects.create(
                doubt=doubt_ml,
                author=teacher_user,
                message='Great question! If loss spikes upward consistently across epochs, reduce the learning rate by 5x. If it fluctuates around a downward trend, mini-batch noise is normal.',
            )

        LiveDoubtSession.objects.get_or_create(
            course=c_ml,
            teacher=teacher_user,
            title='Pre-Midterm Doubt Clearing Clinic',
            defaults={
                'topic': 'Optimization & Generalization Q&A',
                'description': 'Live interactive walkthrough of gradient descent curves and bias-variance tradeoffs.',
                'scheduled_at': timezone.now() + timedelta(days=1),
                'duration_minutes': 45,
                'status': LiveDoubtSession.Status.SCHEDULED,
            },
        )

        # 11. Direct Messaging Thread
        conv, created_c = Conversation.objects.get_or_create(
            student=student_user,
            teacher=teacher_user,
            course=c_ml,
            subject='Lab Report Formatting Question',
        )
        if created_c:
            DirectMessage.objects.create(
                conversation=conv,
                sender=student_user,
                body='Hello Prof. Vance, should we export our loss plots as PNG or PDF inside the zip submission?',
            )
            DirectMessage.objects.create(
                conversation=conv,
                sender=teacher_user,
                body='Either PNG or PDF inside your report document works great. Looking forward to reviewing it!',
            )

        # 12. Attendance Sessions & Payments
        for att in Attendance.objects.filter(session__isnull=True):
            sess, _ = AttendanceSession.objects.get_or_create(
                course=att.course,
                date=att.date,
                defaults={'topic': f'{att.course.title} Lecture', 'created_by': teacher_user},
            )
            att.session = sess
            att.save(update_fields=['session'])

        if not PaymentTransaction.objects.filter(student=student_user).exists():
            PaymentTransaction.objects.create(
                student=student_user,
                course=c_web,
                amount=Decimal('1299.00'),
                currency='INR',
                status=PaymentTransaction.Status.PAID,
                payment_method=PaymentTransaction.Method.INSTITUTIONAL,
                gateway_reference='INST-2026-001',
                notes='Verified term enrollment fee.',
            )
            PaymentTransaction.objects.create(
                student=student_user,
                course=c_ml,
                amount=Decimal('1499.00'),
                currency='INR',
                status=PaymentTransaction.Status.PENDING,
                payment_method=PaymentTransaction.Method.INSTITUTIONAL,
                notes='Term course fee invoice.',
            )

        log_activity(admin_user, 'Seeded initial platform demo dataset', category='system')

        self.stdout.write(self.style.SUCCESS('Demo data seeded successfully!'))
