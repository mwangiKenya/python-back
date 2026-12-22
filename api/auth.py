from functools import wraps
from django.core import signing
from django.http import JsonResponse
from django.utils.crypto import constant_time_compare, salted_hmac
from api.models import Bowner, read_users

STAFF_SALT = "agency-auth"
CUSTOMER_SALT = "customer-auth"   # keeps the two token types apart
MAX_AGE = 43200                   # 12 hours

def _fingerprint(user):
    # changes whenever the password changes
    return salted_hmac("auth-pw", user.password).hexdigest()

def make_token(user, salt=STAFF_SALT):
    return signing.dumps({"id": user.id, "pw": _fingerprint(user)}, salt=salt)

def _user_from_request(request, model, salt):
    try:
        token = request.META.get("HTTP_AUTHORIZATION", "").split(" ", 1)[1]
        data = signing.loads(token, salt=salt, max_age=MAX_AGE)
        user = model.objects.get(id=data["id"])
        if constant_time_compare(data["pw"], _fingerprint(user)):
            return user
    except (IndexError, KeyError, signing.BadSignature, model.DoesNotExist):
        pass
    return None

def _unauthorized():
    return JsonResponse({"error": "Unauthorized"}, status=401)

def agency_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = _user_from_request(request, Bowner, STAFF_SALT)
        if user is None:
            return _unauthorized()
        if user.agency is None:
            return JsonResponse({"error": "Forbidden"}, status=403)
        request.auth_user, request.agency = user, user.agency
        return view(request, *args, **kwargs)
    return wrapper

def admin_required(view):
    @agency_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.auth_user.role != "admin":
            return JsonResponse({"error": "Forbidden"}, status=403)
        return view(request, *args, **kwargs)
    return wrapper

def customer_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        customer = _user_from_request(request, read_users, CUSTOMER_SALT)
        if customer is None:
            return _unauthorized()
        request.customer = customer
        return view(request, *args, **kwargs)
    return wrapper