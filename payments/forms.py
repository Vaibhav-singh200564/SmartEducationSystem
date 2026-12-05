"""Forms for admin fee invoice / verified institutional payment recording."""

from django import forms
from accounts.forms import StyledFormMixin
from accounts.models import CustomUser
from courses.models import Course
from payments.models import PaymentTransaction


class AdminPaymentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = PaymentTransaction
        fields = ('student', 'course', 'amount', 'currency', 'status', 'payment_method', 'gateway_reference', 'notes')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['student'].queryset = CustomUser.objects.filter(role=CustomUser.Role.STUDENT).order_by('first_name')
        self.fields['course'].queryset = Course.objects.all().order_by('title')
        self._apply_widget_styles()
