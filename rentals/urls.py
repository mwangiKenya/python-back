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
]