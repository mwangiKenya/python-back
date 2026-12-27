from django.urls import path
from . import views

urlpatterns = [
    path('land-register/', views.land_regst, name='land_regst'),
    path('land-login/', views.land_login, name='land_login'),
    path('verify-land-otp/', views.verify_otp, name='verify_otp'),
    path('add-plot/', views.add_plot, name='add_plot'),
    path('add-tenant/', views.add_tenant, name='add_tenant'),
    path('read-plots/<int:landlord>/', views.read_plot, name='read_plot'),
    path('read-tenants/<int:landlord>/', views.read_tenants, name='read_tenants'),
    path('read-ten-draft/<int:landlord>/', views.read_draft,name='read_draft'),
    path('read-ten-read/<int:landlord>/', views.read_live_read,name='read_live_read'),
    path('read-ten-live-bill/<int:landlord>/', views.read_bills,name='read_bills'),
    path('get-tenread-temp/<int:landlord>/', views.download_draft, name='download_draft'),
    path('upload-tendraft/<int:landlord>/', views.upload_draft, name='upload_draft'),
    path('update-single-cur/<int:pk>/', views.update_single_cur, name='update_single_cur'),
    path('shift-readings/<int:landlord>/', views.shift_readings, name='shift_readings'),
    path('update-tenant/<int:pk>/', views.update_tenant, name='update_tenant'),
    path('delete-tenant/<int:pk>/', views.delete_tenant, name='delete_tenant'),
    path('generate-bills/<int:landlord>/', views.generate_bills, name='generate_bills'),
    path('update-paid/<int:pk>/', views.update_paid, name='update_paid'),
    path('ten-dates/<int:landlord>/', views.ten_dates, name='ten_dates'),
]