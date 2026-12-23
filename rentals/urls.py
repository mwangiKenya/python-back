from django.urls import path
from . import views

urlspatterns = [
    path('land-register/', views.land_regst),
    path('land-login/', views.land_login),
    path('verify-land-otp/', views.verify_otp),
]