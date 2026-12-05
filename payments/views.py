"""Payment history, course fee overview, outstanding invoices, and receipts."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import admin_required
from core.models import log_activity
from courses.models import Course
from notifications.models import Notification
from payments.forms import AdminPaymentForm
from payments.models import PaymentTransaction


@login_required
def payment_dashboard_view(request):
    user = request.user
    gateway_configured = getattr(settings, 'PAYMENT_GATEWAY_CONFIGURED', False)

    if user.is_admin_role:
        form = AdminPaymentForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            tx = form.save()
            Notification.objects.create(
                recipient=tx.student,
                title=f'Payment Record: {tx.course.title}',
                message=f'{tx.currency} {tx.amount} — Status: {tx.get_status_display()} (Ref: {tx.receipt_number}).',
                notification_type=Notification.NotificationType.PAYMENT,
                link=f'/payments/receipt/{tx.id}/',
            )
            log_activity(request.user, 'Recorded payment transaction', category='payment', target=tx.receipt_number)
            messages.success(request, f'Recorded transaction {tx.receipt_number}.')
            return redirect('payments:home')

        transactions = PaymentTransaction.objects.select_related('student', 'course').all()
        total_collected = transactions.filter(status=PaymentTransaction.Status.PAID).aggregate(t=Sum('amount'))['t'] or 0
        total_outstanding = transactions.filter(status=PaymentTransaction.Status.PENDING).aggregate(t=Sum('amount'))['t'] or 0
        paid_courses = Course.objects.filter(is_published=True).order_by('-fee_amount', 'title')
        return render(
            request,
            'payments/payments_home.html',
            {
                'role_mode': 'admin',
                'form': form,
                'transactions': transactions,
                'total_collected': total_collected,
                'total_outstanding': total_outstanding,
                'paid_courses': paid_courses,
                'gateway_configured': gateway_configured,
            },
        )

    if user.is_teacher:
        taught_courses = Course.objects.filter(teacher=user)
        transactions = PaymentTransaction.objects.filter(course__in=taught_courses).select_related('student', 'course')
        return render(
            request,
            'payments/payments_home.html',
            {
                'role_mode': 'teacher',
                'transactions': transactions,
                'paid_courses': taught_courses,
                'gateway_configured': gateway_configured,
            },
        )

    # Student view
    transactions = PaymentTransaction.objects.filter(student=user).select_related('course')
    outstanding = transactions.filter(status=PaymentTransaction.Status.PENDING)
    total_paid = transactions.filter(status=PaymentTransaction.Status.PAID).aggregate(t=Sum('amount'))['t'] or 0
    total_due = outstanding.aggregate(t=Sum('amount'))['t'] or 0
    paid_courses = Course.objects.filter(is_published=True).order_by('-fee_amount', 'title')

    return render(
        request,
        'payments/payments_home.html',
        {
            'role_mode': 'student',
            'transactions': transactions,
            'outstanding': outstanding,
            'total_paid': total_paid,
            'total_due': total_due,
            'paid_courses': paid_courses,
            'gateway_configured': gateway_configured,
        },
    )


@admin_required
@require_POST
def mark_transaction_paid_view(request, tx_id):
    tx = get_object_or_404(PaymentTransaction, pk=tx_id)
    tx.status = PaymentTransaction.Status.PAID
    tx.paid_at = timezone.now()
    tx.save(update_fields=['status', 'paid_at'])
    Notification.objects.create(
        recipient=tx.student,
        title=f'Payment Confirmed: {tx.course.title}',
        message=f'Receipt {tx.receipt_number} ({tx.currency} {tx.amount}) is now marked Paid.',
        notification_type=Notification.NotificationType.PAYMENT,
        link=f'/payments/receipt/{tx.id}/',
    )
    messages.success(request, f'Marked {tx.receipt_number} as Paid.')
    return redirect('payments:home')


@login_required
def payment_receipt_view(request, tx_id):
    tx = get_object_or_404(
        PaymentTransaction.objects.select_related('student', 'course', 'course__teacher'),
        pk=tx_id,
    )
    if (
        tx.student_id != request.user.id
        and tx.course.teacher_id != request.user.id
        and not request.user.is_admin_role
    ):
        raise PermissionDenied('You do not have permission to view this receipt.')
    return render(request, 'payments/receipt.html', {'tx': tx})
