import json
from decimal import Decimal
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt
from api.models import Billings, Payments, payDetails, Phones, read_users, Agency, BillDates, MpesaTransaction
from api.auth import agency_required
import os
from django.conf import settings
from openpyxl import load_workbook
import uuid
from django.http import HttpResponse, JsonResponse
import requests
from datetime import date
import re
from django.db import models
from django.utils import timezone
from django.conf import settings
from django.core.signing import TimestampSigner, SignatureExpired, BadSignature
from django.core.signing import TimestampSigner
signer = TimestampSigner()
import base64
from datetime import datetime
from decimal import Decimal
from django.db import transaction

def apply_payment(billing_id, paid, agency):
    billing = Billings.objects.select_for_update().get(id=billing_id, agency=agency)
    paid_before = billing.paid
    new_paid = Decimal(str(paid or 0))
    billing.paid = float(new_paid) + float(paid_before)
    billing.save(update_fields=['paid'])
    billing.refresh_from_db(fields=["bal"])
    Payments.objects.create(
        user_id=billing.user_id, agency=agency,
        bill=(billing.bill or 0) + (billing.b_cd or 0) + (billing.penalty or 0), paid=billing.paid
    )
    return billing
@csrf_exempt
@agency_required
def update_paid(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        data = json.loads(request.body)
        items = data if isinstance(data, list) else [data]
        with transaction.atomic():
            results = [apply_payment(i.get("id"), i.get("paid", 0), request.agency) for i in items]
        if isinstance(data, list):
            return JsonResponse({"message": "Payments updated", "count": len(results)})
        billing = results[0]
        return JsonResponse({
            "message": "Payment updated",
            "id": billing.id,
            "paid": billing.paid,
            "bal": billing.bal,
        })
    except Billings.DoesNotExist:
        return JsonResponse({"error": "Billing record not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
@csrf_exempt
@agency_required
def update_billing_penalty(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        data = json.loads(request.body)
        billing_id = data.get("id")
        action_type = (data.get("type") or "").lower()
        if not billing_id:
            return JsonResponse({"error": "Billing id is required"}, status=400)
        if action_type not in ("penalty", "discount", "reset"):
            return JsonResponse({"error": "type must be 'penalty', 'discount' or 'reset'"}, status=400)
        with transaction.atomic():
            try:
                billing = Billings.objects.select_for_update().get(id=billing_id, agency=request.agency)
            except Billings.DoesNotExist:
                return JsonResponse({"error": "Billing record not found"}, status=404)
            if action_type == "reset":
                new_penalty = Decimal("0")
            else:
                try:
                    amount = Decimal(str(data.get("amount", 0)))
                except Exception:
                    return JsonResponse({"error": "Invalid amount"}, status=400)
                amount = abs(amount)
                new_penalty = amount if action_type == "penalty" else -amount
            billing.penalty = new_penalty
            billing.save(update_fields=['penalty'])
            billing.refresh_from_db(fields=["bal"])
        return JsonResponse({
            "message": "Penalty/discount updated successfully",
            "id": billing.id,
            "penalty": float(billing.penalty),
            "bill": billing.bill,
            "b_cd": billing.b_cd,
            "paid": billing.paid,
            "bal": billing.bal
        })
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
@agency_required
def download_billings_template(request):
    try:
        template_path = os.path.join(settings.BASE_DIR, "templates", "Billings.xlsx")
        wb = load_workbook(template_path)
        ws = wb.active
        billings_data = Billings.objects.filter(agency=request.agency).order_by("user_id")
        ws.cell(row=2, column=9).value = billings_data.count()
        ws.cell(row=2, column=3).value = ''
        ws.cell(row=2, column=6).value = date.today()
        row = 6
        for billing in billings_data:
            ws.cell(row=row, column=1).value = billing.user_id
            ws.cell(row=row, column=2).value = billing.sms_name
            ws.cell(row=row, column=3).value = billing.phone
            ws.cell(row=row, column=4).value = billing.units_used
            ws.cell(row=row, column=5).value = billing.rate
            ws.cell(row=row, column=6).value = billing.bill
            ws.cell(row=row, column=7).value = billing.b_cd
            ws.cell(row=row, column=8).value = billing.penalty
            bill = billing.bill or Decimal("0")
            b_cd = billing.b_cd or Decimal("0")
            penalty = billing.penalty or Decimal("0")
            ws.cell(row=row, column=9).value = bill + b_cd + penalty
            ws.cell(row=row, column=10).value = None
            ws.cell(row=row, column=11).value = f"=I{row}-J{row}"
            row += 1
        wb.calculation.fullCalcOnLoad = True
        wb.calculation.forceFullCalc = True
        wb.calculation.calcMode = "auto"
        response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = 'attachment; filename="billings_template.xlsx"'
        wb.save(response)
        return response
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@csrf_exempt
@agency_required
def upload_billings_excel(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        file = request.FILES.get("file")
        if not file:
            return JsonResponse({"error": "No file uploaded"}, status=400)
        wb = load_workbook(file, data_only=True)
        ws = wb.active
        updated = 0
        errors = []
        with transaction.atomic():
            for row in range(6, ws.max_row + 1):
                user_id = ws.cell(row, 1).value
                paid = ws.cell(row, 10).value
                if user_id is None or paid is None:
                    continue
                try:
                    with transaction.atomic():
                        paid = Decimal(str(paid))
                        billing = Billings.objects.select_for_update().get(user_id=int(user_id), agency=request.agency)
                        billing.paid = paid
                        billing.save(update_fields=["paid"])
                        updated += 1
                        Payments.objects.create(user_id=billing.user_id,agency=request.agency,bill=(billing.bill or 0) + (billing.b_cd or 0) + (billing.penalty or 0), paid=billing.paid)
                except Exception as e:
                    errors.append(f"Row {row}: {str(e)}")
        return JsonResponse({"message": f"{updated} billing records updated successfully.", "updated_count": updated, "errors": errors[:10]})
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)






'''

def send_bulk_sms(customers):
    payload = {
        "count": len(customers),
        "smslist": [
            {
                "partnerID": settings.ADVANTA_PARTNER_ID,
                "apikey": settings.ADVANTA_API_KEY,
                "pass_type": "plain",
                "clientsmsid": i + 1,
                "mobile": c["phone"],
                "message": c["message"],
                "shortcode": settings.ADVANTA_SHORTCODE,
            }
            for i, c in enumerate(customers)
        ],
    }
    res = requests.post(settings.ADVANTA_API_URL, json=payload, timeout=30)
    try:
        return res.json()
    except ValueError:
        raise RuntimeError(f"SMS provider returned an invalid response (status {res.status_code})")


@csrf_exempt
@agency_required
def send_sms_view(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        customers = json.loads(request.body).get("customers", [])
        if not customers:
            return JsonResponse({"error": "No customers selected"}, status=400)
        advanta_res = send_bulk_sms(customers)
        successful_bill_ids = set()
        for item in advanta_res.get("responses", []):
            code = str(item.get("response-code") or item.get("respose-code") or "")
            if code == "200":
                idx = int(item.get("clientsmsid", 0)) - 1
                if 0 <= idx < len(customers):
                    successful_bill_ids.update(customers[idx].get("bill_ids", []))
        agency_id = getattr(request.agency, "id", request.agency)
        updated_count = 0
        if successful_bill_ids:
            updated_count = Billings.objects.filter(
                id__in=successful_bill_ids,
                agency=agency_id,
            ).update(
                sms_status="Sent",
                sent_date=timezone.localdate(),
            )
        return JsonResponse({
            "advanta": advanta_res,
            "updated_count": updated_count,
        })
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return JsonResponse(
            {"error": "Cannot reach the SMS provider. Check the internet connection and try again."},
            status=503,
        )
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
'''



#====================================================================================================
#====================================================================================================

def sms_balance(request):
    try:
        res = requests.post(
            "https://quicksms.advantasms.com/api/services/getbalance/",
            json={
                "apikey": settings.ADVANTA_API_KEY,
                "partnerID": settings.ADVANTA_PARTNER_ID
            },
            timeout=15
        )
        data = res.json()
        if data.get("response-code") == 200:
            return JsonResponse({"success": True, "credit": data.get("credit")})
        return JsonResponse({"success": False, "message": "Unable to retrieve balance"}, status=400)
    except requests.RequestException:
        return JsonResponse({"success": False, "message": "Advanta connection failed"}, status=502)
    
@agency_required
def bill(request):
    data = [{
        'id': b.id, 'user_id': b.user_id, 'sms_name': b.sms_name, 'phone': b.phone,
        'units_used': b.units_used, 'rate': b.rate, 'bill': b.bill, 'paid': b.paid,
        'bal': b.bal, 'b_cd': b.b_cd,
        'penalty': float(b.penalty) if b.penalty is not None else 0,
        'prev_user': b.prev_user, 'cur_user': b.cur_user,
        'grp': b.grp, 'parent': b.parent, 'gen_name': b.gen_name, 'sms_status': b.sms_status,
        'sent_date': b.sent_date
    } for b in Billings.objects.filter(agency=request.agency, bal__gt=0)]
    return JsonResponse(data, safe=False)

@csrf_exempt
def pay_hist(request):
    try:
        agency = request.GET.get('agency')
        data = list(Payments.objects.filter(agency=agency).values('id','user_id','bill','paid','month'))
        users = {u['id']:u for u in read_users.objects.filter(id__in=[p['user_id'] for p in data]).values('id','fname')}
        for row in data:
            u = users.get(row['user_id'], {})
            row.update(fname=u.get('fname'))
        return JsonResponse(data, safe=False)
    except Exception as e:
        print('Failed to read payments: ', e)
        return JsonResponse({'error':'failed'}, status=500)

FIELDS = ["method_type", "provider", "acc_num", "acc_name", "is_active"]
def payment_data(p):
    return {"id": p.pk, "agency": p.agency, "method_type": p.method_type, "provider": p.provider, "acc_num": p.acc_num, "acc_name": p.acc_name, "is_active": p.is_active}
def get_payment(request, pk=None):
    agency = request.agency
    if request.method == "GET" and pk is None:
        return JsonResponse([payment_data(p) for p in payDetails.objects.filter(agency=agency).order_by("-pk")], safe=False)
    if request.method == "POST" and pk is None:
        try:
            data = json.loads(request.body)
            if any(not str(data.get(f, "")).strip() for f in FIELDS):
                return JsonResponse({"error": "All fields are required."}, status=400)
            p = payDetails.objects.create(agency=agency, method_type=data["method_type"].strip(), provider=data["provider"].strip(), acc_num=data["acc_num"].strip(), acc_name=data["acc_name"].strip(), is_active=data["is_active"])
            return JsonResponse(payment_data(p), status=201)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid payment details."}, status=400)
    try:
        p = payDetails.objects.get(pk=pk, agency=agency)
    except payDetails.DoesNotExist:
        return JsonResponse({"error": "Payment details not found."}, status=404)
    if request.method == "DELETE":
        p.delete()
        return JsonResponse({"message": "Payment details deleted."})
    if request.method == "PUT":
        try:
            data = json.loads(request.body)
            if any(f not in data or str(data[f]).strip() == "" for f in FIELDS):
                return JsonResponse({"error": "All fields are required."}, status=400)
            p.method_type = str(data["method_type"]).strip()
            p.provider = str(data["provider"]).strip()
            p.acc_num = str(data["acc_num"]).strip()
            p.acc_name = str(data["acc_name"]).strip()
            if not isinstance(data["is_active"], bool):
                return JsonResponse({"error": "Invalid active status."}, status=400)
            p.is_active = data["is_active"]
            p.save()
            return JsonResponse(payment_data(p))
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid payment details."}, status=400)
    return JsonResponse({"error": "Method not allowed."}, status=405)
@csrf_exempt
@agency_required
def payment_list(request):
    if request.method not in ["GET", "POST"]:
        return JsonResponse({"error": "Method not allowed."}, status=405)
    return get_payment(request)
@csrf_exempt
@agency_required
def payment_detail(request, pk):
    if request.method not in ["PUT", "DELETE"]:
        return JsonResponse({"error": "Method not allowed."}, status=405)
    return get_payment(request, pk)
@agency_required
def active_pay_details(request):
    rows = payDetails.objects.filter(agency=request.agency, is_active=True).order_by("pk")
    return JsonResponse([payment_data(p) for p in rows], safe=False)

IS_BOOL = isinstance(Phones._meta.get_field("is_active"), models.BooleanField)
def flag(v):
    return str(v).strip().lower() in ("true", "t", "1")
def normalize_ke_phone(raw):
    s = re.sub(r"[\s\-()+]", "", str(raw or ""))
    if re.fullmatch(r"0[17]\d{8}", s):
        s = "254" + s[1:]
    elif re.fullmatch(r"[17]\d{8}", s):
        s = "254" + s
    return s if re.fullmatch(r"254[17]\d{8}", s) else None
def phone_data(p):
    return {"id": p.pk, "number": p.phone, "selected": flag(p.is_active)}
def err(msg, status):
    return JsonResponse({"error": msg}, status=status)
@agency_required
def list_phones(request):
    out = {}
    for p in Phones.objects.filter(agency=request.agency).order_by("pk"):
        out.setdefault(p.user_id, []).append(phone_data(p))
    return JsonResponse(out)
@csrf_exempt
@agency_required
def sync_phones(request):
    if request.method != "POST":
        return err("Method not allowed.", 405)
    try:
        data = json.loads(request.body)
    except (ValueError, TypeError):
        return err("Invalid JSON.", 400)
    user_id = data.get("user_id")
    billing = Billings.objects.filter(user_id=user_id, agency=request.agency).first()
    if not billing:
        return err("Customer not found.", 404)
    seen = {normalize_ke_phone(billing.phone)}
    rows = []
    for i in data.get("phones") or []:
        number = normalize_ke_phone(i.get("number"))
        if not number:
            return err(f"Invalid phone number: {i.get('number')}", 400)
        if number in seen:
            return err(f"Duplicate phone number: {number}", 409)
        seen.add(number)
        rows.append((i.get("id"), number, flag(i.get("selected"))))
    with transaction.atomic():
        existing = {p.pk: p for p in Phones.objects.select_for_update().filter(agency=request.agency, user_id=user_id)}
        Phones.objects.filter(pk__in=set(existing) - {r[0] for r in rows}).delete()
        for pid, number, selected in rows:
            p = existing.get(pid) or Phones(agency=request.agency, user_id=user_id)
            p.phone, p.is_active = number, (selected if IS_BOOL else str(selected).lower())
            p.save()
    return JsonResponse({"phones": [phone_data(p) for p in Phones.objects.filter(agency=request.agency, user_id=user_id).order_by("pk")]})





def _normalize_kenyan_phone(phone):
    digits = re.sub(r"\D", "", str(phone or ""))
    if digits.startswith("0") and len(digits) == 10:
        return "254" + digits[1:]
    if (digits.startswith("7") or digits.startswith("1")) and len(digits) == 9:
        return "254" + digits
    return digits


def generate_bill_link(bill_id):
    token = signer.sign(str(bill_id))
    return f"https://mwangikenya.github.io/kasaraniRes/#/view-bill/{token}"


def send_bulk_sms(customers):
    default_url = "https://bulksms.talksasa.com/api/v3/sms/send"
    raw_url = getattr(settings, "TALKSASA_API_URL", default_url)
    url = raw_url.strip().strip('"').strip("'")
    if not url or url.rstrip("/") == "https://talksasa.com":
        url = default_url

    headers = {
        "Authorization": f"Bearer {settings.TALKSASA_API_TOKEN.strip()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    responses = []
    for i, c in enumerate(customers):
        payload = {
            "recipient": _normalize_kenyan_phone(c.get("phone")),
            "sender_id": settings.TALKSASA_SENDER_ID.strip(),
            "type": "plain",
            "message": c["message"],
        }
        res = requests.post(url, json=payload, headers=headers, timeout=30)
        try:
            data = res.json()
        except ValueError:
            raise RuntimeError(f"SMS provider returned an invalid response (status {res.status_code})")

        responses.append({
            "clientsmsid": i + 1,
            "status": data.get("status"),
            "http_status": res.status_code,
            "raw": data,
        })

    return {"responses": responses}


@csrf_exempt
@agency_required
def send_sms_view(request):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    try:
        customers = json.loads(request.body).get("customers", [])
        if not customers:
            return JsonResponse({"error": "No customers selected"}, status=400)

        for c in customers:
            bill_ids = c.get("bill_ids") or ([c["bill_id"]] if c.get("bill_id") else ([c["id"]] if c.get("id") else []))
            c["bill_ids"] = bill_ids
            if bill_ids and "{{BILL_LINK}}" in c.get("message", ""):
                c["message"] = c["message"].replace("{{BILL_LINK}}", generate_bill_link(bill_ids[0]))

        talksasa_res = send_bulk_sms(customers)
        print("TALKSASA RAW RESPONSE:", talksasa_res)

        successful_bill_ids = set()
        for idx, item in enumerate(talksasa_res.get("responses", [])):
            if item.get("status") == "success" or item.get("http_status") in (200, 201):
                raw_id = item.get("clientsmsid")
                target_idx = (int(raw_id) - 1) if str(raw_id).isdigit() else idx
                if 0 <= target_idx < len(customers):
                    successful_bill_ids.update(customers[target_idx].get("bill_ids", []))

        agency_id = int(getattr(request.agency, "id", request.agency))
        updated_count = 0
        if successful_bill_ids:
            updated_count = Billings.objects.filter(
                id__in=list(successful_bill_ids),
                agency=agency_id,
            ).update(
                sms_status="Sent",
                sent_date=timezone.localdate(),
            )

        print(f"DEBUG -> bill_ids: {successful_bill_ids}, agency: {agency_id}, updated: {updated_count}")

        return JsonResponse({
            "talksasa": talksasa_res,
            "updated_count": updated_count,
        })
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return JsonResponse(
            {"error": "Cannot reach the SMS provider. Check the internet connection and try again."},
            status=503,
        )
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


def public_bill_detail(request, token):
    if request.method != "GET":
        return JsonResponse({"error": "Method not allowed"}, status=405)
    try:
        # Token stays valid for 60 days (5,184,000 seconds)
        bill_id = signer.unsign(token, max_age=5184000)
        bill = Billings.objects.get(id=bill_id)

        # Fetch agency name if available so the invoice shows the water provider's header
        agency_obj = Agency.objects.filter(id=bill.agency).first()
        agency_name = getattr(agency_obj, "name", None) or getattr(agency_obj, "agency_name", "Water Billing Statement")

        # Inside public_bill_detail in billings/views.py
        dates_obj = BillDates.objects.filter(agency=bill.agency).order_by("id").first()
        billing_date = str(dates_obj.billing) if dates_obj and dates_obj.billing else None
        due_date = str(dates_obj.due) if dates_obj and dates_obj.due else None


        # If grouped, return all meters in the group; otherwise return the single meter
        if bill.grp and str(bill.grp).strip():
            items = list(
                Billings.objects.filter(agency=bill.agency, grp=bill.grp).values(
                    "id", "sms_name","phone", "prev_user", "cur_user", "units_used",
                    "rate", "bill", "b_cd", "penalty", "to_pay", "paid", "bal"
                )
            )
        else:
            items = [{
                "id": bill.id,
                "sms_name": bill.sms_name,
                "phone": bill.phone,
                "prev_user": bill.prev_user,
                "cur_user": bill.cur_user,
                "units_used": bill.units_used,
                "rate": bill.rate,
                "bill": bill.bill,
                "b_cd": bill.b_cd,
                "penalty": bill.penalty,
                "to_pay": bill.to_pay,
                "paid": bill.paid,
                "bal": bill.bal,
            }]

        # Fetch active payment instructions for this water agency
        payments = list(
            payDetails.objects.filter(agency=bill.agency, is_active=True).values(
                "method_type", "acc_name", "acc_num", "provider"
            )
        )

        return JsonResponse({
            "agency_name": agency_name,
            "customer_name": bill.gen_name or bill.sms_name,
            "billing_date": billing_date,
            "due_date": due_date,
            "sent_date": bill.sent_date,
            "items": items,
            "payments": payments,
        })

    except SignatureExpired:
        return JsonResponse({"error": "This bill link has expired. Please contact your water provider."}, status=410)
    except (BadSignature, Billings.DoesNotExist):
        return JsonResponse({"error": "Invalid or broken bill link."}, status=404)


import base64
import json
import traceback
from decimal import Decimal
from zoneinfo import ZoneInfo
import requests
from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from api.models import Billings, Payments, MpesaTransaction

MPESA_BASE = (
    "https://" + "sandbox.safaricom.co.ke"
    if getattr(settings, "MPESA_ENV", "sandbox") == "sandbox"
    else "https://" + "api.safaricom.co.ke"
)

MPESA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
}


def get_mpesa_token():
    consumer_key = settings.MPESA_CONSUMER_KEY.strip()
    consumer_secret = settings.MPESA_CONSUMER_SECRET.strip()
    if not consumer_key or not consumer_secret:
        raise RuntimeError("MPESA_CONSUMER_KEY or MPESA_CONSUMER_SECRET is missing in Render settings")

    res = requests.get(
        f"{MPESA_BASE}/oauth/v1/generate?grant_type=client_credentials",
        auth=(consumer_key, consumer_secret),
        headers=MPESA_HEADERS,
        timeout=20,
    )
    if not res.ok:
        raise RuntimeError(f"Safaricom OAuth HTTP {res.status_code}: {res.text[:200]}")
    return res.json()["access_token"]


def _generate_mpesa_password():
    shortcode = settings.MPESA_SHORTCODE.strip() or "174379"
    passkey = settings.MPESA_PASSKEY.strip()
    nairobi_now = timezone.localtime(timezone.now(), ZoneInfo("Africa/Nairobi"))
    timestamp = nairobi_now.strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(f"{shortcode}{passkey}{timestamp}".encode()).decode()
    return shortcode, password, timestamp


def _finalize_mpesa_payment(tx, receipt, paid_amount, result_desc="The service request is processed successfully."):
    if tx.status == "Completed":
        return

    # 1. Always persist the confirmed M-Pesa receipt first so it never rolls back
    tx.status = "Completed"
    tx.mpesa_receipt = str(receipt or "")
    tx.result_desc = result_desc
    tx.save()

        # 2. Update Billings and log into Payments
    try:
            with transaction.atomic():
                billing = Billings.objects.select_for_update().get(id=tx.bill_id)
                billing.paid = float(paid_amount) + float(billing.paid or 0)
                billing.save(update_fields=["paid"])
                billing.refresh_from_db(fields=["bal"])

                total_bill = (
                    Decimal(str(billing.bill or 0))
                    + Decimal(str(billing.b_cd or 0))
                    + Decimal(str(billing.penalty or 0))
                )

                phone = billing.phone; paid = billing.paid; bal=billing.bal; name=billing.sms_name
                send_bulk_sms([{'phone':phone,'message':f'Confirmed. Your payment of Ksh.{paid_amount} has been recieved. Paid Ksh.{paid}, Bal Ksh.{bal}\nRef.{receipt}. Thank you.'}])
                Payments.objects.create(
                    user_id=billing.user_id,
                    agency=billing.agency,
                    bill=total_bill,
                    paid=Decimal(str(billing.paid)),
                    month=timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M:%S"),
                )
    except Exception as e:
            print(f"FINALIZE BILLING ERROR for bill_id={tx.bill_id}: {e}")
            traceback.print_exc()



@csrf_exempt
def initiate_stk_push(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        data = json.loads(request.body)
        bill_id = data.get("bill_id")
        phone = _normalize_kenyan_phone(data.get("phone"))
        amount = int(float(data.get("amount", 0)))

        if not bill_id or not phone or amount < 1:
            return JsonResponse({"error": "Valid bill_id, phone, and amount (>= 1) required"}, status=400)

        billing = Billings.objects.get(id=bill_id)
        shortcode, password, timestamp = _generate_mpesa_password()

        payload = {
            "BusinessShortCode": shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": amount,
            "PartyA": phone,
            "PartyB": shortcode,
            "PhoneNumber": phone,
            "CallBackURL": settings.MPESA_CALLBACK_URL.strip(),
            "AccountReference": f"BILL-{billing.user_id}",
            "TransactionDesc": "Water Bill Payment",
        }

        token = get_mpesa_token()
        res = requests.post(
            f"{MPESA_BASE}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={**MPESA_HEADERS, "Authorization": f"Bearer {token}"},
            timeout=30,
        )
        res_data = res.json()

        if res.status_code == 200 and res_data.get("ResponseCode") == "0":
            MpesaTransaction.objects.create(
                bill_id=billing.id,
                agency=billing.agency,
                phone=phone,
                amount=Decimal(str(amount)),
                checkout_request_id=res_data["CheckoutRequestID"],
                merchant_request_id=res_data.get("MerchantRequestID"),
                status="Pending",
            )
            return JsonResponse({
                "message": "STK Push sent. Check your phone to enter M-Pesa PIN.",
                "checkout_request_id": res_data["CheckoutRequestID"],
            })

        return JsonResponse(
            {"error": res_data.get("errorMessage") or res_data.get("ResponseDescription") or "STK Push failed", "raw": res_data},
            status=400,
        )
    except Billings.DoesNotExist:
        return JsonResponse({"error": "Bill not found"}, status=404)
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)}, status=500)


@csrf_exempt
def mpesa_callback(request):
    if request.method != "POST":
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
    try:
        body = json.loads(request.body)
        print("MPESA CALLBACK PAYLOAD:", json.dumps(body))
        stk = body.get("Body", {}).get("stkCallback", {})
        checkout_id = stk.get("CheckoutRequestID")
        result_code = stk.get("ResultCode")
        result_desc = stk.get("ResultDesc")

        tx = MpesaTransaction.objects.filter(checkout_request_id=checkout_id).first()
        if not tx:
            return JsonResponse({"ResultCode": 0, "ResultDesc": "Transaction not found"})

        if result_code == 0:
            items = {i["Name"]: i.get("Value") for i in stk.get("CallbackMetadata", {}).get("Item", [])}
            paid_amount = Decimal(str(items.get("Amount", tx.amount)))
            receipt = items.get("MpesaReceiptNumber", "")
            _finalize_mpesa_payment(tx, receipt, paid_amount, result_desc)
        elif tx.status == "Pending":
            tx.status = "Failed"
            tx.result_desc = result_desc
            tx.save()

        return JsonResponse({"ResultCode": 0, "ResultDesc": "Success"})
    except Exception:
        traceback.print_exc()
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Handled"})


def check_mpesa_status(request, checkout_id):
    tx = MpesaTransaction.objects.filter(checkout_request_id=checkout_id).first()
    if not tx:
        return JsonResponse({"error": "Not found"}, status=404)

    # Self-healing fallback: query Safaricom STK Push Query API if still Pending
    if tx.status == "Pending":
        try:
            shortcode, password, timestamp = _generate_mpesa_password()
            token = get_mpesa_token()
            res = requests.post(
                f"{MPESA_BASE}/mpesa/stkpushquery/v1/query",
                json={
                    "BusinessShortCode": shortcode,
                    "Password": password,
                    "Timestamp": timestamp,
                    "CheckoutRequestID": checkout_id,
                },
                headers={**MPESA_HEADERS, "Authorization": f"Bearer {token}"},
                timeout=15,
            )
            q_data = res.json()
            result_code = str(q_data.get("ResultCode", ""))

            if result_code == "0":
                _finalize_mpesa_payment(
                    tx,
                    q_data.get("MpesaReceiptNumber", "CONFIRMED"),
                    tx.amount,
                    q_data.get("ResultDesc", "Payment confirmed"),
                )
            elif result_code in ("1032", "1037", "1", "2001"):
                tx.status = "Failed"
                tx.result_desc = q_data.get("ResultDesc", "Payment failed or cancelled")
                tx.save()
        except Exception:
            traceback.print_exc()

    return JsonResponse({
        "status": tx.status,
        "receipt": tx.mpesa_receipt,
        "message": tx.result_desc,
    })