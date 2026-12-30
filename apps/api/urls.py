from django.urls import path
from . import views

urlpatterns = [
    path('index', views.index, name='api_index'),
    path('ad', views.ad, name='api_ad'),
    path('api_my_ads', views.my_ads, name='api_my_ads'),
    path('api_create_ad', views.create_ad, name='api_create_ad'),
    path('api_delete_ad', views.delete_ad, name='api_delete_ad'),
]
