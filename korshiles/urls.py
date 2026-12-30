from django.contrib import admin
from django.urls import path, include

handler404 = 'apps.main.views.page_not_found'

admin.site.site_header = 'Korshiles: пользователи админки'
admin.site.site_url = '/cabinet/'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('apps.main.urls')),
    path('cabinet/', include('apps.cabinet.urls')),
    path('api/', include('apps.api.urls')),
]
