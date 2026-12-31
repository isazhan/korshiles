"""Общая логика объявлений: используется сайтом, API, админкой и ботами."""
import json
import shutil
from datetime import datetime, timedelta

from django.conf import settings
from PIL import Image, ImageOps
from pymongo import ReturnDocument

from db import get_db_handle as db

MAX_PHOTOS = 5
MAX_PHOTO_SIZE = 15 * 1024 * 1024
MAX_PHOTO_SIDE = 1600
LIFETIME_DAYS = 7
# Страницу района показываем поисковикам, если в ней не меньше объявлений
MIN_ADS_FOR_INDEX = 3

# Служебные поля, которые нельзя отдавать посторонним
PRIVATE_FIELDS = ('author', 'verified', 'skip', 'rejected', 'reject_reason')


def load_catalog():
    with open(settings.BASE_DIR / 'static/base/cities.json', encoding='utf-8') as f:
        return json.load(f)


def _find(items, item_id):
    for item in items:
        if item['id'] == item_id:
            return item
    return None


def _label(item):
    return {'id': item['id'], 'kk': item['kk'], 'ru': item['ru']}


def resolve_place(type_id, city_id, district_id):
    """Возвращает (type, city, district) или None, если тип или город неизвестны."""
    catalog = load_catalog()
    ad_type = _find(catalog['ad_types'], type_id)
    city = _find(catalog['cities'], city_id)
    if not ad_type or not city:
        return None
    district = _find(city['districts'], district_id)
    return _label(ad_type), _label(city), _label(district) if district else ''


def public_filter(params):
    """Фильтр опубликованных объявлений по параметрам запроса."""
    query = {'publish': True}
    for key in ('type', 'city', 'district'):
        if params.get(key):
            query[key + '.id'] = params[key]
    return query


class MongoList:
    """Позволяет листать запрос к Mongo через Paginator."""

    def __init__(self, col, query):
        self.col, self.query = col, query

    def count(self):
        return self.col.count_documents(self.query)

    __len__ = count

    def __getitem__(self, part):
        return list(self.col.find(self.query).sort('create_time', -1)
                    .skip(part.start).limit(part.stop - part.start))


def next_ad_number():
    counters = db()['counters']
    if not counters.find_one({'_id': 'ad'}):
        last = db()['ads'].find_one(sort=[('ad', -1)])
        counters.update_one(
            {'_id': 'ad'},
            {'$setOnInsert': {'value': last['ad'] if last else 99999999}},
            upsert=True,
        )
    doc = counters.find_one_and_update(
        {'_id': 'ad'}, {'$inc': {'value': 1}}, return_document=ReturnDocument.AFTER
    )
    return doc['value']


def save_photos(ad, files):
    """Сохраняет фото в webp, пропускает файлы, которые не являются картинками."""
    photos = []
    folder = settings.BASE_DIR / f'static/ads/{ad}'
    for file in files:
        if len(photos) == MAX_PHOTOS:
            break
        if getattr(file, 'size', 0) > MAX_PHOTO_SIZE:
            continue
        try:
            with Image.open(file) as source:
                img = ImageOps.exif_transpose(source).convert('RGB')
            img.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
            folder.mkdir(parents=True, exist_ok=True)
            name = f'{len(photos) + 1}.webp'
            img.save(folder / name, format='WEBP', quality=30)
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
        photos.append(f'static/ads/{ad}/{name}')
    return photos


def insert_ad(*, author, place, address, info, contact, files=(), verified=False):
    ad_type, city, district = place
    ad = next_ad_number()
    data = {
        'ad': ad,
        'author': author,
        'verified': verified,
        'type': ad_type,
        'city': city,
        'district': district,
        'address': address,
        'info': info,
        'contact': contact,
        'create_time': datetime.now(),
        'publish': False,
        'views': 0,
    }
    photos = save_photos(ad, files)
    if photos:
        data['photos'] = photos
    db()['ads'].insert_one(data)
    return ad


def delete_ad(ad):
    db()['ads'].delete_one({'ad': ad})
    shutil.rmtree(settings.BASE_DIR / f'static/ads/{int(ad)}', ignore_errors=True)


def delete_outdated():
    """Удаляет объявления старше LIFETIME_DAYS вместе с фото."""
    border = datetime.now() - timedelta(days=LIFETIME_DAYS)
    outdated = [x['ad'] for x in db()['ads'].find({'create_time': {'$lt': border}}, {'ad': 1})]
    for ad in outdated:
        delete_ad(ad)
    return len(outdated)
