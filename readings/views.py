from django.http import JsonResponse, HttpResponse
from api.models import readings, read_users, live_read, ReadingsHist
from api.auth import agency_required
import json
from django.views.decorators.csrf import csrf_exempt
import os
from django.conf import settings
from openpyxl import load_workbook
import pandas as pd
from django.views.decorators.http import require_POST
from django.db.models import F
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

@agency_required
def read_data(request):
    try:
        data = list(readings.objects.filter(agency=request.agency).values('id', 'user_id', 'prev_user', 'prev_sup', 'cur_user', 'cur_sup', 'img_url'))
        users = {u['id']: u for u in read_users.objects.filter(id__in=[r['user_id'] for r in data]).values('id', 'fname')}
        for row in data:
            u = users.get(row['user_id'], {})
            row.update(fname=u.get('fname'), phone=u.get('phone'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


def live_readings(request):
    try:
        agency = request.GET.get('agency')
        data = list(live_read.objects.filter(agency=agency).values('id','user_id', 'prev_user', 'prev_sup', 'cur_user', 'cur_sup'))
        users = {u['id']: u for u in read_users.objects.filter(id__in=[r['user_id'] for r in data]).values('id', 'fname')}
        for row in data:
            u = users.get(row['user_id'], {})
            row.update(fname=u.get('fname'), phone=u.get('phone'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to get live data: ', e)
        return JsonResponse({"error": str(e)}, status=500)

def read_hist(request):
    try:
        agency = request.GET.get('agency')
        data = list(ReadingsHist.objects.filter(agency=agency).values('id','user_id','prev_user','prev_sup','cur_user','cur_sup','month'))
        users = {u['id']:u for u in read_users.objects.filter(id__in=[r['user_id'] for r in data]).values('id','fname')}
        for row in data:
            u = users.get(row['user_id'], {})
            row.update(fname=u.get('fname'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to read readings hist: ', e)
        return JsonResponse({'error':str(e)}, status=500)

@csrf_exempt
@agency_required
def submit_new_reading(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        data = json.loads(request.body)
        updates = data if isinstance(data, list) else [data]
        agency = request.agency
        for item in updates:
            reading = readings.objects.get(user_id=item["user_id"], agency=agency)
            prev_user = item.get("prev_user")
            prev_sup = item.get("prev_sup")
            cur_user = item.get("cur_user")
            cur_sup = item.get("cur_sup")
            if prev_user is not None:
                prev_user = int(prev_user)
                reading.prev_user = prev_user
            if prev_sup is not None:
                prev_sup = int(prev_sup)
                reading.prev_sup = prev_sup
            if cur_user is not None:
                cur_user = int(cur_user)
                reading.cur_user = cur_user
            if cur_sup is not None:
                reading.cur_sup = cur_sup
            reading.save()
        return JsonResponse({"message": "Saved successfully"})
    except readings.DoesNotExist:
        return JsonResponse({"error": "Reading not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
    
@csrf_exempt
@agency_required
def gen_live_bills(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    try:
        data = json.loads(request.body)
        updates = data if isinstance(data, list) else [data]
        agency = request.agency
        for item in updates:
            user_id = item.get('user_id')
            live_bill = live_read.objects.get(user_id=user_id, agency=agency)
            live_bill.prev_user = item.get('prev_user')
            live_bill.prev_sup = item.get('prev_sup')
            live_bill.cur_user = item.get('cur_user')
            live_bill.cur_sup = item.get('cur_sup')
            live_bill.save()
        return JsonResponse({'message': 'Bills generated successfully'})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@agency_required
def download_readings_template(request, start_row=4, col_map={"user_id": "A", "fname": "B", "prev_user": "C", "prev_sup": "D"}):
    try:
        wb = load_workbook(os.path.join(settings.BASE_DIR, "templates", "readings_template.xlsx"))
        ws = wb.active
        users = dict(read_users.objects.values_list("id", "fname"))
        rows = readings.objects.filter(agency=request.agency).values("user_id", "prev_user", "prev_sup")
        if ws.max_row >= start_row:
            ws.delete_rows(start_row, ws.max_row - start_row + 1)
        for i, r in enumerate(rows, start_row):
            r["fname"] = users.get(r["user_id"], "")
            for field, col in col_map.items():
                ws[f"{col}{i}"] = r.get(field)
        res = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        res["Content-Disposition"] = 'attachment; filename="readings_template.xlsx"'
        wb.save(res)
        return res
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@csrf_exempt
@require_POST
@agency_required
def upload_readings_excel(request, start_row=4, col_map={"user_id": 0, "prev_user": 2, "prev_sup": 3, "cur_user": 4, "cur_sup": 5}):
    file = request.FILES.get("file")
    if not file:
        return JsonResponse({"error": "No file uploaded"}, status=400)
    try:
        df = pd.read_excel(file, header=None, skiprows=start_row - 1)
        processed, errors = 0, []
        for i, row in df.iterrows():
            uid = row[col_map["user_id"]]
            if pd.isna(uid):
                continue
            try:
                vals = {k: int(row[v]) for k, v in col_map.items() if k != "user_id" and pd.notna(row[v])}
                if "cur_user" not in vals:
                    continue
                if not readings.objects.filter(user_id=int(uid), agency=request.agency).update(**vals):
                    raise ValueError("User not found")
                processed += 1
            except Exception as e:
                errors.append(f"Row {i + start_row}: {e}")
        return JsonResponse({"message": f"{processed} updated, {len(errors)} failed", "processed_rows": processed, "errors": errors[:10]})
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@csrf_exempt
@require_POST
@agency_required
def shift_readings(request):
    readings.objects.filter(agency=request.agency, cur_user__isnull=False, cur_sup__isnull=False).update(prev_user=F("cur_user"), prev_sup=F("cur_sup"), cur_user=None, cur_sup=None, img_url=None)
    return JsonResponse({"message": "Readings shifted"})

import time
import urllib.request
@csrf_exempt
@require_POST
@agency_required
def save_meter_photo(request):
    photo = request.FILES.get("photo")
    uid = request.POST.get("user_id")
    if not photo or not uid:
        return JsonResponse({"error": "Photo and user_id required"}, status=400)
    if photo.size > 2 * 1024 * 1024:
        return JsonResponse({"error": "Max image size is 2MB"}, status=400)
    try:
        reading = readings.objects.get(user_id=uid, agency=request.agency)
        path = f"{request.agency}/{uid}.jpg"
        base = settings.SUPABASE_URL.rstrip("/")
        upload_url = f"{base}/storage/v1/object/{settings.SUPABASE_BUCKET}/{path}"
        req = urllib.request.Request(upload_url, data=photo.read(), method="POST", headers={"Authorization": f"Bearer {settings.SUPABASE_SERVICE_KEY}", "apikey": settings.SUPABASE_SERVICE_KEY, "Content-Type": photo.content_type or "image/jpeg", "x-upsert": "true"})
        with urllib.request.urlopen(req):
            pass
        reading.img_url = f"{base}/storage/v1/object/public/{settings.SUPABASE_BUCKET}/{path}?t={int(time.time())}"
        reading.save()
        return JsonResponse({"message": "Photo saved"})
    except readings.DoesNotExist:
        return JsonResponse({"error": "Reading not found"}, status=404)
    except Exception as e:
        print('Failed to add photo: ', e)
        return JsonResponse({"error": str(e)}, status=500)
