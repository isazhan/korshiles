from django.contrib.sitemaps import Sitemap
from db import get_db_handle as db
from .ads import MIN_ADS_FOR_INDEX, load_catalog


def both(path):
    """Адрес страницы на казахском и на русском."""
    return [path, '/ru' + path]


class StaticViewSitemap(Sitemap):
    priority = 0.8
    changefreq = 'daily'

    def items(self):
        paths = both('/') + both('/policy') + both('/terms')
        count = db()['ads'].count_documents
        for city in load_catalog()['cities']:
            query = {'publish': True, 'type.id': 'ad_look', 'city.id': city['id']}
            if count(query):
                paths += both(f"/{city['slug']}")
            for district in city['districts']:
                if count({**query, 'district.id': district['id']}) >= MIN_ADS_FOR_INDEX:
                    paths += both(f"/{city['slug']}/{district['slug']}")
        return paths

    def location(self, item):
        return item


class DynamicViewSitemap(Sitemap):
    priority = 0.6
    changefreq = 'daily'

    def items(self):
        docs = db()['ads'].find({'publish': True}, {'_id': 0, 'ad': 1, 'create_time': 1}).sort('create_time', -1)
        return [(path, doc['create_time']) for doc in docs for path in both(f"/ad/{doc['ad']}")]

    def location(self, item):
        return item[0]

    def lastmod(self, item):
        return item[1]
