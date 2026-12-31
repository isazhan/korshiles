from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.main import ads
from db import get_db_handle as db

PENDING = {'publish': False, 'rejected': {'$ne': True}}
TABS = {
    'pending': ('На проверке', PENDING),
    # Бот ставит skip, если не пропустил объявление, и берёт только те, где skip нет
    'skipped': ('Бот не пропустил', {**PENDING, 'skip': {'$exists': True}}),
    'unchecked': ('Бот ещё не проверял', {**PENDING, 'skip': {'$exists': False}}),
    'published': ('Опубликованные', {'publish': True}),
    'rejected': ('Отклонённые', {'publish': False, 'rejected': True}),
}


@staff_member_required
def check_ad(request):
    col = db()['ads']
    tab = request.GET.get('tab')
    if tab not in TABS:
        tab = 'pending'
    page = Paginator(ads.MongoList(col, TABS[tab][1]), 24).get_page(request.GET.get('page'))
    return render(request, 'cabinet/check_ad.html', {
        'page': page,
        'tab': tab,
        'tabs': [(key, title, col.count_documents(query)) for key, (title, query) in TABS.items()],
        'lifetime': ads.LIFETIME_DAYS,
        'title': 'Модерация объявлений',
        'noindex': True,
    })


def _back(request):
    url = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}):
        url = reverse('check_ad')
    return redirect(url)


@staff_member_required
@require_POST
def check_result(request):
    ad = int(request.POST['ad'])
    result = request.POST.get('result')
    col = db()['ads']
    if result == 'accept':
        col.update_one({'ad': ad}, {
            '$set': {'publish': True},
            '$unset': {'rejected': '', 'reject_reason': ''},
        })
        messages.success(request, f'Объявление #{ad} опубликовано')
    elif result == 'reject':
        # skip не даёт автопроверке опубликовать отклонённое объявление
        col.update_one({'ad': ad}, {'$set': {
            'publish': False,
            'skip': True,
            'rejected': True,
            'reject_reason': request.POST.get('reason', '').strip()[:300],
        }})
        messages.success(request, f'Объявление #{ad} отклонено')
    elif result == 'delete':
        ads.delete_ad(ad)
        messages.success(request, f'Объявление #{ad} удалено')
    return _back(request)


@staff_member_required
@require_POST
def delete_outdated(request):
    messages.success(request, f'Удалено старых объявлений: {ads.delete_outdated()}')
    return _back(request)
