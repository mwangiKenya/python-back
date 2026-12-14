from django.urls import path, include
from . import views

urlpatterns = [
    path('read_data/',views.read_data, name='readi_data'),
    path('submit_new_reading/',views.submit_new_reading,name='submit_new_reading'),
    path('download_readings_template/', views.download_readings_template,name='download_readings_template'),
    path('upload_readings_excel/', views.upload_readings_excel,name='upload_readings_excel'),
    path('live-readings/', views.live_readings,name='live_readings'),
    path('gen-live-bills/', views.gen_live_bills,name='gen_live_bills'),
    path('readings-hist/', views.read_hist,name='read_hist'),
    path("shift_readings/", views.shift_readings),
    path("save_meter_photo/", views.save_meter_photo),
    path('read_data/', views.read_data, name='read_data'),
]