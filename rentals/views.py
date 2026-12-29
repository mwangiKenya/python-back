from django.shortcuts import render
from api.models import Landlord, RentPay, Plot, Tenant, TenRead, TenRent, TenBill, TenDraft, TenDates
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpRequest, HttpResponse
import json
from billings.views import send_bulk_sms
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
import random
from datetime import timedelta
from django.utils import timezone
from rest_framework.response import Response
from django.db.models.expressions import RawSQL
import os, openpyxl
from django.conf import settings
import openpyxl
from django.db.models import F
from decimal import Decimal

#landlord registration
@csrf_exempt
def land_regst(request):
    if request.method != 'POST':
        return JsonResponse({'message':'Bad request'}, status = 400)
    try:
        data = json.loads(request.body)
        fname=data.get('fname'); sname=data.get('sname'); id_num=data.get('id_num')
        phone=data.get('phone'); email=data.get('email'); gender=data.get('gender')
        if not all([fname,sname,id_num,phone,email,gender]):
            return JsonResponse({'message':'All fields are required'}, status = 500)
        pas='A'+phone[5:9]+'qK'
        Landlord.objects.create(fname=fname,sname=sname,id_num=id_num,phone=phone,email=email,gender=gender,password=make_password(pas))
        msg = f'Dear {fname}, Welcome to AquaLedger. User below details to login.\nUsername:{email}\nPassword:{pas}.\nChange your password on login.'
        send_bulk_sms([{'phone':phone,'message':msg}])
        return JsonResponse({'message':'Account created successifully'}, status = 200)
    except Exception as e:
        print('Failed to register landlord: ', e)
        return JsonResponse({'message':'Failed to create the account'}, status = 500)

#Add rent payment details
@csrf_exempt
def rent_pay_det(request):
    if request.method != 'POST':
        return JsonResponse({'message':'Bad request'}, status=400)
    try:
        data = json.loads(request.body)
        landlord = Landlord.objects.filter(id=data.get('land')).first()
        land = landlord.id
        mthd_type=data.get('mthd_type'); acc_num=data.get('acc_num'); acc_name=data.get('acc_name')
        if not all([mthd_type, acc_name, acc_num]):
            return JsonResponse({'message':'All fields are required'}, status = 500)
        RentPay.objects.create(land=land,mthd_type=mthd_type,acc_num=acc_num,acc_name=acc_name)
        return JsonResponse({'message':'Payment details saves'}, status = 200)
    except Exception as e:
        print('Failed to save payment details: ', e)
        return JsonResponse({'message':'Failed to save details'}, status = 500)

#add plot details
@csrf_exempt
def add_plot(request):
    if request.method != 'POST':
        return JsonResponse({'message':'Bad request'}, status=400)
    try:
        data = json.loads(request.body)
        land = data.get('land')
        name=data.get('name'); location=data.get('location'); stories=data.get('stories')
        rooms=data.get('rooms'); due_date=data.get('due_date'); latpen=data.get('latpen')
        serv_chg=data.get('serv_chg')
        if not all([land, name,location,stories,rooms,due_date,latpen,serv_chg]):
            return JsonResponse({'message':'All fields are required'}, status=400)
        Plot.objects.create(land=land,name=name,location=location,stories=stories,rooms=rooms,due_date=due_date,latepen=latpen,serv_chg=serv_chg)
        return JsonResponse({'message':'Plot details saved'}, status=200)
    except Exception as e:
        print('Failed to add plot: ', e)
        return JsonResponse({'message':'Failed to save plot data'}, status=500)

#add tenants details
@csrf_exempt
def add_tenant(request):
    if request.method != 'POST':
        return JsonResponse({'message':'Bad request'}, status=400)
    data = json.loads(request.body)
    land = data.get('land')
    plot_name = (data.get('plot') or '').strip()
    plot_obj = Plot.objects.filter(name__iexact=plot_name, land=land).first()
    print(f'Plot name: {plot_name}')
    if not plot_obj:
        return JsonResponse({'message': f'Plot "{plot_name}" not found'}, status=404)
    plt=plot_obj.id
    fname=data.get('fname'); sname=data.get('sname'); id_num=data.get('id_num'); phone=data.get('phone')
    room=data.get('room'); room_t=data.get('room_t'); land=land; plot=plt; rate=data.get('rate'); rent=data.get('rent')
    pas='Jd'+phone[4:8]+'k'
    check_p = Tenant.objects.filter(plot=plt,room=room).first()
    if check_p:
        return JsonResponse({'message':'The room is occupied'}, status=500)
    try:
        with transaction.atomic():
            tnt = Tenant.objects.create(land=land,plot=plot_obj,fname=fname,sname=sname,id_num=id_num,phone=phone,room=room,room_t=room_t,password=make_password(pas))
            TenRead.objects.create(tenant=tnt,land=land,prev=0,cur=0,rate=rate)
            TenRent.objects.create(tenant=tnt,land=land,rent=rent,serv_chg=plot_obj.serv_chg)
            TenDraft.objects.create(tenant=tnt,land=land,plot=plt,prev=0,cur=0,rate=rate)
            TenBill.objects.create(tenant=tnt,land=land,plot=plt,prev=0,cur=0,rate=rate,b_cd=0,paid=0)
        return JsonResponse({'message':'Tenant added successifully'}, status=200)
    except Exception as e:
        print('Failed to add tenant: ', e)
        return JsonResponse({'message':'Failed to add tenant'}, status = 500)

@csrf_exempt
def land_login(request):
    try:
        data = json.loads(request.body)
        email = data.get('email')
        password = data.get('password')
        if not email or not password:
            return JsonResponse({'message': 'Email and Password are required'}, status=400)
        user = Landlord.objects.filter(email=email).first()
        if not user or not check_password(password, user.password):
            return JsonResponse({'message': 'Invalid credentials'}, status=401)
        code = str(random.randint(100000, 999999))
        user.otp = code
        user.otp_expiry = timezone.now() + timedelta(minutes=5)
        user.save()
        send_bulk_sms([{'phone': user.phone, 'message': f"Your OTP is {code}. Valid for 5 minutes."}])
        return JsonResponse({'message': 'OTP sent', 'email': user.email}, status=200)
    except Exception as e:
        return JsonResponse({'message': str(e)}, status=500)

@csrf_exempt
def verify_otp(request):
    try:
        data = json.loads(request.body)
        email = data.get('email')
        otp = str(data.get('otp', '')).strip()
        if not email or not otp:
            return JsonResponse({'message': 'Email and OTP are required'}, status=400)
        user = Landlord.objects.filter(email=email).first()
        if not user or str(user.otp) != otp:
            return JsonResponse({'message': 'Invalid OTP'}, status=400)
        if not user.otp_expiry:
            return JsonResponse({'message': 'OTP expired'}, status=400)
        now = timezone.now().replace(tzinfo=None) if timezone.is_naive(user.otp_expiry) else timezone.now()
        if now > user.otp_expiry:
            return JsonResponse({'message': 'OTP expired'}, status=400)
        user.otp = None
        user.otp_expiry = None
        user.save()
        return JsonResponse({'message': 'Login successful', 'user_id': user.id}, status=200)
    except Exception as e:
        return JsonResponse({'message': str(e)}, status=500)


#===============fetch data====================================
#fetch plots
@csrf_exempt
def read_plot(request, landlord):
    if request.method != 'GET':
        return JsonResponse({'message':'Bad request'}, status=400)
    try:
       result = Plot.objects.filter(land=landlord)
       data = list(result.values('id','name','location','stories','rooms','due_date','latepen','serv_chg'))
       return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to load plots: ', e)
        return JsonResponse({'message':'Failed to load plots'}, status=500)

#fetch tenants
@csrf_exempt
def read_tenants(request, landlord):
    if request.method != 'GET':
        return JsonResponse({'message':'Bad request'}, status=400)
    try:
        tenant = Tenant.objects.filter(land=landlord)
        data = list(tenant.values('id','fname','sname','id_num','phone','room','room_t','plot','plot__name'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to load tenants', e)
        return JsonResponse({'message':'Failed to load tenants'}, status = 500)

#read draft readings
@csrf_exempt
def read_draft(request, landlord):
    if request.method != 'GET':
        return JsonResponse({'message':'Bad request'}, status = 400)
    try:
        result = TenDraft.objects.filter(land = landlord)
        data = list(result.values('id','tenant','prev','cur','rate','tenant__fname','tenant__sname','tenant__plot__name','tenant__room'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to load draft bills', e)
        return JsonResponse({'message':'Failed to load draft bills'}, status = 500)


@csrf_exempt
def read_live_read(request, landlord):
    if request.method != 'GET':
        return JsonResponse({'message': 'Bad Request'}, status=400)
    try:
        result = TenRead.objects.filter(land=landlord).annotate(
            usage=RawSQL("usage", ()),
            bill=RawSQL("bill", ()),
        )
        data = list(result.values(
            'id','tenant', 'prev', 'cur', 'usage', 'bill',
            'tenant__fname', 'tenant__sname', 'tenant__plot__name','tenant__room'
        ))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to load readings: ', e)
        return JsonResponse({'message': 'Failed to load readings'}, status=500)


#read live bills
@csrf_exempt
def read_bills(request, landlord):
    if request.method != 'GET':
        return JsonResponse({'message':'Bad request'}, status = 400)
    try:
        result = TenBill.objects.filter(land = landlord).annotate(
            bill = RawSQL('bill', ()),
            to_pay = RawSQL('to_pay', ()),
            bal = RawSQL('bal', ()),
        )
        data = list(result.values('id','tenant','plot','prev','cur','rate','bill','b_cd','to_pay','paid','bal','tenant__fname','tenant__sname','tenant__plot__name','tenant__room'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to load bills: ', e)
        return JsonResponse({'message':'Failed to load bills'}, status = 500)



@csrf_exempt
def download_draft(request, landlord):
    if request.method != 'GET':
        return JsonResponse({'message': 'Bad request'}, status=400)
    START_ROW = 2
    COLUMNS = {'A':'tenant__plot__name','B': 'tenant__room', 'C': 'prev', 'D': None}
    try:
        fields = [f for f in COLUMNS.values() if f]
        rows = TenDraft.objects.filter(land=landlord).values(*fields)
        wb = openpyxl.load_workbook(os.path.join(settings.BASE_DIR, 'templates', 'tenread.xlsx'))
        ws = wb.active
        for i, row in enumerate(rows, start=START_ROW):
            for col, field in COLUMNS.items():
                ws[f'{col}{i}'] = row[field] if field else None
        response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="tenread.xlsx"'
        wb.save(response)
        return response
    except Exception as e:
        print('Failed to get template: ', e)
        return JsonResponse({'message': str(e)}, status=500)


@csrf_exempt
def upload_draft(request, landlord):
    if request.method != 'POST' or 'file' not in request.FILES:
        return JsonResponse({'message': 'Invalid request'}, status=400)
    START_ROW = 2
    HOUSE_COL = 'B'
    CUR_COL = 'D'
    try:
        ws = openpyxl.load_workbook(request.FILES['file'], data_only=True).active
        for r in range(START_ROW, ws.max_row + 1):
            house = ws[f'{HOUSE_COL}{r}'].value
            cur = ws[f'{CUR_COL}{r}'].value
            if house is not None and cur is not None:
                TenDraft.objects.filter(land=landlord, tenant__room=house).update(cur=cur)
        return JsonResponse({'message': 'Readings updated'})
    except Exception as e:
        print('Failed to save file: ', e)
        return JsonResponse({'message': str(e)}, status=500)


@csrf_exempt
def update_single_cur(request, pk):
    if request.method != 'POST':
        return JsonResponse({'message': 'Bad request'}, status=400)
    try:
        body = json.loads(request.body)
        TenDraft.objects.filter(id=pk).update(cur=body.get('cur'))
        return JsonResponse({'message': 'Updated'})
    except Exception as e:
        return JsonResponse({'message': str(e)}, status=500)

@csrf_exempt
def shift_readings(request, landlord):
    if request.method != 'POST':
        return JsonResponse({'message': 'Bad request'}, status=400)
    try:
        updated = TenDraft.objects.filter(land=landlord, cur__isnull=False).update(
            prev=F('cur'),
            cur=None,
        )
        return JsonResponse({'message': f'Shifted {updated} readings'})
    except Exception as e:
        print('Failed to shift readings: ', e)
        return JsonResponse({'message': str(e)}, status=500)

@csrf_exempt
def update_tenant(request, pk):
    if request.method != 'POST':
        return JsonResponse({'message': 'Bad request'}, status=400)
    data = json.loads(request.body)
    land = data.get('land')
    plot_name = (data.get('plot__name') or data.get('plot') or '').strip()
    plot_obj = Plot.objects.filter(name__iexact=plot_name, land=land).first()
    if not plot_obj:
        return JsonResponse({'message': f'Plot "{plot_name}" not found'}, status=404)
    room = data.get('room')
    if Tenant.objects.filter(plot=plot_obj, room=room).exclude(id=pk).exists():
        return JsonResponse({'message': 'The room is occupied'}, status=400)
    try:
        with transaction.atomic():
            Tenant.objects.filter(id=pk).update(
                fname=data.get('fname'),
                sname=data.get('sname'),
                id_num=data.get('id_num'),
                phone=data.get('phone'),
                plot=plot_obj,
                room=room,
                room_t=data.get('room_t'),
            )
            TenDraft.objects.filter(tenant=pk).update(plot=plot_obj.id)
            TenBill.objects.filter(tenant=pk).update(plot=plot_obj.id)
            TenRent.objects.filter(tenant=pk).update(serv_chg=plot_obj.serv_chg)
        return JsonResponse({'message': 'Tenant updated successfully'})
    except Exception as e:
        print('Failed to update tenant: ', e)
        return JsonResponse({'message': str(e)}, status=500)

@csrf_exempt
def delete_tenant(request, pk):
    if request.method != 'DELETE':
        return JsonResponse({'message': 'Bad request'}, status=400)
    try:
        with transaction.atomic():
            TenRead.objects.filter(tenant=pk).delete()
            TenRent.objects.filter(tenant=pk).delete()
            TenDraft.objects.filter(tenant=pk).delete()
            TenBill.objects.filter(tenant=pk).delete()
            Tenant.objects.filter(id=pk).delete()
        return JsonResponse({'message': 'Tenant deleted successfully'})
    except Exception as e:
        print('Failed to delete tenant: ', e)
        return JsonResponse({'message': str(e)}, status=500)


@csrf_exempt
def generate_bills(request, landlord):
    if request.method != 'POST':
        return JsonResponse({'message': 'Bad request'}, status=400)
    try:
        body = json.loads(request.body)
        tenant_ids = body.get('tenants', [])
        if not tenant_ids:
            return JsonResponse({'message': 'No tenants selected'}, status=400)

        drafts = TenDraft.objects.filter(land=landlord, tenant_id__in=tenant_ids)
        updated = 0
        with transaction.atomic():
            for d in drafts:
                updated += TenRead.objects.filter(
                    land=landlord,
                    tenant_id=d.tenant_id
                ).update(prev=d.prev, cur=d.cur)

        return JsonResponse({'message': f'Generated bills for {updated} tenants'})
    except Exception as e:
        return JsonResponse({'message': str(e)}, status=500)

@csrf_exempt
def update_paid(request, pk):
    if request.method != 'POST':
        return JsonResponse({'message': 'Bad request'}, status=400)
    try:
        amt = Decimal(str(json.loads(request.body).get('paid') or 0))
        TenBill.objects.filter(id=pk).update(paid=F('paid') + amt)
        return JsonResponse({'message': 'Saved'})
    except Exception as e:
        return JsonResponse({'message': str(e)}, status=500)

@csrf_exempt
def ten_dates(request, landlord):
    if request.method == 'GET':
        obj = TenDates.objects.filter(land_id=landlord).values('read_date', 'due_date').first()
        return JsonResponse(obj or {})
    if request.method == 'POST':
        try:
            body = json.loads(request.body)
            TenDates.objects.update_or_create(
                land_id=landlord,
                defaults={
                    'read_date': body.get('read_date'),
                    'due_date': body.get('due_date'),
                }
            )
            return JsonResponse({'message': 'Dates saved'})
        except Exception as e:
            print('Failed to add dates: ', e)
            return JsonResponse({'message': str(e)}, status=500)
    return JsonResponse({'message': 'Bad request'}, status=400)

#======================ANALYTICS DATA========================================