from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Sum, Avg, Count, Max, Q, F, FloatField, ExpressionWrapper
from django.db.models.functions import TruncMonth
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from collections import defaultdict
from functools import wraps
from datetime import date
import json
import secrets
from api.auth import agency_required
from .models import read_users, readings, Admin, Billings, BillDates
from django.http import JsonResponse, HttpResponse
from django.conf import settings
from openpyxl import load_workbook
import os
def safe(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
    return wrapper
def secured(view):
    return agency_required(safe(view))
@csrf_exempt
def login_user(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        data = json.loads(request.body)
        admin = Admin.objects.filter(username=data.get("username"), password=data.get("password")).first()
        if not admin:
            return JsonResponse({"error": "Invalid login credentials"}, status=401)
        return JsonResponse({"token": secrets.token_hex(32)})
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
@secured
def total_bill(request):
    total = Billings.objects.filter(agency=request.agency).aggregate(v=Sum('bill'))['v'] or 0
    return JsonResponse({"total_bill": round(float(total), 2)})
@secured
def penalty(request):
    total = Billings.objects.filter(agency=request.agency).aggregate(v=Sum('penalty'))['v'] or 0
    return JsonResponse({"penalty": round(float(total), 2)})
@secured
def total_bal(request):
    total = Billings.objects.filter(agency=request.agency).aggregate(v=Sum('b_cd'))['v'] or 0
    return JsonResponse({"total_bal": round(float(total), 2)})
@secured
def total_paid(request):
    total = Billings.objects.filter(agency=request.agency).aggregate(v=Sum('paid'))['v'] or 0
    return JsonResponse({"total_paid": round(float(total), 2)})
@secured
def total_units(request):
    total = Billings.objects.filter(agency=request.agency).aggregate(v=Sum('units_used'))['v'] or 0
    return JsonResponse({"total_units": round(float(total), 2)})
@secured
def total_cust(request):
    total = read_users.objects.filter(agency=request.agency).count()
    return JsonResponse({"total_cust": total})
@secured
def avg_units(request):
    avg = Billings.objects.filter(agency=request.agency).aggregate(v=Avg('units_used'))['v'] or 0
    return JsonResponse({"avg_units": round(float(avg), 2)})

@csrf_exempt
@agency_required
def bill_dates_view(request):
    row = BillDates.objects.filter(agency=request.agency).order_by("id").first()
    if not row:
        today = date.today()
        row = BillDates.objects.create(billing=today, due=today, month=today.strftime("%Y-%m"), agency=request.agency)
    if request.method == "PUT":
        try:
            data = json.loads(request.body)
            billing = date.fromisoformat(data["billing"])
            due = date.fromisoformat(data["due"])
        except (ValueError, KeyError, TypeError):
            return JsonResponse({"error": "billing and due must be valid YYYY-MM-DD dates"}, status=400)
        if due < billing:
            return JsonResponse({"error": "Pay by date cannot be before the billing date"}, status=400)
        row.billing, row.due, row.month = billing, due, billing.strftime("%Y-%m")
        row.save()
    return JsonResponse({"id": row.id, "billing": str(row.billing), "due": str(row.due), "month": row.month})


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

@require_http_methods(["GET"])
@agency_required
def download_analytics_excel(request):
    wb = load_workbook(os.path.join(settings.BASE_DIR, "templates", "summary.xlsx"))
    sheets = [
        ("Users", 2, read_users.objects.filter(agency=request.agency).order_by("id"), lambda u: [u.fname, u.sms_name, u.phone, u.metre_num, u.rate, u.group, u.parent]),
        ("Readings", 2, readings.objects.filter(agency=request.agency).order_by("user_id"), lambda r: [r.user__name, r.prev_sup, r.prev_user, r.cur_sup, r.cur_user]),
        ("Bills", 2, Billings.objects.filter(agency=request.agency).order_by("user_id"), lambda b: [b.sms_name, b.rate, b.units_used, b.bill, b.b_cd, b.penalty, b.to_pay, b.paid, b.bal]),
    ]
    for name, start_row, qs, mapper in sheets:
        ws = wb[name]
        for row, obj in enumerate(qs, start_row):
            for col, val in enumerate(mapper(obj), 1):
                ws.cell(row, col).value = val
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="analytics.xlsx"'
    wb.save(response)
    return response