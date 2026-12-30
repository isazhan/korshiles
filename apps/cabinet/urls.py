from django.urls import path
from . import views

urlpatterns = [
    path('', views.check_ad, name='check_ad'),
    path('check_result', views.check_result, name='check_result'),
    path('delete_outdated', views.delete_outdated, name='delete_outdated'),
]
