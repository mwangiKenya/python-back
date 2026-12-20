from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import json
from users.views import send_bulk_sms

@csrf_exempt
def landlord_reg(request):
    if request.method != 'POST':
        return JsonResponse({'message': 'Invalid request'}, status=405)
    try:
        data = json.loads(request.body)
        fname = data.get('fname')
        sname = data.get('sname')
        id_num = data.get('id_num')
        phone = data.get('phone')
        email = data.get('email')
        print(f'Name: {fname} {sname}, phone: {phone}, email: {email}, id: {id_num}')
        pas_t_u = phone[3:8]
        print(f'Password: {pas_t_u}')
        if phone and email:
            send_bulk_sms([{'phone':phone,'message':f'Dear {fname}, Welcome to AquaLedger. use the details below:\nUsername:{email}\nPassword:{pas_t_u}'}])
        return JsonResponse({'message': 'Account created successfully'}, status=200)
    except Exception as e:
        print('Failed to add landlord:', e)
        return JsonResponse({'message': 'Failed to add landlord'}, status=400)