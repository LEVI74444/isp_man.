import csv, io, os
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, url_for, Response, abort
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-in-production")
db_path = os.environ.get("DATABASE_URL", "sqlite:///isp_man.db")
if db_path.startswith("postgres://"):
    db_path = db_path.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_path
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

class Provider(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    contact = db.Column(db.String(255))
    subscription_expiry_date = db.Column(db.Date)
    users = db.relationship("User", back_populates="provider", cascade="all, delete-orphan")
    clients = db.relationship("Client", back_populates="provider", cascade="all, delete-orphan")
    bills = db.relationship("Bill", back_populates="provider", cascade="all, delete-orphan")
    issues = db.relationship("Issue", back_populates="provider", cascade="all, delete-orphan")

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="provider")
    provider_id = db.Column(db.Integer, db.ForeignKey("provider.id", ondelete="CASCADE"))
    provider = db.relationship("Provider", back_populates="users")
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(160))
    phone = db.Column(db.String(60))
    address = db.Column(db.Text)
    service_type = db.Column(db.String(120))
    speed_mbps = db.Column(db.Float, nullable=False, default=0)
    monthly_price = db.Column(db.Float, nullable=False, default=0)
    provider_id = db.Column(db.Integer, db.ForeignKey("provider.id", ondelete="CASCADE"), nullable=False)
    provider = db.relationship("Provider", back_populates="clients")
    bills = db.relationship("Bill", back_populates="client", cascade="all, delete-orphan")
    issues = db.relationship("Issue", back_populates="client", cascade="all, delete-orphan")

class Bill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Float, nullable=False, default=0)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="unpaid")
    provider_id = db.Column(db.Integer, db.ForeignKey("provider.id", ondelete="CASCADE"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    provider = db.relationship("Provider", back_populates="bills")
    client = db.relationship("Client", back_populates="bills")

class Issue(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="open")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    provider_id = db.Column(db.Integer, db.ForeignKey("provider.id", ondelete="CASCADE"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    provider = db.relationship("Provider", back_populates="issues")
    client = db.relationship("Client", back_populates="issues")

@login_manager.user_loader
def load_user(user_id): return db.session.get(User, int(user_id))

def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "admin": abort(403)
        return view(*args, **kwargs)
    return wrapper

def provider_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "provider" or not current_user.provider_id: abort(403)
        return view(*args, **kwargs)
    return wrapper

def owner_or_admin(obj):
    if current_user.role == "admin": return True
    return getattr(obj, "provider_id", None) == current_user.provider_id

def initialize_database():
    with app.app_context():
        db.create_all()
        admin_name = os.environ.get("ADMIN_USERNAME", "admin")
        admin_password = os.environ.get("ADMIN_PASSWORD", "change-me-now")
        if not User.query.filter_by(username=admin_name).first():
            u = User(username=admin_name, role="admin")
            u.set_password(admin_password)
            db.session.add(u)
            db.session.commit()

@app.context_processor
def inject_globals():
    today = date.today()
    return {"today": today, "expiry_warning_days": 30}

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated: return redirect(url_for("dashboard"))
    if request.method == "POST":
        u = User.query.filter_by(username=request.form.get("username","").strip()).first()
        if u and u.check_password(request.form.get("password","")):
            login_user(u)
            flash("تم تسجيل الدخول بنجاح", "success")
            return redirect(url_for("dashboard"))
        flash("اسم المستخدم أو كلمة المرور غير صحيحة", "danger")
    return render_template("login.html")

@app.post("/logout")
@login_required
def logout():
    logout_user(); flash("تم تسجيل الخروج", "success"); return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    return redirect(url_for("admin_dashboard" if current_user.role == "admin" else "provider_dashboard"))

@app.get("/admin")
@admin_required
def admin_dashboard():
    providers = Provider.query.order_by(Provider.name).all()
    soon = date.today() + timedelta(days=30)
    return render_template("admin/dashboard.html", providers=providers, soon=soon,
        total_providers=Provider.query.count(), total_clients=Client.query.count(),
        total_bills=Bill.query.count(), total_issues=Issue.query.count())

@app.get("/admin/providers")
@admin_required
def providers():
    return render_template("admin/providers.html", providers=Provider.query.order_by(Provider.name).all())

@app.route("/admin/providers/new", methods=["GET","POST"])
@app.route("/admin/providers/<int:provider_id>/edit", methods=["GET","POST"])
@admin_required
def provider_form(provider_id=None):
    p = db.session.get(Provider, provider_id) if provider_id else Provider()
    if provider_id and not p: abort(404)
    if request.method == "POST":
        p.name = request.form["name"].strip()
        p.contact = request.form.get("contact","").strip()
        raw = request.form.get("subscription_expiry_date","")
        p.subscription_expiry_date = datetime.strptime(raw,"%Y-%m-%d").date() if raw else None
        if not provider_id: db.session.add(p)
        db.session.commit()
        flash("تم حفظ بيانات المزود", "success")
        return redirect(url_for("providers"))
    return render_template("admin/provider_form.html", provider=p)

@app.post("/admin/providers/<int:provider_id>/delete")
@admin_required
def provider_delete(provider_id):
    p=db.session.get(Provider, provider_id)
    if not p: abort(404)
    db.session.delete(p); db.session.commit(); flash("تم حذف المزود", "success")
    return redirect(url_for("providers"))

@app.get("/admin/users")
@admin_required
def users():
    return render_template("admin/users.html", users=User.query.filter_by(role="provider").order_by(User.username).all(), providers=Provider.query.all())

@app.route("/admin/users/new", methods=["GET","POST"])
@admin_required
def user_new():
    providers=Provider.query.order_by(Provider.name).all()
    if request.method=="POST":
        username=request.form["username"].strip()
        password=request.form["password"]
        pid=int(request.form["provider_id"])
        if User.query.filter_by(username=username).first():
            flash("اسم المستخدم موجود مسبقاً", "danger")
        elif not db.session.get(Provider,pid):
            flash("المزود غير موجود", "danger")
        elif not password or len(password)<8:
            flash("كلمة المرور يجب ألا تقل عن 8 أحرف", "danger")
        else:
            u=User(username=username,role="provider",provider_id=pid); u.set_password(password)
            db.session.add(u); db.session.commit(); flash("تم إنشاء الحساب", "success")
            return redirect(url_for("users"))
    return render_template("admin/user_form.html", providers=providers)

@app.route("/admin/settings", methods=["GET","POST"])
@admin_required
def settings():
    if request.method=="POST":
        old=request.form["old_password"]; new=request.form["new_password"]
        if not current_user.check_password(old): flash("كلمة المرور الحالية غير صحيحة", "danger")
        elif len(new)<8: flash("كلمة المرور الجديدة يجب ألا تقل عن 8 أحرف", "danger")
        else:
            current_user.set_password(new); db.session.commit(); flash("تم تغيير كلمة المرور", "success")
    return render_template("admin/settings.html")

@app.get("/admin/clients")
@admin_required
def admin_clients(): return render_template("provider/clients.html", clients=Client.query.order_by(Client.full_name).all(), admin_view=True)

@app.get("/admin/bills")
@admin_required
def admin_bills(): return render_template("provider/bills.html", bills=Bill.query.order_by(Bill.year.desc(),Bill.month.desc()).all(), admin_view=True)

@app.get("/admin/issues")
@admin_required
def admin_issues(): return render_template("provider/issues.html", issues=Issue.query.order_by(Issue.created_at.desc()).all(), admin_view=True)

@app.get("/provider")
@provider_required
def provider_dashboard():
    pid=current_user.provider_id
    unpaid=Bill.query.filter_by(provider_id=pid,status="unpaid").all()
    return render_template("provider/dashboard.html",
        total_clients=Client.query.filter_by(provider_id=pid).count(),
        unpaid_bills=len(unpaid), open_issues=Issue.query.filter_by(provider_id=pid,status="open").count(),
        outstanding=sum(b.amount for b in unpaid))

@app.get("/provider/clients")
@provider_required
def clients():
    return render_template("provider/clients.html", clients=Client.query.filter_by(provider_id=current_user.provider_id).order_by(Client.full_name).all(), admin_view=False)

@app.route("/provider/clients/new", methods=["GET","POST"])
@app.route("/provider/clients/<int:client_id>/edit", methods=["GET","POST"])
@provider_required
def client_form(client_id=None):
    c=db.session.get(Client,client_id) if client_id else Client(provider_id=current_user.provider_id)
    if client_id and (not c or c.provider_id != current_user.provider_id): abort(404)
    if request.method=="POST":
        c.full_name=request.form["full_name"].strip(); c.email=request.form.get("email","").strip()
        c.phone=request.form.get("phone","").strip(); c.address=request.form.get("address","").strip()
        c.service_type=request.form.get("service_type","").strip()
        try: c.speed_mbps=float(request.form.get("speed_mbps",0)); c.monthly_price=float(request.form.get("monthly_price",0))
        except ValueError: flash("أدخل أرقاماً صحيحة للسرعة والسعر", "danger"); return render_template("provider/client_form.html", client=c)
        if not client_id: db.session.add(c)
        db.session.commit(); flash("تم حفظ العميل", "success"); return redirect(url_for("clients"))
    return render_template("provider/client_form.html", client=c)

@app.post("/provider/clients/<int:client_id>/delete")
@provider_required
def client_delete(client_id):
    c=db.session.get(Client,client_id)
    if not c or c.provider_id!=current_user.provider_id: abort(404)
    db.session.delete(c); db.session.commit(); flash("تم حذف العميل", "success"); return redirect(url_for("clients"))

def provider_clients():
    return Client.query.filter_by(provider_id=current_user.provider_id).order_by(Client.full_name).all()

@app.route("/provider/bills")
@provider_required
def bills(): return render_template("provider/bills.html", bills=Bill.query.filter_by(provider_id=current_user.provider_id).order_by(Bill.year.desc(),Bill.month.desc()).all(), admin_view=False)

@app.route("/provider/bills/new", methods=["GET","POST"])
@app.route("/provider/bills/<int:bill_id>/edit", methods=["GET","POST"])
@provider_required
def bill_form(bill_id=None):
    b=db.session.get(Bill,bill_id) if bill_id else Bill(provider_id=current_user.provider_id)
    if bill_id and (not b or b.provider_id!=current_user.provider_id): abort(404)
    cs=provider_clients()
    if request.method=="POST":
        cid=int(request.form["client_id"]); c=db.session.get(Client,cid)
        if not c or c.provider_id!=current_user.provider_id: abort(404)
        b.client_id=cid; b.amount=float(request.form["amount"]); b.month=int(request.form["month"]); b.year=int(request.form["year"])
        b.status=request.form["status"]
        if not bill_id: db.session.add(b)
        db.session.commit(); flash("تم حفظ الفاتورة", "success"); return redirect(url_for("bills"))
    return render_template("provider/bill_form.html", bill=b, clients=cs)

@app.post("/provider/bills/<int:bill_id>/delete")
@provider_required
def bill_delete(bill_id):
    b=db.session.get(Bill,bill_id)
    if not b or b.provider_id!=current_user.provider_id: abort(404)
    db.session.delete(b); db.session.commit(); flash("تم حذف الفاتورة", "success"); return redirect(url_for("bills"))

@app.route("/provider/issues")
@provider_required
def issues(): return render_template("provider/issues.html", issues=Issue.query.filter_by(provider_id=current_user.provider_id).order_by(Issue.created_at.desc()).all(), admin_view=False)

@app.route("/provider/issues/new", methods=["GET","POST"])
@app.route("/provider/issues/<int:issue_id>/edit", methods=["GET","POST"])
@provider_required
def issue_form(issue_id=None):
    i=db.session.get(Issue,issue_id) if issue_id else Issue(provider_id=current_user.provider_id)
    if issue_id and (not i or i.provider_id!=current_user.provider_id): abort(404)
    cs=provider_clients()
    if request.method=="POST":
        cid=int(request.form["client_id"]); c=db.session.get(Client,cid)
        if not c or c.provider_id!=current_user.provider_id: abort(404)
        i.client_id=cid; i.description=request.form["description"].strip(); i.status=request.form["status"]
        if not issue_id: db.session.add(i)
        db.session.commit(); flash("تم حفظ البلاغ", "success"); return redirect(url_for("issues"))
    return render_template("provider/issue_form.html", issue=i, clients=cs)

@app.post("/provider/issues/<int:issue_id>/delete")
@provider_required
def issue_delete(issue_id):
    i=db.session.get(Issue,issue_id)
    if not i or i.provider_id!=current_user.provider_id: abort(404)
    db.session.delete(i); db.session.commit(); flash("تم حذف البلاغ", "success"); return redirect(url_for("issues"))

@app.get("/export/clients")
@login_required
def export_clients():
    q=Client.query if current_user.role=="admin" else Client.query.filter_by(provider_id=current_user.provider_id)
    out=io.StringIO(); out.write("\ufeff")
    w=csv.writer(out); w.writerow(["الاسم","البريد الإلكتروني","الهاتف","العنوان","نوع الخدمة","السرعة Mbps","السعر الشهري USD","المزود"])
    for c in q.order_by(Client.full_name):
        w.writerow([c.full_name,c.email,c.phone,c.address,c.service_type,c.speed_mbps,c.monthly_price,c.provider.name])
    return Response(out.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition":"attachment; filename=clients.csv"})

@app.errorhandler(403)
def forbidden(e): return render_template("error.html", code=403, message="ليس لديك صلاحية للوصول إلى هذه الصفحة"),403
@app.errorhandler(404)
def not_found(e): return render_template("error.html", code=404, message="الصفحة المطلوبة غير موجودة"),404

initialize_database()

if __name__=="__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_DEBUG")=="1")
