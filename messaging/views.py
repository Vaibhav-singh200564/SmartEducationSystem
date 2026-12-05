"""Views for general student-teacher messaging."""

import os
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from core.models import log_activity
from messaging.forms import DirectMessageForm, NewConversationForm
from messaging.models import Conversation, DirectMessage
from notifications.models import Notification


def _get_user_conversations(user, search_query=''):
    if user.is_student:
        qs = Conversation.objects.filter(student=user)
    elif user.is_teacher:
        qs = Conversation.objects.filter(teacher=user)
    else:
        qs = Conversation.objects.filter(Q(student=user) | Q(teacher=user))

    qs = qs.select_related('student', 'teacher', 'course').annotate(
        unread_count=Count('messages', filter=Q(messages__is_read=False) & ~Q(messages__sender=user))
    )
    if search_query:
        qs = qs.filter(
            Q(subject__icontains=search_query)
            | Q(student__first_name__icontains=search_query)
            | Q(student__last_name__icontains=search_query)
            | Q(teacher__first_name__icontains=search_query)
            | Q(teacher__last_name__icontains=search_query)
            | Q(messages__body__icontains=search_query)
        ).distinct()
    return qs


@login_required
def inbox_view(request, conversation_id=None):
    if request.user.is_teacher and not request.user.is_approved_teacher:
        return redirect('accounts:teacher_pending')

    query = request.GET.get('q', '').strip()
    conversations = list(_get_user_conversations(request.user, search_query=query))

    active_conversation = None
    thread_messages = []
    reply_form = DirectMessageForm()
    new_form = NewConversationForm(user=request.user)

    if conversation_id is not None:
        active_conversation = get_object_or_404(
            Conversation.objects.select_related('student', 'teacher', 'course'),
            pk=conversation_id,
        )
        if request.user not in (active_conversation.student, active_conversation.teacher) and not request.user.is_admin_role:
            raise PermissionDenied('You do not have access to this conversation.')
        # Mark incoming messages as read
        active_conversation.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
        thread_messages = active_conversation.messages.select_related('sender').all()

    if request.method == 'POST':
        action = request.POST.get('action', 'reply')
        if action == 'new_conversation':
            new_form = NewConversationForm(request.POST, request.FILES, user=request.user)
            if new_form.is_valid():
                recipient = new_form.cleaned_data['recipient']
                course = new_form.cleaned_data.get('course')
                subject = new_form.cleaned_data['subject'].strip()
                body = new_form.cleaned_data['body'].strip()
                attachment = new_form.cleaned_data.get('attachment')

                student_user = request.user if request.user.is_student else recipient
                teacher_user = recipient if request.user.is_student else request.user

                conv = Conversation.objects.create(
                    student=student_user,
                    teacher=teacher_user,
                    course=course,
                    subject=subject,
                )
                DirectMessage.objects.create(
                    conversation=conv,
                    sender=request.user,
                    body=body,
                    attachment=attachment,
                )
                Notification.objects.create(
                    recipient=recipient,
                    title=f'New Message: {subject}',
                    message=f'{request.user.display_name}: {body[:100]}',
                    notification_type=Notification.NotificationType.MESSAGE,
                    link=f'/messages/{conv.id}/',
                )
                log_activity(request.user, 'Started conversation', category='messaging', target=subject)
                messages.success(request, 'Message sent.')
                return redirect('messaging:conversation', conversation_id=conv.id)
        elif action == 'reply' and active_conversation is not None:
            reply_form = DirectMessageForm(request.POST, request.FILES)
            if reply_form.is_valid():
                msg = reply_form.save(commit=False)
                msg.conversation = active_conversation
                msg.sender = request.user
                msg.save()
                active_conversation.save(update_fields=['updated_at'])

                recipient = active_conversation.teacher if request.user == active_conversation.student else active_conversation.student
                Notification.objects.create(
                    recipient=recipient,
                    title=f'New Reply: {active_conversation.subject}',
                    message=f'{request.user.display_name}: {msg.body[:100]}',
                    notification_type=Notification.NotificationType.MESSAGE,
                    link=f'/messages/{active_conversation.id}/',
                )
                return redirect('messaging:conversation', conversation_id=active_conversation.id)

    return render(
        request,
        'messaging/inbox.html',
        {
            'conversations': conversations,
            'active_conversation': active_conversation,
            'thread_messages': thread_messages,
            'reply_form': reply_form,
            'new_form': new_form,
            'search_query': query,
            'compose_mode': request.GET.get('compose') == '1' or (active_conversation is None and not conversations),
        },
    )


@login_required
def message_attachment_download_view(request, message_id):
    msg = get_object_or_404(
        DirectMessage.objects.select_related('conversation'),
        pk=message_id,
    )
    conv = msg.conversation
    if request.user not in (conv.student, conv.teacher) and not request.user.is_admin_role:
        raise PermissionDenied('Access denied.')
    if not msg.attachment:
        raise Http404('No attachment found.')
    return FileResponse(msg.attachment.open('rb'), as_attachment=True, filename=os.path.basename(msg.attachment.name))
