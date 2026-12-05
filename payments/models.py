"""Course fee invoices, payment transactions, and receipt records (never stores card details)."""

import uuid
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from courses.models import Course


class PaymentTransaction(models.Model):
    """Records a course fee invoice or verified payment transaction."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Outstanding / Pending'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'
        REFUNDED = 'refunded', 'Refunded'

    class Method(models.TextChoices):
        INSTITUTIONAL = 'institutional', 'Institutional / Bank Transfer'
        SCHOLARSHIP = 'scholarship', 'Scholarship / Fee Waiver'
        GATEWAY = 'gateway', 'Configured Payment Gateway'

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='payment_transactions',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='payment_transactions',
    )
    amount = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=8, default='INR')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    payment_method = models.CharField(max_length=24, choices=Method.choices, default=Method.INSTITUTIONAL)
    gateway_reference = models.CharField(max_length=120, blank=True)
    receipt_number = models.CharField(max_length=40, unique=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.receipt_number:
            self.receipt_number = f'REC-{timezone.now().strftime("%Y%m%d")}-{uuid.uuid4().hex[:6].upper()}'
        if self.status == self.Status.PAID and not self.paid_at:
            self.paid_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.receipt_number} - {self.student.display_name} ({self.status})'
