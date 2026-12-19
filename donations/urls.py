from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = 'donations'

urlpatterns = [
    # Canonical grouped public pages
    path('get-involved/donate/', views.DonateView.as_view(), name='donate'),
    path('transparency/reports/', views.FinancialTransparencyView.as_view(), name='transparency'),

    # Legacy 301 permanent redirects (preserving query strings)
    path('donations/donate/', RedirectView.as_view(pattern_name='donations:donate', permanent=True, query_string=True)),
    path('donations/transparency/', RedirectView.as_view(pattern_name='donations:transparency', permanent=True, query_string=True)),

    # Payment APIs, webhooks, receipts, recurring & member donation management (paths unchanged)
    path('donations/paypal/orders/create/', views.PayPalCreateOrderView.as_view(), name='paypal_create_order'),
    path('donations/paypal/orders/capture/', views.PayPalCaptureOrderView.as_view(), name='paypal_capture_order'),
    path('donations/paypal/orders/cancel/', views.PayPalCancelOrderView.as_view(), name='paypal_cancel_order'),
    path('donations/paypal/subscriptions/create/', views.PayPalCreateSubscriptionView.as_view(), name='paypal_create_subscription'),
    path('donations/paypal/subscriptions/activate/', views.PayPalActivateSubscriptionView.as_view(), name='paypal_activate_subscription'),
    path('donations/my/', views.my_donations_view, name='my_donations'),
    path('donations/my/claim/', views.claim_my_donations_view, name='claim_my_donations'),
    path('donations/my/<int:donation_id>/receipt/pdf/', views.my_donation_receipt_pdf_view, name='my_donation_receipt_pdf'),
    path('donations/my/<int:donation_id>/resend-receipt/', views.my_donation_resend_receipt_view, name='my_donation_resend_receipt'),
    path('donations/my/statement/pdf/', views.my_annual_statement_pdf_view, name='my_annual_statement_pdf'),
    path('donations/my/statement/<int:year>/pdf/', views.my_annual_statement_pdf_view, name='my_annual_statement_year_pdf'),
    path('donations/my/recurring/<int:plan_id>/action/', views.my_recurring_plan_action_view, name='my_recurring_plan_action'),
    path('donations/pending/<str:reference>/', views.PendingStatusView.as_view(), name='pending_status'),
    path('donations/status/<str:reference>/poll/', views.PollDonationStatusView.as_view(), name='poll_status'),
    path('donations/retry/<str:reference>/', views.RetryMpesaStkView.as_view(), name='retry_mpesa'),
    path('donations/receipt/<str:reference>/', views.DonationReceiptView.as_view(), name='receipt'),
    path('donations/receipt/<str:reference>/pdf/', views.DonationReceiptPDFView.as_view(), name='receipt_pdf'),
    path('donations/recurring/<str:token>/', views.RecurringManageView.as_view(), name='recurring_manage'),
    path('donations/webhooks/daraja/<str:token>/', views.MpesaCallbackView.as_view(), name='mpesa_callback'),
    path('donations/mpesa/callback/<str:token>/', views.MpesaCallbackView.as_view(), name='mpesa_callback_legacy'),
    path('donations/webhooks/paypal/', views.PayPalWebhookView.as_view(), name='paypal_webhook'),
    path('donations/transparency/download/<int:doc_id>/', views.TransparencyDownloadView.as_view(), name='transparency_download'),
]
