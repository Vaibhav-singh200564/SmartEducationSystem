"""AI Study Assistant chat views and AJAX API endpoints."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ai_assistant.models import AIChatMessage, AIChatSession
from ai_assistant.services import ask_study_assistant
from core.models import log_activity
from courses.models import Course, Enrollment


@login_required
def ai_study_assistant_view(request, session_id=None):
    sessions = AIChatSession.objects.filter(user=request.user).select_related('course')[:15]
    active_session = None
    if session_id:
        active_session = get_object_or_404(AIChatSession, pk=session_id, user=request.user)
    elif sessions.exists():
        active_session = sessions.first()

    chat_messages = active_session.messages.all() if active_session else []

    if request.user.is_student:
        courses = Course.objects.filter(
            id__in=Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        )
    elif request.user.is_teacher:
        courses = Course.objects.filter(teacher=request.user)
    else:
        courses = Course.objects.filter(is_published=True)[:10]

    gemini_configured = bool(getattr(settings, 'GEMINI_API_KEY', '').strip())

    return render(
        request,
        'ai_assistant/study_assistant.html',
        {
            'sessions': sessions,
            'active_session': active_session,
            'chat_messages': chat_messages,
            'courses': courses,
            'gemini_configured': gemini_configured,
        },
    )


@login_required
@require_POST
def create_session_view(request):
    subject = request.POST.get('subject', 'General Studies').strip() or 'General Studies'
    course_id = request.POST.get('course_id')
    course = Course.objects.filter(pk=course_id).first() if course_id else None
    session = AIChatSession.objects.create(
        user=request.user,
        course=course,
        title=f'{subject} Study Session',
        subject=subject,
    )
    return redirect('ai_assistant:session', session_id=session.id)


@login_required
@require_POST
def delete_session_view(request, session_id):
    session = get_object_or_404(AIChatSession, pk=session_id, user=request.user)
    session.delete()
    return redirect('ai_assistant:home')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def ask_ai_api(request):
    question = str(request.data.get('question', '')).strip()
    if not question:
        return Response({'error': 'Please enter an academic question.'}, status=400)

    subject = str(request.data.get('subject', 'General Studies')).strip() or 'General Studies'
    mode = str(request.data.get('mode', 'general')).strip()
    session_id = request.data.get('session_id')
    course_id = request.data.get('course_id')

    course = Course.objects.filter(pk=course_id).first() if course_id else None
    if course and subject == 'General Studies':
        subject = course.title

    if session_id:
        session = AIChatSession.objects.filter(pk=session_id, user=request.user).first()
    else:
        session = None

    if session is None:
        title_snippet = question[:48] + ('...' if len(question) > 48 else '')
        session = AIChatSession.objects.create(
            user=request.user,
            course=course,
            title=title_snippet,
            subject=subject,
        )
    else:
        if course and session.course_id != course.id:
            session.course = course
        if subject:
            session.subject = subject
        session.save(update_fields=['course', 'subject', 'updated_at'])

    history = list(session.messages.order_by('created_at', 'id'))
    AIChatMessage.objects.create(
        session=session,
        sender=AIChatMessage.Sender.USER,
        mode=mode,
        content=question,
    )

    reply, used_fallback = ask_study_assistant(
        question=question,
        subject=subject,
        mode=mode,
        history=history,
    )

    ai_msg = AIChatMessage.objects.create(
        session=session,
        sender=AIChatMessage.Sender.ASSISTANT,
        mode=mode,
        content=reply,
        used_fallback=used_fallback,
    )

    log_activity(request.user, 'Asked AI Study Assistant', category='ai', target=subject)

    return Response({
        'session_id': session.id,
        'session_title': session.title,
        'message_id': ai_msg.id,
        'reply': reply,
        'used_fallback': used_fallback,
        'created_at': ai_msg.created_at.strftime('%I:%M %p'),
    })
