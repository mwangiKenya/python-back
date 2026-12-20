from django.shortcuts import render
from api.models import Landlord
from django.http import JsonResponse
import json

def landlord_reg(request):
    if request.method != 'POST':
        return JsonResponse({'message':'Invalid request'})
    try:
        data = json.loads(request.body)
        fname = data.get('fname')
        sname = data.get('sname')
        id_num = data.get('id_num')
        phone = data.get('phone')
        email = data.get('email')
        print(f'Name: {fname} {sname}, phone:{phone},email:{email}, id: {id_num}')
        return JsonResponse({'message':'account created successifully'})
    except Exception as e:
        print('Failed to add landlord: ', e)
        return JsonResponse({'message':'failed to add landlord'})