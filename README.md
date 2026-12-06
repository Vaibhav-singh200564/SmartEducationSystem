# EduPulse AI — Smart Education System & AI-Powered Learning Management Platform

EduPulse AI is a full-stack, responsive Smart Education System built with **Python**, **Django**, **Django REST Framework**, **Bootstrap 5**, **Chart.js**, and **Google Gemini API**. It connects **Students**, **Teachers**, and **Administrators** inside a modern SaaS-inspired workspace with personalized learning recommendations, AI tutoring, automated assessments, AI quiz generation, and smart attendance tracking.

---

## Key Features

### User Roles & Access Control
- **Student:** Personalized dashboard, course discovery & enrollment, video/notes learning workspace, automated MCQ quizzes with explanations, assignment submissions, attendance history, adaptive recommendations, and AI Study Assistant.
- **Teacher (Admin-approved):** Course & curriculum builder, PDF/notes/video material uploads, **AI Quiz Generator** with review & edit before publishing, manual quiz builder, assignment creation & grading, bulk attendance marking with CSV export, class performance charts, and course announcements.
- **Administrator:** Platform-wide analytics, student & teacher management, teacher approval & deactivation queue, category & course catalog governance, broadcast announcements, content report moderation, and activity audit logs.

### Smart AI & Analytics Capabilities
- **AI Study Assistant (`ai_assistant`):** Conversational academic tutor powered by Google Gemini (`google-genai` SDK) supporting simplified explanations, step-by-step reasoning, and real-world examples—with an automatic offline educational fallback when `GEMINI_API_KEY` is not set.
- **AI Quiz Generator (`assessments` + `ai_assistant`):** Generates 4-option multiple-choice questions with explanations from any topic or uploaded study notes, allowing teachers to edit or remove questions before publishing.
- **Personalized Learning Recommendations (`analytics`):** Evaluates quiz accuracy by topic, course completion progress, and student interests to suggest targeted materials, lessons, and courses.
- **Smart Performance Analytics (`analytics`):** Interactive Chart.js visualizations for quiz trends, topic accuracy, course completion, and platform-wide engagement.
- **Automated Assessment & Smart Attendance (`assessments`, `attendance`):** Instant MCQ scoring with answer explanations, historical attempt records, daily attendance tracking, percentage calculation, absence alerts, and CSV report export.

---

## Technology Stack

- **Backend:** Python 3.15+, Django 6.1+, Django REST Framework
- **Database:** SQLite (development default) — PostgreSQL-ready via environment variables
- **Frontend:** Django Templates, HTML5, CSS3, JavaScript (Fetch API / AJAX), Bootstrap 5.3, Bootstrap Icons, Chart.js 4
- **AI & Config:** `google-genai` (Google Gemini API), `python-dotenv`, `Pillow`

---

## Project Structure

```text
Django-projectCA3/
├── smart_edu/          # Project settings, URLs, WSGI/ASGI
├── accounts/           # CustomUser, StudentProfile, TeacherProfile, auth & RBAC
├── courses/            # Category, Course, Lesson, StudyMaterial, Enrollment
├── assessments/        # Quiz, Question, QuizAttempt, Assignment, AssignmentSubmission
├── attendance/         # Attendance tracking & CSV reporting
├── analytics/          # LearningRecommendation & analytics services/APIs
├── ai_assistant/       # Gemini Study Assistant & AI Quiz Generator services
├── notifications/      # Announcement, Notification, ContentReport
├── core/               # Landing page, role dashboards, ActivityLog, seed command, tests
├── templates/          # Responsive UI templates per app
├── static/             # Custom design system CSS & JS
├── requirements.txt
└── .env.example
```

---

## Installation & Setup

### 1. Create and Activate Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and customize as needed:
```bash
cp .env.example .env
```
Key variables in `.env`:
- `SECRET_KEY`: Django secret key
- `DEBUG`: `True` for development, `False` for production
- `ALLOWED_HOSTS`: Comma-separated hostnames; Render's `RENDER_EXTERNAL_HOSTNAME` is allowed automatically
- `GEMINI_API_KEY`: Your Google Gemini API key (leave blank to use the built-in Smart Offline Fallback)
- `GEMINI_MODEL`: Defaults to `gemini-2.5-flash`
- `DATABASE_ENGINE`: `sqlite` (default) or `postgresql` (with `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD`, `DATABASE_HOST`, `DATABASE_PORT`)

### 4. Run Database Migrations
```bash
python manage.py makemigrations
python manage.py migrate
```

### 5. Seed Demo Data
Populate sample categories, courses, lessons, quizzes, assignments, attendance records, and demo accounts:
```bash
python manage.py seed_demo_data
```

### 6. Run the Development Server
```bash
python manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.

---

## Demo Login Credentials

| Role | Username | Password | Notes |
| --- | --- | --- | --- |
| **Student** | `student_demo` | `DemoPass123!` | Pre-enrolled with quiz scores, attendance & AI chat |
| **Teacher (Approved)** | `teacher_demo` | `DemoPass123!` | Full course, AI quiz, grading & attendance access |
| **Teacher (Pending)** | `teacher_pending` | `DemoPass123!` | Demonstrates Admin Teacher Approval workflow |
| **Administrator** | `admin_demo` | `DemoPass123!` | Platform governance, approvals & analytics |

---

## Running Tests

```bash
python manage.py test -v 2
```
