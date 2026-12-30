from django.shortcuts import render, redirect
from django.core.paginator import Paginator
from django.template import loader
from django.http import HttpResponse
from db import get_db_handle as db
from .ads import MongoList, public_filter


def index(request):
    col = db()['ads']
    ad_go = col.find({'type.id': 'ad_go', 'publish': True}).limit(6).sort('create_time', -1)
    ad_look = col.find({'type.id': 'ad_look', 'publish': True}).limit(6).sort('create_time', -1)
    context = {
        'ad_go': ad_go,
        'ad_look': ad_look,
    }

    template = loader.get_template('main/index.html')
    return HttpResponse(template.render(context, request))


def search(request):
    doc = MongoList(db()['ads'], public_filter(request.GET))
    params = request.GET.copy()
    params.pop('page', None)
    context = {
        'doc': Paginator(doc, 20).get_page(request.GET.get('page')),
        'params': params.urlencode(),
    }
    return render(request, 'main/result.html', context)


def ad(request, ad):
    col = db()['ads']
    doc = col.find_one({'ad': ad})
    if not doc:
        return render(request, 'main/410.html', status=410)
    if doc['publish']:
        col.update_one({'ad': ad}, {'$inc': {'views': 1}})
    elif not request.user.is_staff:
        return redirect(index)
    return render(request, 'main/ad.html', {'doc': doc})


def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: ",
        "",
        "Sitemap: https://korshiles.kz/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def policy(request):
    template = loader.get_template('main/policy.html')
    return HttpResponse(template.render({}, request))


def terms(request):
    template = loader.get_template('main/terms.html')
    return HttpResponse(template.render({}, request))


def page_not_found(request, exception):
    template = loader.get_template('main/404.html')
    return HttpResponse(template.render({}, request), status=404)


def app_ads_txt(request):
    lines = [
        "google.com, pub-5754778099148012, DIRECT, f08c47fec0942fa0",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def app_download(request):
    user_agent = request.META.get('HTTP_USER_AGENT', '').lower()
    
    app_store_url = "https://apps.apple.com/app/id6746857256"
    google_play_url = "https://play.google.com/store/apps/details?id=com.korshiles_app"

    if 'iphone' in user_agent or 'ipad' in user_agent or 'ipod' in user_agent:
        return redirect(app_store_url)
    elif 'android' in user_agent:
        return redirect(google_play_url)
    else:
        return redirect(index)