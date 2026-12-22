import json
import os
import time
import urllib.request
from functools import wraps
import pandas as pd
from django.conf import settings
from django.db.models import F
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from openpyxl import load_workbook
from api.auth import agency_required
from api.models import ReadingsHist, live_read, read_users, readings

FIELDS = ("prev_user", "prev_sup", "cur_user", "cur_sup")

def error(message, status=500):
    return JsonResponse({"error": str(message)}, status=status)

def handle_errors(log=None):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            try:
                return view(*args, **kwargs)
            except readings.DoesNotExist:
                return error("Reading not found", 404)
            except Exception as e:
                if log:
                    print(log, e)
                return error(e)
        return wrapper
    return decorator

def get_updates(request):
    data = json.loads(request.body)
    return data if isinstance(data, list) else [data]

def readings_response(queryset, *fields, **extra):
    rows = list(queryset.values("id", "user_id", *FIELDS, *fields))
    user_ids = [row["user_id"] for row in rows]
    names = dict(read_users.objects.filter(id__in=user_ids).values_list("id", "fname"))
    for row in rows:
        row.update(fname=names.get(row["user_id"]), **extra)
    return JsonResponse(rows, safe=False)

@agency_required
@handle_errors()
def read_data(request):
    queryset = readings.objects.filter(agency=request.agency)
    return readings_response(queryset, "img_url", phone=None)

@handle_errors("Failed to get live data: ")
def live_readings(request):
    queryset = live_read.objects.filter(agency=request.GET.get("agency"))
    return readings_response(queryset, phone=None)

@handle_errors("Failed to read readings hist: ")
def read_hist(request):
    queryset = ReadingsHist.objects.filter(agency=request.GET.get("agency"))
    return readings_response(queryset, "month")

@csrf_exempt
@agency_required
@handle_errors()
def submit_new_reading(request):
    if request.method != "POST":
        return error("Invalid request", 400)
    for item in get_updates(request):
        reading = readings.objects.get(user_id=item["user_id"], agency=request.agency)
        for field in FIELDS:
            value = item.get(field)
            if value is not None:
                setattr(reading, field, value if field == "cur_sup" else int(value))
        reading.save()
    return JsonResponse({"message": "Saved successfully"})

@csrf_exempt
@agency_required
@handle_errors()
def gen_live_bills(request):
    if request.method != "POST":
        return error("Method not allowed", 405)
    for item in get_updates(request):
        live_bill = live_read.objects.get(user_id=item.get("user_id"), agency=request.agency)
        for field in FIELDS:
            setattr(live_bill, field, item.get(field))
        live_bill.save()
    return JsonResponse({"message": "Bills generated successfully"})

@agency_required
@handle_errors()
def download_readings_template(
    request, start_row=4, col_map={"user_id": "A", "fname": "B", "prev_user": "C", "prev_sup": "D"}
):
    wb = load_workbook(os.path.join(settings.BASE_DIR, "templates", "readings_template.xlsx"))
    ws = wb.active
    names = dict(read_users.objects.values_list("id", "fname"))
    rows = readings.objects.filter(agency=request.agency).values("user_id", "prev_user", "prev_sup")
    if ws.max_row >= start_row:
        ws.delete_rows(start_row, ws.max_row - start_row + 1)
    for i, row in enumerate(rows, start_row):
        row["fname"] = names.get(row["user_id"], "")
        for field, col in col_map.items():
            ws[f"{col}{i}"] = row.get(field)
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="readings_template.xlsx"'
    wb.save(response)
    return response

@csrf_exempt
@require_POST
@agency_required
@handle_errors()
def upload_readings_excel(
    request,
    start_row=4,
    col_map={"user_id": 0, "prev_user": 2, "prev_sup": 3, "cur_user": 4, "cur_sup": 5},
):
    file = request.FILES.get("file")
    if not file:
        return error("No file uploaded", 400)
    df = pd.read_excel(file, header=None, skiprows=start_row - 1)
    processed, errors = 0, []
    for i, row in df.iterrows():
        uid = row[col_map["user_id"]]
        if pd.isna(uid):
            continue
        try:
            values = {
                field: int(row[col])
                for field, col in col_map.items()
                if field != "user_id" and pd.notna(row[col])
            }
            if "cur_user" not in values:
                continue
            queryset = readings.objects.filter(user_id=int(uid), agency=request.agency)
            if not queryset.update(**values):
                raise ValueError("User not found")
            processed += 1
        except Exception as e:
            errors.append(f"Row {i + start_row}: {e}")
    return JsonResponse({
        "message": f"{processed} updated, {len(errors)} failed",
        "processed_rows": processed,
        "errors": errors[:10],
    })

@csrf_exempt
@require_POST
@agency_required
def shift_readings(request):
    readings.objects.filter(
        agency=request.agency, cur_user__isnull=False, cur_sup__isnull=False
    ).update(
        prev_user=F("cur_user"), prev_sup=F("cur_sup"), cur_user=None, cur_sup=None, img_url=None
    )
    return JsonResponse({"message": "Readings shifted"})

@csrf_exempt
@require_POST
@agency_required
@handle_errors("Failed to add photo: ")
def save_meter_photo(request):
    photo = request.FILES.get("photo")
    uid = request.POST.get("user_id")
    if not photo or not uid:
        return error("Photo and user_id required", 400)
    if photo.size > 2 * 1024 * 1024:
        return error("Max image size is 2MB", 400)
    reading = readings.objects.get(user_id=uid, agency=request.agency)
    base = settings.SUPABASE_URL.rstrip("/")
    path = f"{settings.SUPABASE_BUCKET}/{request.agency}/{uid}.jpg"
    headers = {
        "Authorization": f"Bearer {settings.SUPABASE_SERVICE_KEY}",
        "apikey": settings.SUPABASE_SERVICE_KEY,
        "Content-Type": photo.content_type or "image/jpeg",
        "x-upsert": "true",
    }
    upload = urllib.request.Request(
        f"{base}/storage/v1/object/{path}", data=photo.read(), method="POST", headers=headers
    )
    with urllib.request.urlopen(upload):
        pass
    reading.img_url = f"{base}/storage/v1/object/public/{path}?t={int(time.time())}"
    reading.save()
    return JsonResponse({"message": "Photo saved"})