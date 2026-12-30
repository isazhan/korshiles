import json
import re
from datetime import datetime, timedelta
from functools import wraps

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.main import ads
from db import get_db_handle as db

from .auth import AuthError, get_uid

PAGE_SIZE = 10
MAX_ADS_PER_DAY = 5


def auth_errors(view):
    @wraps(view)
    def wrapper(request):
        try:
            return view(request)
        except AuthError:
            return JsonResponse({'status': 'unauthorized'}, status=401)
    return wrapper


def to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@require_GET
def index(request):
    query = ads.public_filter(request.GET)
    page = max(to_int(request.GET.get('page'), 1), 1)
    hidden = {'_id': 0, **{field: 0 for field in ads.PRIVATE_FIELDS}}
    col = db()['ads']
    doc = col.find(query, hidden).sort('create_time', -1).skip((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
    return JsonResponse({'ads': list(doc), 'total': col.count_documents(query)})


@require_GET
@auth_errors
def my_ads(request):
    uid, _ = get_uid(request, request.GET.get('phone_number'))
    doc = db()['ads'].find(
        {'author': uid}, {'_id': 0, 'author': 0, 'verified': 0, 'skip': 0}
    ).sort('create_time', -1)
    return JsonResponse({'ads': list(doc)})


@require_GET
@auth_errors
def ad(request):
    col = db()['ads']
    number = to_int(request.GET.get('ad'))
    doc = col.find_one({'ad': number}, {'_id': 0})
    if doc and not doc['publish']:
        # Неопубликованное объявление видит только его автор
        if 'Authorization' not in request.headers or get_uid(request)[0] != doc['author']:
            doc = None
    if not doc:
        return JsonResponse({'status': 'not_found'}, status=404)

    if doc['publish']:
        col.update_one({'ad': number}, {'$inc': {'views': 1}})
    for field in ads.PRIVATE_FIELDS:
        doc.pop(field, None)
    return JsonResponse(doc)


# Ошибки заполнения отдаются с кодом 200: старое приложение
# показывает текст из status только при таком ответе.
@csrf_exempt
@require_POST
@auth_errors
def create_ad(request):
    data = request.POST
    uid, verified = get_uid(request, data.get('author'))

    place = ads.resolve_place(data.get('type'), data.get('city'), data.get('district'))
    info = data.get('info', '').strip()
    contact = data.get('contact', '')
    if not place or not info or not re.fullmatch(r'7\d{10}', contact):
        return JsonResponse({'status': 'Проверьте, что все поля заполнены правильно'})

    day_ago = datetime.now() - timedelta(days=1)
    if db()['ads'].count_documents({'author': uid, 'create_time': {'$gt': day_ago}}) >= MAX_ADS_PER_DAY:
        return JsonResponse({'status': f'Можно подать не больше {MAX_ADS_PER_DAY} объявлений в сутки'})

    ads.insert_ad(
        author=uid,
        verified=verified,
        place=place,
        address=data.get('address', '').strip()[:300],
        info=info[:5000],
        contact=contact,
        files=request.FILES.getlist('images'),
    )
    return JsonResponse({'status': 'ok'})


@csrf_exempt
@require_POST
@auth_errors
def delete_ad(request):
    try:
        data = json.loads(request.body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return JsonResponse({'status': 'error'}, status=400)

    uid, verified = get_uid(request, data.get('author'))
    number = to_int(data.get('ad'))
    doc = db()['ads'].find_one({'ad': number, 'author': uid})
    # Объявление, поданное с токеном, без токена удалить нельзя
    if not doc or (doc.get('verified') and not verified):
        return JsonResponse({'status': 'error'})
    ads.delete_ad(number)
    return JsonResponse({'status': 'ok'})
