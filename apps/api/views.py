from django.http import JsonResponse
from db import get_db_handle as db
from django.views.decorators.csrf import csrf_exempt
import random
import telebot
import json
from datetime import datetime, timedelta
import os
from PIL import Image, ImageOps
import shutil

def index(request):
    #print('Index request: ', request.GET)

    data = request.GET.dict()
    #print(data)
    filter_dict = {}
    for key, value in data.items():
        if key.endswith('_min') or key.endswith('_max'):
            field, range_type = key.rsplit('_', 1)
            if field not in filter_dict:
                filter_dict[field] = {}
            if not value == '':
                if range_type == 'min':
                    filter_dict[field]['$gte'] = int(value)
                elif range_type == 'max':
                    filter_dict[field]['$lte'] = int(value)
        elif key=='city' or key=='district' or key=='type':
            if not value == '':
                filter_dict[key+'.id'] = value
        #else:
            #if not value == '':
                #filter_dict[key] = value
    #print('Filter')
    #print(filter_dict)
    filter_dict['publish'] = True

    quantity_in_page = 10
    start = int(data['page']) * quantity_in_page - quantity_in_page
    #print('Start: ', start)
    col = db()['ads']
    doc = col.find(filter_dict).skip(start).limit(quantity_in_page).sort('create_time', -1)
    

    ads = []
    for item in doc:
        item['_id'] = str(item['_id'])
        ads.append(item)
    
    data = {
        'ads': ads,
        #'page': int(data['page']),
        #'quantity_in_page': quantity_in_page,
        'total': col.count_documents(filter_dict)
    }
    
    #print(data)

    return JsonResponse(data, safe=False)


def my_ads(request):
    phone_number = request.GET['phone_number']
    col = db()['ads']
    query = {'author': phone_number}
    doc = col.find(query).sort('create_time', -1)

    ads = []
    for item in doc:
        item['_id'] = str(item['_id'])
        ads.append(item)
    
    data = {
        'ads': ads,
    }

    return JsonResponse(data, safe=False)
    

@csrf_exempt
def ad(request):
    ad = int(request.GET['ad'])
    col = db()['ads']
    doc = col.find_one({'ad': ad})
    col.update_one({'ad': ad}, {'$set': {'views': doc['views']+1}})

    doc['_id'] = str(doc['_id'])

    return JsonResponse(doc, safe=False)




from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from .models import UserSerializer, LoginSerializer
from rest_framework import status
from django.contrib.auth import authenticate, login, logout, get_user_model
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser

#codes = {}

class LoginAPIView(APIView):
    def post(self, request):
        #print('Login request: ', request.data)
        phone_number = request.data['phone_number']
        code = request.data['code']
        password = request.data['password']
        password_new = request.data['password_new']
        forget = request.data['forget']

        User = get_user_model()

        if forget == 'true':
            send_code(phone_number)
            return JsonResponse({'status': 'new_code_sent'})

        if code == '' and password == '' and password_new == '':
            if db()['users_customuser'].find_one({'phone_number': phone_number}):
                return JsonResponse({'status': 'user_exist'})
            else:
                print('user does not exist')
                col = db()['telebot']
                query = {'phone': phone_number}
                if col.find_one(query):
                    send_code(phone_number)
                    return JsonResponse({'status': 'code_sent'})
                else:
                    return JsonResponse({'status': 'user_not_found'})
        
        if not code == '' and password == '' and password_new == '':
            col = db()['telebot']
            query = {'phone': phone_number}
            doc = col.find_one(query)
            if doc and doc['code'] == int(code):
                return JsonResponse({'status': 'code_accept'})
            else:
                return JsonResponse({'status': 'code_wrong'})
            
        if code == '' and not password == '' or not password_new == '':
            if db()['users_customuser'].find_one({'phone_number': phone_number}):
                user = authenticate(phone_number=phone_number, password=password)
                if not user:
                    user = User.objects.get(phone_number=phone_number)
                    user.set_password(password_new)
                    user.save()
            else:
                user = User.objects.create_user(phone_number, password_new)
                user.save()
            if user and user.is_active:
                #user = serializer.validated_data['user']
                login(request, user)
                #serializer = LoginSerializer(data=request.data)
                #serializer.is_valid(raise_exception=True)
                #user = serializer.validated_data
                refresh = RefreshToken.for_user(user)
                return JsonResponse({
                    'status': 'login',
                    'refresh': str(refresh),
                    'access': str(refresh.access_token),
                    'user': UserSerializer(user).data,
                })
            else:
                return JsonResponse({'status': 'password_wrong'})
            return JsonResponse({'status': 'login'})
        '''
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data
        refresh = RefreshToken.for_user(user)
        return Response({
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': UserSerializer(user).data,
        })
        '''

class CheckTokenAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response('success')

"""
class LogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_205_RESET_CONTENT)
"""

class DeleteAccountAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        phone_number = request.user.phone_number
        User = get_user_model()
        user = User.objects.get(phone_number=phone_number)
        user.delete()
        return Response({'status': 'ok'})



def send_code(phone_number):
    code = random.randint(1000,9999)

    col = db()['telebot']
    query = {'phone': phone_number}

    #codes[phone_number] = code
    x = col.update_one(query, {'$set': {'code': code}})

    data = json.load(open('telebot.json'))
    API_TOKEN = data['token']
    doc = col.find_one(query)
    CHAT_ID = doc['chatid']
    bot = telebot.TeleBot(API_TOKEN)
    bot.send_message(CHAT_ID, 'Ваш код подтверждения - '+str(code))


#class CreateAdAPIView(APIView):
    #permission_classes = [IsAuthenticated]
    #parser_classes = [MultiPartParser, FormParser]

@csrf_exempt
def create_ad(request):
    data = request.POST.dict()
    col = db()['ads']
    doc = col.find({}, {'_id': 0, 'ad': 1}).sort('_id', -1).limit(1)
    try:
        ad = doc[0]['ad'] + 1
    except:
        ad = 100000000
    data['ad'] = ad
    data['create_time'] = datetime.now()
    data['publish'] = False
    data['views'] = 0
    z = json.load(open('static/base/cities.json', encoding='utf-8'))

    for i in z['cities']:
        if i['id'] == data['city']:
            data['city'] = {'id': data['city'], 'kk': i['kk'], 'ru': i['ru']}
            for k in i['districts']:
                if k['id'] == data['district']:
                    data['district'] = {'id': data['district'], 'kk': k['kk'], 'ru': k['ru']}
                    break
            break

    for i in z['ad_types']:
        if i['id'] == data['type']:
            data['type'] = {'id': data['type'], 'kk': i['kk'], 'ru': i['ru']}
            break

    # Photos
    images = request.FILES.getlist('images')
    photos = []
    img_number = 1
    for i in images:
        try:
            with Image.open(i.file) as img:
                img = ImageOps.exif_transpose(img).convert('RGB')

                os.makedirs(f'static/ads/{ad}', exist_ok=True)
                photo_path = f'static/ads/{ad}/{img_number}.webp'
                img.save(photo_path, format='WEBP', quality=30)
                photos.append(photo_path)
                img_number += 1
        except:
            pass
    if len(photos) > 0:
        data['photos'] = photos
    data.pop('images', None)
    # Photos

    x = col.insert_one(data)

    return JsonResponse({'status': 'ok'})


@csrf_exempt
def delete_ad(request):
    data = json.loads(request.body)
    ad = int(data['ad'])
    author = data['author']

    col = db()['ads']
    x = col.find_one({'ad': ad})

    if x['author'] == author:
        x = col.delete_one({'ad': ad})
        try:
            shutil.rmtree(f'static/ads/{ad}')
        except:
            pass
        return JsonResponse({'status': 'ok'})
    else:
        return JsonResponse({'status': 'error'})