import json
from datetime import date
from functools import wraps
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response
from api.auth import admin_required, agency_required, make_token
from api.models import Agency, Bill_info, Billings, Bowner, read_users, readings
from billings.views import send_bulk_sms
import random
from datetime import timedelta
from django.utils import timezone

BULK_FIELDS = ("fname", "phone", "metre_num", "rate", "grp", "parent", "gen_name")
USER_FIELDS = (*BULK_FIELDS, "zone", "email")

def drf_view(method):
    def decorator(view):
        return api_view([method])(authentication_classes([])(permission_classes([])(view)))
    return decorator

def allow(method, message="Invalid request", status=400):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method != method:
                return JsonResponse({"error": message}, status=status)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator

def handle_errors(message=None, status=500, log=None, response=JsonResponse, not_found=None):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            try:
                return view(*args, **kwargs)
            except Exception as e:
                if not_found and isinstance(e, not_found[0]):
                    return response({"error": not_found[1]}, status=404)
                if log:
                    print(log, e)
                return response({"error": message or str(e)}, status=status)
        return wrapper
    return decorator

@drf_view("POST")
@admin_required
@handle_errors(log="Failed to add user: ", response=Response)
def register_user(request):
    data = request.data
    email = data.get("email")
    print(f"User: {data.get('name')}, agn: {data.get('agency')}, email: {email}")
    if Bowner.objects.filter(email=email).exists():
        return Response({"error": "Username already exists"}, status=400)
    Bowner.objects.create(
        **{field: data.get(field) for field in ("agency", "name", "phone", "role")},
        email=email,
        designation="employee",
        password=make_password(data.get("password")),
    )
    return Response({"message": "User registered successfully"}, status=201)

@csrf_exempt
@allow("POST", "Method not allowed", 405)
def water_user_login_view(request):
    data = json.loads(request.body)
    user = read_users.objects.filter(email=data.get("email")).first()
    if user and check_password(data.get("password"), user.password):
        return JsonResponse({"message": "Success", "user_id": user.id})
    return JsonResponse({"error": "Invalid credentials"}, status=401)

@drf_view("POST")
@handle_errors("Login failed", log="failed to login: ", response=Response)
def users_login(request):
    username = (request.data.get("username") or "").strip()
    password = request.data.get("password")
    if not username or not password:
        return Response({"error": "Username and password are required"}, status=400)

    user = Bowner.objects.filter(email=username).first()
    if not user or not check_password(password, user.password):
        return Response({"error": "Invalid credentials"}, status=401)

    code = str(random.randint(100000, 999999))
    user.otp = code
    user.otp_expiry = timezone.now() + timedelta(minutes=5)
    user.save()

    send_bulk_sms([{"phone": user.phone, "message": f"Your OTP is {code}. Valid for 5 minutes."}])
    return Response({"message": "We have sent an OTP to your phone."}, status=200)

@drf_view("POST")
@handle_errors("OTP verification failed", log="failed to verify worker otp: ", response=Response)
def verify_worker_otp(request):
    username = (request.data.get("username") or "").strip()
    otp = str(request.data.get("otp", "")).strip()
    if not username or not otp:
        return Response({"error": "Email and OTP are required"}, status=400)

    user = Bowner.objects.filter(email=username).first()
    if not user or str(user.otp) != otp:
        return Response({"error": "Invalid OTP"}, status=400)

    if not user.otp_expiry:
        return Response({"error": "OTP expired"}, status=400)

    now = timezone.now().replace(tzinfo=None) if timezone.is_naive(user.otp_expiry) else timezone.now()
    if now > user.otp_expiry:
        return Response({"error": "OTP expired"}, status=400)

    user.otp = None
    user.otp_expiry = None
    user.save()
    return Response({
        "token": make_token(user),
        "username": user.email,
        "role": user.role,
        "agency": user.agency,
    }, status=200)

@csrf_exempt
@admin_required
@allow("PUT")
@handle_errors(log="Failed to update user: ", not_found=(Bowner.DoesNotExist, "Not found"))
def update_employee(request, emp_id):
    data = json.loads(request.body)
    employee = Bowner.objects.get(id=emp_id, agency=request.agency)
    employee.name = data.get("name", employee.name)
    employee.role = data.get("role", employee.role)
    employee.save()
    return JsonResponse({"message": "Employee updated"})

@drf_view("GET")
@admin_required
def list_employees(request):
    employees = Bowner.objects.filter(agency=request.agency)
    return Response(list(employees.values("id", "name", "role", "phone", "email")))

@csrf_exempt
@admin_required
@allow("DELETE")
@handle_errors(not_found=(Bowner.DoesNotExist, "Not found"))
def delete_employee(request, emp_id):
    if emp_id == request.auth_user.id:
        return JsonResponse({"error": "You cannot delete your own account"}, status=400)
    Bowner.objects.get(id=emp_id, agency=request.agency).delete()
    return JsonResponse({"message": "Employee deleted"})

@drf_view("POST")
@agency_required
@handle_errors(response=Response)
def change_password(request):
    current = request.data.get("current_password")
    new = request.data.get("new_password")
    user = request.auth_user
    error = None
    if not current or not new:
        error = "Current password and new password are required."
    elif len(new) < 6:
        error = "New password must be at least 6 characters."
    elif not check_password(current, user.password):
        error = "Current password is incorrect."
    elif check_password(new, user.password):
        error = "New password must be different from the current password."
    if error:
        return Response({"error": error}, status=400)
    user.password = make_password(new)
    user.save(update_fields=["password"])
    return Response({"message": "Password changed successfully."})

@csrf_exempt
@admin_required
@allow("DELETE")
@handle_errors(not_found=(read_users.DoesNotExist, "User not found"))
def delete_user(request, user_id):
    read_users.objects.get(id=user_id, agency=request.agency).delete()
    return JsonResponse({"message": "User fully deleted"})

@csrf_exempt
@agency_required
@allow("POST")
@handle_errors(log="Cant register customer: ")
def new_user(request):
    data = json.loads(request.body)
    if not all(data.get(f) for f in ("fname", "phone", "metre_num", "zone", "rate", "email")):
        return JsonResponse({"error": "Missing fields"}, status=400)
    read_users.objects.create(
        **{field: data.get(field) for field in USER_FIELDS},
        password=make_password(data["phone"][3:7]),
        created_on=date.today(),
        agency=request.agency,
    )
    return JsonResponse({"message": "User registered successfully"})

@csrf_exempt
@agency_required
@allow("PUT")
@handle_errors(not_found=(read_users.DoesNotExist, "User not found"))
def update_user(request, user_id):
    data = json.loads(request.body)
    with transaction.atomic():
        user = read_users.objects.get(id=user_id, agency=request.agency)
        for field in USER_FIELDS:
            setattr(user, field, data.get(field) or getattr(user, field))
        if data.get("password"):
            user.password = make_password(data["password"])
        user.save()
    return JsonResponse({"message": "User updated successfully"})

@csrf_exempt
@agency_required
@allow("PUT", "PUT request required", 405)
@handle_errors(
    status=400, not_found=(read_users.DoesNotExist, "One or more users do not exist.")
)
def update_all_users(request):
    customers = json.loads(request.body)
    with transaction.atomic():
        for customer in customers:
            user = read_users.objects.get(id=customer["id"], agency=request.agency)
            for field in BULK_FIELDS:
                setattr(user, field, customer[field])
            user.save()
    return JsonResponse({"success": True, "message": "All users updated successfully."})

@csrf_exempt
@agency_required
@allow("PUT", "PUT request required", 405)
@handle_errors(status=400)
def update_all_bill_phones(request):
    phone = json.loads(request.body).get("phone")
    if not phone:
        return JsonResponse({"error": "Phone number is required"}, status=400)
    updated = Billings.objects.filter(agency=request.agency).update(phone=phone)
    return JsonResponse({"success": True, "updated": updated})

@agency_required
def water_users(request):
    users = list(read_users.objects.filter(agency=request.agency).values(
        "id", "fname", "phone", "metre_num", "zone", "rate",
        "created_on", "grp", "parent", "gen_name",
    ))
    for user in users:
        created = user["created_on"]
        user["created_on"] = created.strftime("%Y-%m-%d") if created else None
    return JsonResponse(users, safe=False)

@handle_errors("Failed", log="Failed to read user data: ")
def personal_data(request, user_id):
    data = read_users.objects.filter(id=user_id).values("fname", "phone", "email")
    return JsonResponse(list(data), safe=False)

@handle_errors("failed", 200, "Failed to read readings data: ")
def readings_data(request, user_id):
    data = readings.objects.filter(user_id=user_id).values(
        "prev_user", "cur_user", "prev_sup", "cur_sup", "units_used"
    )
    return JsonResponse(list(data), safe=False)

@handle_errors("error", 200, "Failed to fetch: ")
def read_bill_data(request, user_id):
    data = Billings.objects.filter(user_id=user_id).values(
        "units_used", "rate", "bill", "paid", "bal", "status", "b_cd", "penalty", "billed_on"
    )
    return JsonResponse(list(data), safe=False)

@csrf_exempt
@allow("POST", "Method not allowed", 405)
@handle_errors("failed to create business account", 200, "Failed to add b/s account: ")
def create_bus_acc(request):
    data = json.loads(request.body)
    name=data.get("bname"); btype=data.get("btype"); county=data.get("county"); town=data.get("town")
    street=data.get("address"); phone=data.get("bphone"); email=data.get("bemail")
    try:
        if not name or not btype or not county or not town or not street or not phone or not email:
            return JsonResponse({"message":"Please fill all the details"}, status=500)
        Agency.objects.create(
            name=name,
            btype=btype,
            county=county,
            town=town,
            street=street,
            phone=phone,
            email=email,
            status="active",
        )
        return JsonResponse({"message": "Business account created successifully"})
    except Exception as e:
        print('Failed to create the business account: ', e)
        return JsonResponse({"message":"Failed to create your account"}, status=500)

@csrf_exempt
@allow("POST", "Method not allowed", 405)
@handle_errors("failed to add owner details", 200, "Failed: ")
def create_owner_acc(request):
    data = json.loads(request.body)
    agency = Agency.objects.filter(email=data.get("bemail")).first()
    phone=data.get("ophone"); name=data.get("oname"); email=data.get("oemail"); desig=data.get("designation")
    try:
        if not phone or not name or not email or not desig:
            return JsonResponse({'message':'Could not load your data'}, status=500)
        phn = phone[5:9]; pas = 'A'+phn+'qB'
        Bowner.objects.create(
            agency=agency.id,
            name=name,
            phone=phone,
            email=email,
            designation=desig,
            password=make_password(pas),
            role="admin",
        )
        return JsonResponse({"message": "Account created successifully"})
    except Exception as e:
        print('Failed to add personal account: ', e)
        return JsonResponse({'message': 'Failed to create your personal account'}, status=500)

@csrf_exempt
@allow("POST", "Method not allowed", 405)
@handle_errors("Failed to add billing information", 200)
def create_bill_info(request):
    data = json.loads(request.body)
    agency = Agency.objects.filter(email=data.get("bemail")).first()
    Bill_info.objects.create(
        agency=agency.id,
        freq=data.get("bfrequency"),
        rate=data.get("defrate"),
        minbill=data.get("minbill"),
    )
    owner = Bowner.objects.filter(agency=agency.id).first()
    pas = 'A'+owner.phone[5:9]+'qB'
    if owner and owner.phone:
        message = (
            f"Dear {owner.name}, Welcome to AquaLedger. "
            f"Use below details to login:\nUsername:{owner.email}\nPassword:{pas}.\nChange password on login"
        )
        try:
            send_bulk_sms([{"phone": owner.phone, "message": message}])
        except Exception:
            pass
    return JsonResponse({"message": "Bill details submitted successifully"})

@csrf_exempt
@agency_required
@handle_errors("failed", log="failed to get info: ")
def get_info(request):
    agency_id = getattr(request.agency, "id", request.agency)
    data = Agency.objects.filter(id=agency_id).values(
        "name", "phone", "email", "status", "county", "street", "town", "btype"
    ).first()
    return JsonResponse(data or {}, safe=False)