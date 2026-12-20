from . import views
from django.urls import path
urlpatterns = [
    path('landlord-reg/',views.landlord_reg,name='landlord_reg'),
]