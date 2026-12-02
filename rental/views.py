from api.models import Rdemo, Landlord
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
import json
from rest_framework.response import Response
from rest_framework.decorators import api_view
from django.db import transaction
from django.contrib.auth.hashers import make_password, check_password

@csrf_exempt
def create_p_demo(request):
    if request.method != 'POST':
        return JsonResponse({'error':'method not allowed'},status=400)
    try:
        data = json.loads(request.body)
        fname = data.get('fname')
        sname = data.get('sname')
        phone = data.get('phone')
        email = data.get('email')
        gender = data.get('gender')
        county = data.get('county')
        Rdemo.objects.create(fname=fname,sname=sname,phone=phone,email=email,gender=gender,county=county)
        return JsonResponse({'message':'success'},status=201)
    except Exception as e:
        print('Failed to create plot demo: ', e)
        return JsonResponse({'error':'Failed to register demo account'},status=500)

@api_view(['GET'])
@csrf_exempt
def list_all_demo_ac(request):
    try:
        data = Rdemo.objects.values('id','fname','sname','phone','email','gender','county','status')
        return Response(list(data))
    except Exception as e:
        print('Failed to fetch: ', e)
        return JsonResponse({'error':'failed'})

@csrf_exempt
def approve_plot_demo(request,id):
    if request.method == 'PATCH':
        try:
            with transaction.atomic():
                data = json.loads(request.body)
                acc = Rdemo.objects.get(id=id)
                status = data.get('status')
                acc.status=status
                acc.save()
                fname=acc.fname;sname=acc.sname;phone=acc.phone;email=acc.email;gender=acc.gender;county=acc.county;password=make_password('1122')
                Landlord.objects.create(fname=fname,sname=sname,phone=phone,email=email,gender=gender,county=county,password=password)
            return JsonResponse({'message':acc.status})
        except Exception as e:
            print('Failed to approve: ', e)
            return JsonResponse({'eeror':'Failed'})

@csrf_exempt
def reject_plot_demo(request,id):
    if request.method == 'PATCH':
        try:
            with transaction.atomic():
                data = json.loads(request.body)
                acc = Rdemo.objects.get(id=id)
                status = data.get('status')
                acc.status=status
                lphone = acc.phone; lemail = acc.email
                if lphone and lemail:
                    print('Demo data available...')
                    acc.save()
                    print('Demmo account rejected successifully')
                    landl = Landlord.objects.filter(email=lemail,phone=lphone).first()
                    if landl:
                        print('Landlord available')
                        landl.delete()
                        print('Landlord deleted successifully')
                        return JsonResponse({'message':'Landlord found and deleted'})
                    else:
                        print('Landlord not found')
                        return JsonResponse({'message':'Landlord not available'})
                else:
                    print('Demo data not available')
                    return JsonResponse({'message':'Demo data not available'})
            return JsonResponse({'message':'success'})
        except Exception as e:
            print('Failed: ', e)
            return JsonResponse({'error':'Failed'})


@csrf_exempt
def landlord_login(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            email = data.get('email')
            password = data.get('password')

            landlord = Landlord.objects.filter(email=email).first()

            if landlord and check_password(password, landlord.password):
                return JsonResponse({
                    'message': 'Login successful',
                    'landlord': {
                        'id': landlord.id,
                        'fname': landlord.fname,
                        'sname': landlord.sname,
                        'email': landlord.email,
                        'phone': landlord.phone,
                    }
                })
            else:
                return JsonResponse({'error': 'Invalid email or password'}, status=401)

        except Exception as e:
            print('Login failed:', e)
            return JsonResponse({'error': 'Something went wrong'}, status=400)

    return JsonResponse({'error': 'Method not allowed'}, status=405)

@csrf_exempt
def register_tenant(request,plot,landlord):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            plot=plot; landlord=landlord
            fname=data.get('fname'); sname=data.get('sname'); phone=data.get('phone')
            id_num=data.get('id_num'); gender=data.get('gender'); room=data.get('room')
            rate=data.get('rate'); rent=data.get('rent')
            print(f'Name:{sname}, Phone:{phone}, Plot:{plot}, Landlord:{landlord}')
            return JsonResponse({'message':'success'})
        except Exception as e:
            print('Failed to reg tenant: ', e)
            return JsonResponse({'error':'failed'})