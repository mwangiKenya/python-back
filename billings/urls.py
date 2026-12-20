from django.urls import path
from . import views

urlpatterns = [
    path('update_paid/',views.update_paid,name='update_paid'),
    path('update-billing-penalty/',views.update_billing_penalty,name='update_billing_penalty'),
    path('download-billings-template/',views.download_billings_template,name='download_billings_template'),
    path('upload-billings-excel/',views.upload_billings_excel,name='upload_billings_excel'),
    path('send_sms_view/', views.send_sms_view, name='send_bulk_sms'),
    path('bill/', views.bill, name='bill'),
    path("pay-details/", views.payment_list, name="payment_list"),
    path("pay-details/<int:pk>/", views.payment_detail, name="payment_detail"),
    path('pay-details/active/', views.active_pay_details),
    path("phones/", views.list_phones),
    path("phones/sync/", views.sync_phones),
    path('sms_balance/', views.sms_balance),
    path('pay-hist-data/',views.pay_hist,name='pay_hist'),
    path("public-bill/<str:token>/", views.public_bill_detail, name="public_bill_detail"),
    path("public-bill/<str:token>/", views.public_bill_detail, name="public_bill_detail"),
    path("api/mpesa/stk-push/", views.initiate_stk_push, name="mpesa_stk_push"),
    path("api/mpesa/callback/", views.mpesa_callback, name="mpesa_callback"),
    path("api/mpesa/status/<str:checkout_id>/", views.check_mpesa_status, name="mpesa_status"),
]