from django.urls import path
from . import views
urlpatterns = [
    path('register_user/', views.register_user,name='register_user'),
    path('users_login/', views.users_login,name='users_login'),
    path('update_employee/<int:emp_id>/', views.update_employee,name='update_employee'),
    path('list_employees/', views.list_employees, name='list_employees'),
    path('delete_employee/<int:emp_id>/', views.delete_employee),
    path("change_password/", views.change_password, name="change_password"),
    path('new_user/', views.new_user, name='new_user'),
    path('delete_user/<int:user_id>/', views.delete_user, name='delete_user'),
    path('update_user/<int:user_id>/', views.update_user, name='update_user'),
    path(
        "update_all_users/",
        views.update_all_users,
        name="update_all_users",
        ),
        path(
            "update_all_bill_phones/",
            views.update_all_bill_phones,
            name="update_all_bill_phones",
        ),
    path('water_users/', views.water_users, name='water_users'),
    path("water_user_login/", views.water_user_login_view, name="login"),
    path('read_personal_data/<user_id>/', views.personal_data,name='personal_data'),
    path('read_readings_data/<user_id>/', views.readings_data,name='readings_data'),
    path('read_bill_data/<user_id>/', views.read_bill_data,name='read_bill_data'),
    path('create_demo_acc/', views.create_demo,name='create_demo'),
    path('read_demo_acc/',views.read_demo_acc,name='read_demo_acc'),
    path('upprove_demo_acc/<int:id>/', views.upprove_demo_acc),
    path('reject_demo_acc/<int:id>/', views.reject_demo_acc),
    path('delete_demo_acc/<int:id>/',views.delete_demo_acc),
    path('get-info-data/',views.get_info,name='get_info'),
]