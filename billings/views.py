import base64
import json
import logging
import os
import re
from datetime import date
from decimal import Decimal
from functools import wraps
from zoneinfo import ZoneInfo
import requests
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import models, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from openpyxl import load_workbook
from api.auth import agency_required
from api.models import Agency, BillDates, Billings, MpesaTransaction, Payments, Phones, payDetails, read_users

log = logging.getLogger(__name__)
signer = TimestampSigner()
IS_BOOL = isinstance(Phones._meta.get_field("is_active"), models.BooleanField)
FIELDS = ["method_type", "provider", "acc_num", "acc_name", "is_active"]
ITEM_FIELDS = ["id", "sms_name", "phone", "prev_user", "cur_user", "units_used", "rate", "bill", "b_cd", "penalty", "to_pay", "paid", "bal"]
BILL_FIELDS = [f for f in ITEM_FIELDS if f != "to_pay"] + ["user_id", "grp", "parent", "gen_name", "sms_status", "sent_date"]
SMS_URL = "https://bulksms.talksasa.com/api/v3/sms/send"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MPESA_HOST = "sandbox" if getattr(settings, "MPESA_ENV", "sandbox") == "sandbox" else "api"
MPESA_BASE = f"https://{MPESA_HOST}.safaricom.co.ke"
MPESA_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def err(msg, status):
    return JsonResponse({"error": msg}, status=status)

def api(*methods):
    def decorate(view):
        @csrf_exempt
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in methods:
                return err("Method not allowed.", 405)
            try:
                return view(request, *args, **kwargs)
            except ObjectDoesNotExist:
                return err("Record not found", 404)
            except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError):
                log.warning("Bad request in %s", view.__name__, exc_info=True)
                return err("Invalid or missing data", 400)
            except (requests.ConnectionError, requests.Timeout):
                return err("Cannot reach the provider. Check the internet connection and try again.", 503)
            except Exception:
                log.exception("Error in %s", view.__name__)
                return err("Server error", 500)
        return wrapper
    return decorate

def money(value):
    return Decimal(str(value or 0))

def total_due(billing):
    return money(billing.bill) + money(billing.b_cd) + money(billing.penalty)

def set_paid(billing, paid):
    billing.paid = float(paid)
    billing.save(update_fields=["paid"])
    billing.refresh_from_db(fields=["bal"])
    Payments.objects.create(
        user_id=billing.user_id, agency=billing.agency, bill=total_due(billing), paid=money(paid),
        month=timezone.localtime().strftime("%Y-%m-%d %H:%M:%S"),
    )
    return billing

def apply_payment(billing_id, paid, agency):
    billing = Billings.objects.select_for_update().get(id=billing_id, agency=agency)
    return set_paid(billing, money(billing.paid) + money(paid))

@api("POST")
@agency_required
def update_paid(request):
    data = json.loads(request.body)
    with transaction.atomic():
        results = [apply_payment(i.get("id"), i.get("paid"), request.agency) for i in (data if isinstance(data, list) else [data])]
    if isinstance(data, list):
        return JsonResponse({"message": "Payments updated", "count": len(results)})
    b = results[0]
    return JsonResponse({"message": "Payment updated", "id": b.id, "paid": b.paid, "bal": b.bal})

@api("POST")
@agency_required
def update_billing_penalty(request):
    data = json.loads(request.body)
    action = str(data.get("type") or "").lower()
    signs = {"penalty": 1, "discount": -1, "reset": 0}
    if not data.get("id"):
        return err("Billing id is required", 400)
    if action not in signs:
        return err("type must be 'penalty', 'discount' or 'reset'", 400)
    with transaction.atomic():
        b = Billings.objects.select_for_update().get(id=data["id"], agency=request.agency)
        b.penalty = signs[action] * abs(money(data.get("amount"))) if signs[action] else money(0)
        b.save(update_fields=["penalty"])
        b.refresh_from_db(fields=["bal"])
    return JsonResponse({
        "message": "Penalty/discount updated successfully", "id": b.id, "penalty": float(b.penalty),
        "bill": b.bill, "b_cd": b.b_cd, "paid": b.paid, "bal": b.bal,
    })

@api("GET")
@agency_required
def download_billings_template(request):
    wb = load_workbook(os.path.join(settings.BASE_DIR, "templates", "Billings.xlsx"))
    ws = wb.active
    bills = list(Billings.objects.filter(agency=request.agency).order_by("user_id"))
    ws["C2"], ws["F2"], ws["I2"] = "", date.today(), len(bills)
    for row, b in enumerate(bills, 6):
        name = (b.sms_name or "").lstrip("=")
        values = [b.user_id, name, b.phone, b.units_used, b.rate, b.bill, b.b_cd, b.penalty, total_due(b), None, f"=I{row}-J{row}"]
        for column, value in enumerate(values, 1):
            ws.cell(row, column).value = value
    wb.calculation.fullCalcOnLoad = wb.calculation.forceFullCalc = True
    wb.calculation.calcMode = "auto"
    response = HttpResponse(content_type=XLSX)
    response["Content-Disposition"] = 'attachment; filename="billings_template.xlsx"'
    wb.save(response)
    return response

@api("POST")
@agency_required
def upload_billings_excel(request):
    file = request.FILES.get("file")
    if not file:
        return err("No file uploaded", 400)
    ws = load_workbook(file, data_only=True).active
    updated, errors = 0, []
    with transaction.atomic():
        for row in range(6, ws.max_row + 1):
            user_id, paid = ws.cell(row, 1).value, ws.cell(row, 10).value
            if user_id is None or paid is None:
                continue
            try:
                with transaction.atomic():
                    billing = Billings.objects.select_for_update().get(user_id=int(user_id), agency=request.agency)
                    set_paid(billing, money(paid))
                    updated += 1
            except Exception as e:
                errors.append(f"Row {row}: {e}")
    return JsonResponse({"message": f"{updated} billing records updated successfully.", "updated_count": updated, "errors": errors[:10]})

@api("GET")
@agency_required
def sms_balance(request):
    try:
        data = requests.post(
            "https://quicksms.advantasms.com/api/services/getbalance/",
            json={"apikey": settings.ADVANTA_API_KEY, "partnerID": settings.ADVANTA_PARTNER_ID},
            timeout=15,
        ).json()
    except requests.RequestException:
        return JsonResponse({"success": False, "message": "Advanta connection failed"}, status=502)
    if data.get("response-code") == 200:
        return JsonResponse({"success": True, "credit": data.get("credit")})
    return JsonResponse({"success": False, "message": "Unable to retrieve balance"}, status=400)

@api("GET")
@agency_required
def bill(request):
    try:
        rows = list(Billings.objects.filter(agency=request.agency, bal__gt=0).values(*BILL_FIELDS))
        for row in rows:
            row["penalty"] = float(row["penalty"] or 0)
        return JsonResponse(rows, safe=False)
    except Exception as e:
        print('Failed to fetch bills: ', e)
        return JsonResponse({'message':'failed to fetch'}, status=500)

@api("GET")
@agency_required
def pay_hist(request):
    rows = list(Payments.objects.filter(agency=request.agency).values("id", "user_id", "bill", "paid", "month"))
    names = dict(read_users.objects.filter(id__in=[r["user_id"] for r in rows]).values_list("id", "fname"))
    for row in rows:
        row["fname"] = names.get(row["user_id"])
    return JsonResponse(rows, safe=False)

def payment_data(p):
    return {"id": p.pk, "agency": p.agency, **{f: getattr(p, f) for f in FIELDS}}

def get_payment(request, pk=None):
    if request.method == "GET":
        return JsonResponse([payment_data(p) for p in payDetails.objects.filter(agency=request.agency).order_by("-pk")], safe=False)
    p = payDetails.objects.get(pk=pk, agency=request.agency) if pk else payDetails(agency=request.agency)
    if request.method == "DELETE":
        p.delete()
        return JsonResponse({"message": "Payment details deleted."})
    data = json.loads(request.body)
    if any(not str(data.get(f, "")).strip() for f in FIELDS):
        return err("All fields are required.", 400)
    if not isinstance(data["is_active"], bool):
        return err("Invalid active status.", 400)
    for f in FIELDS:
        setattr(p, f, data[f] if f == "is_active" else str(data[f]).strip())
    p.save()
    return JsonResponse(payment_data(p), status=200 if pk else 201)

@api("GET", "POST")
@agency_required
def payment_list(request):
    return get_payment(request)

@api("PUT", "DELETE")
@agency_required
def payment_detail(request, pk):
    return get_payment(request, pk)

@api("GET")
@agency_required
def active_pay_details(request):
    rows = payDetails.objects.filter(agency=request.agency, is_active=True).order_by("pk")
    return JsonResponse([payment_data(p) for p in rows], safe=False)

def flag(v):
    return str(v).strip().lower() in ("true", "t", "1")

def normalize_ke_phone(raw):
    s = re.sub(r"[\s\-()+]", "", str(raw or ""))
    if re.fullmatch(r"0?[17]\d{8}", s):
        s = "254" + s[-9:]
    return s if re.fullmatch(r"254[17]\d{8}", s) else None

def _normalize_kenyan_phone(phone):
    digits = re.sub(r"\D", "", str(phone or ""))
    return normalize_ke_phone(digits) or digits

def phone_data(p):
    return {"id": p.pk, "number": p.phone, "selected": flag(p.is_active)}

@api("GET")
@agency_required
def list_phones(request):
    out = {}
    for p in Phones.objects.filter(agency=request.agency).order_by("pk"):
        out.setdefault(p.user_id, []).append(phone_data(p))
    return JsonResponse(out)

@api("POST")
@agency_required
def sync_phones(request):
    data = json.loads(request.body)
    user_id = data.get("user_id")
    billing = Billings.objects.filter(user_id=user_id, agency=request.agency).first()
    if not billing:
        return err("Customer not found.", 404)
    seen, rows = {normalize_ke_phone(billing.phone)}, []
    for i in data.get("phones") or []:
        number = normalize_ke_phone(i.get("number"))
        if not number:
            return err(f"Invalid phone number: {i.get('number')}", 400)
        if number in seen:
            return err(f"Duplicate phone number: {number}", 409)
        seen.add(number)
        rows.append((i.get("id"), number, flag(i.get("selected"))))
    with transaction.atomic():
        phones = Phones.objects.filter(agency=request.agency, user_id=user_id)
        existing = {p.pk: p for p in phones.select_for_update()}
        Phones.objects.filter(pk__in=set(existing) - {r[0] for r in rows}).delete()
        for pid, number, selected in rows:
            p = existing.get(pid) or Phones(agency=request.agency, user_id=user_id)
            p.phone, p.is_active = number, selected if IS_BOOL else str(selected).lower()
            p.save()
    return JsonResponse({"phones": [phone_data(p) for p in phones.order_by("pk")]})

def generate_bill_link(bill_id):
    return f"https://mwangikenya.github.io/kasaraniRes/#/view-bill/{signer.sign(str(bill_id))}"

def send_bulk_sms(customers):
    url = getattr(settings, "TALKSASA_API_URL", SMS_URL).strip().strip("\"'")
    if not url or url.rstrip("/") == "https://talksasa.com":
        url = SMS_URL
    headers = {"Authorization": f"Bearer {settings.TALKSASA_API_TOKEN.strip()}", "Accept": "application/json"}
    responses = []
    for number, c in enumerate(customers, 1):
        payload = {
            "recipient": _normalize_kenyan_phone(c.get("phone")), "sender_id": settings.TALKSASA_SENDER_ID.strip(),
            "type": "plain", "message": c["message"],
        }
        try:
            res = requests.post(url, json=payload, headers=headers, timeout=30)
            data, code = res.json(), res.status_code
        except (requests.RequestException, ValueError):
            log.exception("SMS failed")
            data, code = {}, None
        responses.append({"clientsmsid": number, "status": data.get("status"), "http_status": code, "raw": data})
    if responses and all(r["http_status"] is None for r in responses):
        raise requests.ConnectionError("SMS provider unreachable")
    return {"responses": responses}

@api("POST")
@agency_required
def send_sms_view(request):
    customers = json.loads(request.body).get("customers", [])
    if not customers:
        return err("No customers selected", 400)
    owned = set(Billings.objects.filter(agency=request.agency).values_list("id", flat=True))
    for c in customers:
        ids = c.get("bill_ids") or [c.get("bill_id") or c.get("id")]
        c["bill_ids"] = [int(i) for i in ids if i and int(i) in owned]
        if c["bill_ids"] and "{{BILL_LINK}}" in c.get("message", ""):
            c["message"] = c["message"].replace("{{BILL_LINK}}", generate_bill_link(c["bill_ids"][0]))
    result = send_bulk_sms(customers)
    sent = {
        i for c, r in zip(customers, result["responses"])
        if r["status"] == "success" or r["http_status"] in (200, 201) for i in c["bill_ids"]
    }
    count = Billings.objects.filter(id__in=sent, agency=request.agency).update(sms_status="Sent", sent_date=timezone.localdate())
    return JsonResponse({"talksasa": result, "updated_count": count})

@api("GET")
def public_bill_detail(request, token):
    try:
        b = Billings.objects.get(id=signer.unsign(token, max_age=5184000))
    except SignatureExpired:
        return err("This bill link has expired. Please contact your water provider.", 410)
    except (BadSignature, Billings.DoesNotExist):
        return err("Invalid or broken bill link.", 404)
    agency = Agency.objects.filter(id=b.agency).first()
    dates = BillDates.objects.filter(agency=b.agency).order_by("id").first()
    group = {"grp": b.grp} if str(b.grp or "").strip() else {"id": b.id}
    payments = payDetails.objects.filter(agency=b.agency, is_active=True)
    return JsonResponse({
        "agency_name": getattr(agency, "name", None) or "Water Billing Statement",
        "customer_name": b.gen_name or b.sms_name,
        "billing_date": str(dates.billing) if dates and dates.billing else None,
        "due_date": str(dates.due) if dates and dates.due else None,
        "sent_date": b.sent_date,
        "items": list(Billings.objects.filter(agency=b.agency, **group).values(*ITEM_FIELDS)),
        "payments": list(payments.values("method_type", "acc_name", "acc_num", "provider")),
    })

def get_mpesa_token():
    key, secret = settings.MPESA_CONSUMER_KEY.strip(), settings.MPESA_CONSUMER_SECRET.strip()
    if not key or not secret:
        raise RuntimeError("MPESA_CONSUMER_KEY or MPESA_CONSUMER_SECRET is missing")
    res = requests.get(f"{MPESA_BASE}/oauth/v1/generate?grant_type=client_credentials", auth=(key, secret), headers=MPESA_HEADERS, timeout=20)
    if not res.ok:
        raise RuntimeError(f"Safaricom OAuth HTTP {res.status_code}: {res.text[:200]}")
    return res.json()["access_token"]

def _generate_mpesa_password():
    shortcode = settings.MPESA_SHORTCODE.strip() or "174379"
    timestamp = timezone.localtime(timezone.now(), ZoneInfo("Africa/Nairobi")).strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(f"{shortcode}{settings.MPESA_PASSKEY.strip()}{timestamp}".encode()).decode()
    return shortcode, password, timestamp

def mpesa_post(path, payload):
    shortcode, password, timestamp = _generate_mpesa_password()
    return requests.post(
        f"{MPESA_BASE}{path}",
        json={"BusinessShortCode": shortcode, "Password": password, "Timestamp": timestamp, **payload},
        headers={**MPESA_HEADERS, "Authorization": f"Bearer {get_mpesa_token()}"},
        timeout=30,
    )

def _finalize_mpesa_payment(tx, receipt, paid_amount, result_desc="The service request is processed successfully."):
    with transaction.atomic():
        locked = MpesaTransaction.objects.select_for_update().get(pk=tx.pk)
        if locked.status == "Completed":
            return
        billing = Billings.objects.get(id=locked.bill_id)
        billing = apply_payment(billing.id, paid_amount, billing.agency)
        locked.status, locked.mpesa_receipt, locked.result_desc = "Completed", str(receipt or ""), result_desc
        locked.save()
    message = f"Confirmed. Your payment of Ksh.{paid_amount} has been received. Paid Ksh.{billing.paid}, Bal Ksh.{billing.bal}\nRef.{receipt}. Thank you."
    try:
        send_bulk_sms([{"phone": billing.phone, "message": message}])
    except Exception:
        log.exception("Confirmation SMS failed")

def mark_failed(tx, result_desc):
    MpesaTransaction.objects.filter(pk=tx.pk, status="Pending").update(status="Failed", result_desc=result_desc)

def confirm_mpesa_payment(tx):
    data = mpesa_post("/mpesa/stkpushquery/v1/query", {"CheckoutRequestID": tx.checkout_request_id}).json()
    code = str(data.get("ResultCode", ""))
    if code == "0":
        _finalize_mpesa_payment(tx, tx.mpesa_receipt or "CONFIRMED", tx.amount, data.get("ResultDesc", "Payment confirmed"))
    elif code in ("1", "1032", "1037", "2001"):
        mark_failed(tx, data.get("ResultDesc", "Payment failed or cancelled"))

@api("POST")
def initiate_stk_push(request):
    data = json.loads(request.body)
    bill_id, phone = data.get("bill_id"), _normalize_kenyan_phone(data.get("phone"))
    amount = int(float(data.get("amount", 0)))
    if not bill_id or not phone or amount < 1:
        return err("Valid bill_id, phone, and amount (>= 1) required", 400)
    billing = Billings.objects.get(id=bill_id)
    res = mpesa_post("/mpesa/stkpush/v1/processrequest", {
        "TransactionType": "CustomerPayBillOnline", "Amount": amount, "PartyA": phone, "PhoneNumber": phone,
        "PartyB": _generate_mpesa_password()[0], "CallBackURL": settings.MPESA_CALLBACK_URL.strip(),
        "AccountReference": f"BILL-{billing.user_id}", "TransactionDesc": "Water Bill Payment",
    })
    body = res.json()
    if res.status_code != 200 or body.get("ResponseCode") != "0":
        return err(body.get("errorMessage") or body.get("ResponseDescription") or "STK Push failed", 400)
    MpesaTransaction.objects.create(
        bill_id=billing.id, agency=billing.agency, phone=phone, amount=amount, status="Pending",
        checkout_request_id=body["CheckoutRequestID"], merchant_request_id=body.get("MerchantRequestID"),
    )
    return JsonResponse({"message": "STK Push sent. Check your phone to enter M-Pesa PIN.", "checkout_request_id": body["CheckoutRequestID"]})

@csrf_exempt
def mpesa_callback(request):
    if request.method != "POST":
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
    try:
        stk = json.loads(request.body).get("Body", {}).get("stkCallback", {})
        tx = MpesaTransaction.objects.filter(checkout_request_id=stk.get("CheckoutRequestID")).first()
        if not tx:
            return JsonResponse({"ResultCode": 0, "ResultDesc": "Transaction not found"})
        if stk.get("ResultCode") == 0:
            items = {i["Name"]: i.get("Value") for i in stk.get("CallbackMetadata", {}).get("Item", [])}
            tx.mpesa_receipt = str(items.get("MpesaReceiptNumber", ""))
            tx.save(update_fields=["mpesa_receipt"])
            confirm_mpesa_payment(tx)
        else:
            mark_failed(tx, stk.get("ResultDesc"))
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Success"})
    except Exception:
        log.exception("M-Pesa callback failed")
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Handled"})

@api("GET")
def check_mpesa_status(request, checkout_id):
    tx = MpesaTransaction.objects.filter(checkout_request_id=checkout_id).first()
    if not tx:
        return err("Not found", 404)
    if tx.status == "Pending":
        try:
            confirm_mpesa_payment(tx)
        except Exception:
            log.exception("M-Pesa status query failed")
        tx.refresh_from_db()
    return JsonResponse({"status": tx.status, "receipt": tx.mpesa_receipt, "message": tx.result_desc})