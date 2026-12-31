import json

from django.shortcuts import render, redirect
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.utils.html import strip_tags
from django.utils.http import urlencode
from django.utils.safestring import mark_safe
from django.utils.text import Truncator
from db import get_db_handle as db
from .ads import MIN_ADS_FOR_INDEX, MongoList, load_catalog, public_filter
from .texts import district_name, get_lang, get_texts

SITE = 'https://korshiles.kz'
PLAY_URL = 'https://play.google.com/store/apps/details?id=com.korshiles_app'
APP_STORE_URL = 'https://apps.apple.com/app/id6746857256'
TYPES = ('ad_look', 'ad_go')


def json_ld(*items):
    """Разметка schema.org. Экранируем так же, как json_script в Django."""
    data = json.dumps({'@context': 'https://schema.org', '@graph': items}, ensure_ascii=False)
    return mark_safe(data.replace('<', '\\u003C').replace('>', '\\u003E').replace('&', '\\u0026'))


def breadcrumbs(*items):
    return {
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': name, 'item': SITE + url}
            for i, (name, url) in enumerate(items, 1)
        ],
    }


def page(request, template, path, title, description='', status=200, **context):
    """Рисует страницу. path: адрес без /ru, по нему строятся ссылки на обе версии."""
    context.update({
        'title': title,
        'description': description,
        'kk_path': path,
        'ru_path': '/ru' + path,
        'site': SITE,
        'canonical': SITE + ('/ru' if get_lang(request) == 'ru' else '') + path,
        'catalog': catalog(get_lang(request)),
    })
    return render(request, template, context, status=status)


def catalog(lang):
    """Города и районы с названиями на нужном языке."""
    prefix = '/ru' if lang == 'ru' else ''
    return [{
        'id': c['id'],
        'name': c[lang],
        'url': f"{prefix}/{c['slug']}",
        'districts': [
            {'id': d['id'], 'name': d[lang], 'full': district_name(d, lang), 'url': f"{prefix}/{c['slug']}/{d['slug']}"}
            for d in c['districts']
        ],
    } for c in load_catalog()['cities']]


def card(doc, lang):
    """Объявление в виде, готовом для шаблона."""
    place = doc['city'].get(lang) or doc['city']['ru']
    district = doc.get('district')
    if district and district.get(lang):
        place += ', ' + district_name(district, lang)
    photos = doc.get('photos') or []
    return {
        'ad': doc['ad'],
        'url': ('/ru' if lang == 'ru' else '') + f"/ad/{doc['ad']}",
        'type': doc['type'].get(lang) or doc['type']['ru'],
        'place': place,
        'info': doc['info'],
        'photo': photos[0] if photos else None,
        'photos': photos,
        'create_time': doc['create_time'],
    }


def latest(query, lang, limit):
    docs = db()['ads'].find({'publish': True, **query}).sort('create_time', -1).limit(limit)
    return [card(doc, lang) for doc in docs]


def index(request):
    lang = get_lang(request)
    t = get_texts(lang)
    schema = json_ld(
        {
            '@type': 'WebSite', '@id': SITE + '/#website', 'url': SITE + '/',
            'name': 'Көршілес', 'alternateName': 'Korshiles.kz', 'inLanguage': ['kk', 'ru'],
        },
        {
            '@type': 'Organization', '@id': SITE + '/#organization', 'url': SITE + '/',
            'name': 'Korshiles.kz', 'logo': SITE + '/static/img/logo 512x512.png'.replace(' ', '%20'),
            'areaServed': [c[lang] for c in load_catalog()['cities']],
            'sameAs': [PLAY_URL, APP_STORE_URL],
        },
    )
    return page(
        request, 'main/index.html', '/', t['home_title'], t['home_description'],
        sections=[
            {'id': kind, 'title': t[kind], 'cards': latest({'type.id': kind}, lang, 8)} for kind in TYPES
        ],
        kind='ad_look', schema=schema,
    )


def search(request):
    """Общий поиск. Если выбран город, отправляем на его постоянную страницу."""
    lang = get_lang(request)
    t = get_texts(lang)
    kind = request.GET.get('type')
    for city in catalog(lang):
        if city['id'] == request.GET.get('city'):
            url = city['url']
            for district in city['districts']:
                if district['id'] == request.GET.get('district'):
                    url = district['url']
            params = {'type': 'ad_go'} if kind == 'ad_go' else {}
            if request.GET.get('page'):
                params['page'] = request.GET['page']
            return redirect(url + ('?' + urlencode(params) if params else ''), permanent=True)

    params = {'type': kind} if kind in TYPES else {}
    ads = Paginator(MongoList(db()['ads'], public_filter(params)), 20).get_page(request.GET.get('page'))
    path = '/search' + ('?' + urlencode(params) if params else '')
    return page(
        request, 'main/result.html', path, t['results'], t['home_description'],
        h1=t['results'], ads=ads, cards=[card(doc, lang) for doc in ads], kind=params.get('type', 'ad_look'),
        page_url='?' + urlencode({**params, 'page': ''}), noindex=True,
    )


def place(request, city, district=None):
    """Постоянная страница города или района: /almaty, /almaty/bostandyk."""
    lang = get_lang(request)
    t = get_texts(lang)
    city = next(c for c in load_catalog()['cities'] if c['slug'] == city)
    path = f"/{city['slug']}"
    query = {'publish': True, 'city.id': city['id']}
    crumbs = [(t['home'], '/ru/' if lang == 'ru' else '/'), (city[lang], ('/ru' if lang == 'ru' else '') + path)]

    if district:
        district = next((d for d in city['districts'] if d['slug'] == district), None)
        if not district:
            raise Http404
        path += f"/{district['slug']}"
        query['district.id'] = district['id']
        words = {'place': f'{city[lang]}, {district_name(district, lang)}'}
        h1 = title = t['district_h1'].format(**words)
        description = t['district_description'].format(**words)
        crumbs.append((district[lang], ('/ru' if lang == 'ru' else '') + path))
    else:
        words = {'in': city[lang + '_in']}
        h1 = t['city_h1'].format(**words)
        title = t['city_title'].format(**words)
        description = t['city_description'].format(**words)

    kind = 'ad_go' if request.GET.get('type') == 'ad_go' else 'ad_look'
    col = db()['ads']
    counts = {k: col.count_documents({**query, 'type.id': k}) for k in TYPES}
    ads = Paginator(MongoList(col, {**query, 'type.id': kind}), 20).get_page(request.GET.get('page'))
    cards = [card(doc, lang) for doc in ads]

    place_path = path
    params = {'type': kind} if kind == 'ad_go' else {}
    if kind == 'ad_go':
        title = f'{title} – {t[kind]}'
    page_url = '?' + urlencode({**params, 'page': ''})
    if ads.number > 1:
        params['page'] = ads.number
        title = f"{title} – {t['page']} {ads.number}"
    if params:
        path += '?' + urlencode(params)

    schema = json_ld(breadcrumbs(*crumbs), {
        '@type': 'CollectionPage', 'name': h1, 'description': description, 'inLanguage': lang,
        'mainEntity': {
            '@type': 'ItemList',
            'itemListElement': [
                {'@type': 'ListItem', 'position': i, 'url': SITE + c['url']} for i, c in enumerate(cards, 1)
            ],
        },
    })
    return page(
        request, 'main/result.html', path, title, description,
        h1=h1, ads=ads, cards=cards, kind=kind, page_url=page_url, schema=schema, crumbs=crumbs,
        place_url=('/ru' if lang == 'ru' else '') + place_path,
        city=next(c for c in catalog(lang) if c['id'] == city['id']),
        district_id=district['id'] if district else None,
        counts=t['counts'].format(look=counts['ad_look'], go=counts['ad_go']),
        about_title=None if district else t['about_title'].format(**words),
        # Пустые города и почти пустые районы поисковикам не показываем
        noindex=counts[kind] < (MIN_ADS_FOR_INDEX if district or kind == 'ad_go' else 1),
    )


def ad(request, ad):
    lang = get_lang(request)
    t = get_texts(lang)
    col = db()['ads']
    doc = col.find_one({'ad': ad})
    if not doc:
        return page(request, 'main/410.html', '/', t['gone'], status=410, noindex=True)
    if doc['publish']:
        col.update_one({'ad': ad}, {'$inc': {'views': 1}})
    elif not request.user.is_staff:
        return redirect('/ru/' if lang == 'ru' else '/')

    item = card(doc, lang)
    text = ' '.join(strip_tags(doc['info']).split())
    crumbs = [(t['home'], '/ru/' if lang == 'ru' else '/')]
    for city in catalog(lang):
        if city['id'] == doc['city'].get('id'):
            crumbs.append((city['name'], city['url']))
            for district in city['districts']:
                if district['id'] == (doc.get('district') or {}).get('id'):
                    crumbs.append((district['name'], district['url']))
    title = f"{item['type']}: {item['place']}"
    description = Truncator(text).chars(160)
    images = [f'{SITE}/{photo}' for photo in item['photos']]
    contact = str(doc.get('contact') or '')
    schema = json_ld(breadcrumbs(*crumbs, (title, item['url'])), {
        '@type': 'WebPage', 'name': title, 'description': description, 'url': SITE + item['url'],
        'datePublished': doc['create_time'].date().isoformat(), 'image': images,
        'isPartOf': {'@id': SITE + '/#website'},
    })
    return page(
        request, 'main/ad.html', f'/ad/{ad}', f'{title}. {Truncator(text).chars(40)}', description,
        doc=doc, item=item, crumbs=crumbs, contact=contact,
        phone=f'+{contact[0]} {contact[1:4]} {contact[4:7]} {contact[7:9]} {contact[9:]}' if len(contact) == 11 else contact,
        similar=latest({'type.id': doc['type']['id'], 'city.id': doc['city'].get('id'), 'ad': {'$ne': ad}}, lang, 4),
        similar_url=(crumbs[1][1] if len(crumbs) > 1 else crumbs[0][1]) + ('?type=ad_go' if doc['type']['id'] == 'ad_go' else ''),
        schema=schema, image=images[0] if images else None, noindex=not doc['publish'],
    )


def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        "Disallow: /cabinet/",
        "Disallow: /api/",
        "",
        "Sitemap: https://korshiles.kz/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def policy(request):
    return page(request, 'main/policy.html', '/policy', get_texts(get_lang(request))['policy'])


def terms(request):
    return page(request, 'main/terms.html', '/terms', get_texts(get_lang(request))['terms'])


def page_not_found(request, exception):
    t = get_texts(get_lang(request))
    return page(request, 'main/404.html', '/', t['not_found'], status=404, noindex=True)


def app_ads_txt(request):
    lines = [
        "google.com, pub-5754778099148012, DIRECT, f08c47fec0942fa0",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def app_download(request):
    user_agent = request.META.get('HTTP_USER_AGENT', '').lower()
    
    if 'iphone' in user_agent or 'ipad' in user_agent or 'ipod' in user_agent:
        return redirect(APP_STORE_URL)
    elif 'android' in user_agent:
        return redirect(PLAY_URL)
    else:
        return redirect(index)
