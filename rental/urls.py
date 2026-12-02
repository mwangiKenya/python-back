from django.urls import path
from . import views

urlpatterns = [
    path('req-plot-demo/',views.create_p_demo,name='create_p_demo'),
    path('read-plot-demo/',views.list_all_demo_ac,name='list_all_demo_ac'),
    path('approve-plot-demo/<int:id>/',views.approve_plot_demo,name='approve_plot_demo'),
    path('reject-plot-demo/<int:id>/', views.reject_plot_demo,name='reject_plot_demo'),
    path('landlord-login/',views.landlord_login,name='landlord_login'),
    path('register-tenant/', views.register_tenant,name='register_tenant'),
]