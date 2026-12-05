from django.urls import path
from payments import views

app_name = 'payments'

urlpatterns = [
    path('', views.payment_dashboard_view, name='home'),
    path('<int:tx_id>/mark-paid/', views.mark_transaction_paid_view, name='mark_paid'),
    path('receipt/<int:tx_id>/', views.payment_receipt_view, name='receipt'),
]
