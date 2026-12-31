from django.urls import path, include
from . import views
from django.contrib.sitemaps.views import sitemap
from .ads import load_catalog
from .sitemaps import StaticViewSitemap, DynamicViewSitemap
from .feeds import CustomDataFeed


sitemaps = {
    'static': StaticViewSitemap,
    'dynamic': DynamicViewSitemap,
}

# Страницы на двух языках: казахский от корня, русский от /ru/
pages = [
    path('', views.index, name='index'),
    path('search', views.search, name='search'),
    path('ad/<int:ad>', views.ad, name='ad'),
    path('policy', views.policy, name='policy'),
    path('terms', views.terms, name='terms'),
]
for city in load_catalog()['cities']:
    pages += [
        path(city['slug'], views.place, {'city': city['slug']}),
        path(city['slug'] + '/<slug:district>', views.place, {'city': city['slug']}),
    ]

urlpatterns = [
    path('', include(pages)),
    path('ru/', include((pages, 'ru'))),
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    path('robots.txt', views.robots_txt),
    path('app-ads.txt', views.app_ads_txt),
    path('app_download', views.app_download, name='app_download'),
    path('rss/', CustomDataFeed(), name='custom_data_feed'),
]
