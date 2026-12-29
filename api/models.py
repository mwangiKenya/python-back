from django.db import models
from datetime import date
from django.db.models import GeneratedField, F, ExpressionWrapper, FloatField

class read_users(models.Model):
    id = models.AutoField(primary_key=True)
    fname = models.CharField(max_length=100)
    phone = models.CharField(max_length=100)
    metre_num = models.CharField(max_length=40, db_column='sms_name')
    zone = models.CharField(max_length=100)
    rate = models.IntegerField()
    created_on = models.DateField()
    grp = models.CharField(max_length=20)
    parent = models.CharField(max_length=20)
    gen_name = models.CharField(max_length=50)
    email = models.CharField(max_length=100)
    password = models.CharField(max_length=200)
    agency = models.IntegerField()

    class Meta:
        ordering = ["id"]
        db_table = 'waterusers'
        managed = False


class readings(models.Model):
    id = models.AutoField(primary_key=True) 
    user = models.ForeignKey(read_users, on_delete=models.CASCADE, db_column='user_id')
    agency = models.IntegerField()
    prev_user = models.IntegerField(null=True)
    prev_sup = models.IntegerField(null=True)
    cur_user = models.IntegerField(null=True, blank=True)
    cur_sup = models.IntegerField(null=True, blank=True)
    #usage = models.IntegerField()
    img_url = models.CharField(max_length=200)

    class Meta:
        ordering = ["user"]
        db_table = 'draft_bills'
        managed = False

class live_read(models.Model):
    id = models.AutoField(primary_key=True) 
    user = models.ForeignKey(read_users, on_delete=models.CASCADE, db_column='user_id')
    agency = models.IntegerField()
    prev_user = models.IntegerField(null=True)
    prev_sup = models.IntegerField(null=True)
    cur_user = models.IntegerField(null=True, blank=True)
    cur_sup = models.IntegerField(null=True, blank=True)

    class Meta:
        ordering = ["user"]
        db_table = 'read'
        managed = False


class Admin(models.Model):
    id = models.IntegerField(primary_key=True)
    username = models.CharField(max_length=100)
    role = models.CharField(max_length=50)
    password = models.CharField(max_length=100)

    class Meta:
        db_table = 'admin'
        managed = False


class Billings(models.Model):
    id = models.AutoField(primary_key=True)
    user_id = models.IntegerField()
    agency = models.IntegerField()
    sms_name = models.CharField(max_length=50)
    gen_name = models.CharField(max_length=50)
    phone = models.CharField(max_length=100)
    grp = models.CharField(max_length=20)
    parent = models.CharField(max_length=20)
    prev_user = models.IntegerField()
    cur_user = models.IntegerField()
    units_used = models.IntegerField()
    rate = models.IntegerField()
    bill = models.FloatField()
    b_cd = models.FloatField()
    penalty = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    to_pay = models.DecimalField(max_digits=10,decimal_places=2)
    paid = models.FloatField()
    bal = models.FloatField()
    sms_status = models.CharField(max_length=20)
    sent_date = models.DateField()
    
    class Meta:
        ordering = ["user_id"]
        db_table = 'bills'
        managed = False

class BillDates(models.Model):
    billing = models.DateField()
    due = models.DateField()
    month = models.CharField(max_length=7)
    agency = models.IntegerField(null=True)
    class Meta:
        db_table = "bill_dates"

class Users(models.Model):
    id = models.AutoField(primary_key=True)
    username = models.CharField(max_length=100)
    password = models.CharField(max_length=100)
    role = models.CharField(max_length=100)
    phone = models.CharField(max_length=50)
    agency = models.IntegerField()
    reg_on = models.DateField()
    status = models.CharField(max_length=50)

    class Meta:
        db_table = 'users'
        managed = False

class ReadingsHist(models.Model):
    user_id = models.IntegerField()
    agency = models.IntegerField()
    prev_user = models.IntegerField()
    prev_sup = models.IntegerField()
    cur_user = models.IntegerField()
    cur_sup = models.IntegerField()
    month = models.DateField()

    class Meta:
        ordering = ["user_id"]
        db_table = 'read_hist'
        managed = False

class Payments(models.Model):
    user_id = models.IntegerField()
    agency = models.IntegerField()
    bill = models.DecimalField(decimal_places=2, max_digits=10)
    paid = models.DecimalField(decimal_places=2, max_digits=10)
    #bal = models.DecimalField(decimal_places=2, max_digits=10)
    month = models.CharField(max_length=50)

    class Meta:
        ordering = ["user_id"]
        db_table = 'payments'
        managed = False

class payDetails(models.Model):
    agency = models.IntegerField()
    method_type = models.CharField(max_length=100)
    provider = models.CharField(max_length=100)
    acc_num = models.CharField(max_length=100)
    acc_name = models.CharField(max_length=100)
    is_active = models.BooleanField()

    class Meta:
        db_table = 'pay_details'
        managed = False

class Agency(models.Model):
    name = models.CharField(max_length=30)
    btype = models.CharField(max_length=50)
    county = models.CharField(max_length=50)
    town = models.CharField(max_length=50)
    street = models.CharField(max_length=30)
    phone = models.CharField(max_length=30)
    email = models.CharField(max_length=100)
    status = models.CharField(max_length=20)

    class Meta:
        db_table = 'agency'
        managed = False

class Bowner(models.Model):
    agency = models.IntegerField()
    name = models.CharField(max_length=50)
    phone = models.CharField(max_length=20)
    email = models.CharField(max_length=100)
    designation = models.CharField(max_length=50)
    password = models.CharField(max_length=250)
    role = models.CharField(max_length=20)
    otp = models.CharField(max_length=6, null=True, blank=True)
    otp_expiry = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'bowner'
        managed = False

class Bill_info(models.Model):
    agency = models.IntegerField()
    freq = models.CharField(max_length=50)
    rate = models.DecimalField(decimal_places=2, max_digits=10)
    minbill = models.DecimalField(decimal_places=2, max_digits=10)

    class Meta:
        db_table = 'bill_info'
        managed = False

class Phones(models.Model):
    agency = models.IntegerField()
    user_id = models.IntegerField()
    phone = models.CharField(max_length=20)
    is_active = models.BooleanField()

    class Meta:
        db_table = 'phones'
        managed = False


class MpesaTransaction(models.Model):
    id = models.AutoField(primary_key=True)
    bill_id = models.IntegerField()
    agency = models.IntegerField()
    phone = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    checkout_request_id = models.CharField(max_length=100, unique=True)
    merchant_request_id = models.CharField(max_length=100, null=True, blank=True)
    mpesa_receipt = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(max_length=20, default="Pending")
    result_desc = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "mpesa_transactions"
        managed = False


class Landlord(models.Model):
    id = models.AutoField(primary_key=True)
    fname = models.CharField(max_length=20)
    sname = models.CharField(max_length=20)
    id_num = models.CharField(max_length=20)
    phone = models.CharField(max_length=20)
    email = models.CharField(max_length=100)
    gender = models.CharField(max_length=20)
    password = models.CharField(max_length=250)
    otp = models.CharField(max_length=6, null=True, blank=True)
    otp_expiry = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'landlord'
        managed = False


class RentPay(models.Model):
    id = models.AutoField(primary_key=True)
    land = models.IntegerField()
    mthd_type = models.CharField(max_length=20)
    acc_num = models.CharField(max_length=20)
    acc_name = models.CharField(max_length=20)
    con_key = models.CharField(max_length=200)
    con_secret = models.CharField(max_length=200)
    passkey = models.CharField(max_length=200)

    class Meta:
        db_table = 'rentpay'
        managed = False

class Plot(models.Model):
    id = models.AutoField(primary_key=True)
    land = models.IntegerField()
    name = models.CharField(max_length=20)
    location = models.CharField(max_length=20)
    stories = models.IntegerField()
    rooms = models.IntegerField()
    due_date = models.IntegerField()
    latepen = models.DecimalField(max_digits=10, decimal_places=2)
    serv_chg = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = 'plot'
        managed = False

class Tenant(models.Model):
    id = models.AutoField(primary_key=True)
    land = models.IntegerField()
    fname = models.CharField(max_length=20)
    sname = models.CharField(max_length=20)
    id_num = models.CharField(max_length=20)
    phone = models.CharField(max_length=20)
    room = models.CharField(max_length=20)
    room_t = models.CharField(max_length=20)
    plot = models.ForeignKey(Plot, on_delete=models.DO_NOTHING, db_column='plot')
    password = models.CharField(max_length=250)

    class Meta:
        ordering = ["id"]
        db_table = 'tenant'
        managed = False

class TenRead(models.Model):
    id = models.AutoField(primary_key=True)
    tenant = models.ForeignKey(Tenant, on_delete=models.DO_NOTHING, db_column='tenant')
    land = models.IntegerField()
    prev = models.IntegerField()
    cur = models.IntegerField()
    #usage = models.IntegerField(auto_created=True)
    rate = models.DecimalField(max_digits=10, decimal_places=2)
    #bill = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["tenant"]
        db_table = 'tenread'
        managed = False

class TenRent(models.Model):
    id = models.AutoField(primary_key=True)
    tenant = models.ForeignKey(Tenant, on_delete=models.DO_NOTHING, db_column='tenant')
    land = models.IntegerField()
    rent = models.DecimalField(max_digits=10, decimal_places=2)
    b_cd = models.DecimalField(max_digits=10, decimal_places=2)
    penalty = models.DecimalField(max_digits=10, decimal_places=2)
    water = models.DecimalField(max_digits=10,decimal_places=2)
    serv_chg = models.DecimalField(max_digits=10, decimal_places=2)
    #to_pay = models.DecimalField(max_digits=10, decimal_places=2)
    paid = models.DecimalField(max_digits=10, decimal_places=2)
    #bal = models.DecimalField(max_digits=10, decimal_places=2)
    paid_date = models.DateField()
    status = models.CharField(max_length=20)
    sms_status = models.CharField(max_length=20)
    sent_date = models.DateField()

    class Meta:
        ordering = ["tenant"]
        db_table = 'tenrent'
        managed = False

class TenDraft(models.Model):
    id = models.AutoField(primary_key=True)
    tenant = models.ForeignKey(Tenant, on_delete=models.DO_NOTHING, db_column='tenant')
    land = models.IntegerField()
    plot = models.IntegerField()
    prev = models.IntegerField()
    cur = models.IntegerField()
    rate = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["tenant"]
        db_table = 'ten_draft'
        managed = False

class TenBill(models.Model):
    id = models.AutoField(primary_key=True)
    tenant = models.ForeignKey(Tenant, on_delete=models.DO_NOTHING, db_column='tenant')
    land = models.IntegerField()
    plot = models.IntegerField()
    prev = models.IntegerField()
    cur = models.IntegerField()
    rate = models.DecimalField(max_digits=10, decimal_places=2)
    b_cd = models.DecimalField(max_digits=10, decimal_places=2)
    paid = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["tenant"]
        db_table = 'ten_bill'
        managed = False

class TenDates(models.Model):
    id = models.AutoField(primary_key=True)
    land = models.ForeignKey(Landlord, on_delete=models.DO_NOTHING, db_column='land')
    read_date = models.DateTimeField()
    due_date = models.DateTimeField()

    class Meta:
        db_table = 'ten_dates'
        managed = False