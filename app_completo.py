import json
import math
import os
import secrets
from datetime import datetime
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from database import format_br_datetime, format_br_decimal, parse_br_decimal

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
DATABASE_FILE = os.path.join(DATA_DIR, "database.json")

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

def read_users():
    if not os.path.exists(DATABASE_FILE):
        return []
    with open(DATABASE_FILE, "r", encoding="utf-8") as database:
        data = json.load(database)
        return data if isinstance(data, list) else []


def write_users(users):
    with open(DATABASE_FILE, "w", encoding="utf-8") as database:
        json.dump(users, database, ensure_ascii=False, indent=4)


def ensure_database():
    if not os.path.exists(DATABASE_FILE):
        write_users([])
    users = read_users()
    changed = False
    for user in users:
        data_cadastro = user.get("data_cadastro")
        if data_cadastro:
            try:
                date_value = datetime.strptime(str(data_cadastro), "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            formatted = date_value.strftime("%d/%m/%Y %H:%M:%S")
            if data_cadastro != formatted:
                user["data_cadastro"] = formatted
                changed = True
    if changed:
        write_users(users)
    if not users:
        users.append({
            "id": 1,
            "nome": "Administrador",
            "email": os.getenv("ADMIN_EMAIL", "admin@portalfitness.com"),
            "senha_hash": generate_password_hash(
                os.getenv("ADMIN_PASSWORD", "admin123"),
                method="pbkdf2:sha256",
            ),
            "foto_perfil": "static/images/default_avatar.png",
            "data_cadastro": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "funcao": "admin",
            "excluido": False,
            "idade": 30,
            "peso": 75,
            "altura": 1.75,
            "sexo": "masculino",
        })
        write_users(users)


def get_user_by_id(user_id):
    return next((user for user in read_users() if user["id"] == user_id), None)


def get_user_by_email(email):
    normalized = email.strip().lower()
    return next(
        (user for user in read_users() if user["email"].strip().lower() == normalized),
        None,
    )


def next_user_id(users):
    """Assume que o ultimo usuario da lista tem o maior ID."""
    if users:
        return users[-1]["id"] + 1
    return 1


def save_user_photo(photo_file, user_id):
    if not photo_file or not photo_file.filename:
        return None

    filename = f"usuario_{user_id}_{secure_filename(photo_file.filename)}"
    photo_file.save(os.path.join(UPLOAD_DIR, filename))
    return f"static/uploads/{filename}"


def create_user(users, name, email, password, role, age, weight, height, sex, photo_file):
    user_id = next_user_id(users)
    photo = save_user_photo(photo_file, user_id) or "static/images/default_avatar.png"
    users.append({
        "id": user_id,
        "nome": name,
        "email": email,
        "senha_hash": generate_password_hash(password, method="pbkdf2:sha256"),
        "foto_perfil": photo,
        "data_cadastro": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "funcao": role,
        "excluido": False,
        "idade": age,
        "peso": weight,
        "altura": height,
        "sexo": sex,
    })
    write_users(users)


def parse_profile_measurements(form, age_default=None, weight_default=None, height_default=None):
    age_value = form.get("idade", "").strip()
    weight_value = form.get("peso", "").strip()
    height_value = form.get("altura", "").strip()

    try:
        age = int(age_value) if age_value else age_default
        weight = parse_br_decimal(weight_value) if weight_value else weight_default
        height = parse_br_decimal(height_value) if height_value else height_default
    except ValueError as error:
        raise ValueError("Idade, peso e altura devem conter valores validos.") from error

    if age is not None and not 1 <= age <= 120:
        raise ValueError("A idade deve estar entre 1 e 120 anos.")
    if weight is not None and (not math.isfinite(weight) or weight < 1):
        raise ValueError("O peso deve ser de pelo menos 1 kg.")
    if height is not None and (not math.isfinite(height) or height < 0.5):
        raise ValueError("A altura deve ser de pelo menos 0,5 m.")

    return age, weight, height


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        user = get_user_by_id(user_id) if user_id is not None else None
        if user is None or user.get("excluido", False):
            return render_template(
                "error.html",
                code=401,
                title="Acesso restrito",
                message="Voce precisa fazer login para acessar esta pagina.",
            ), 401
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return render_template(
                "error.html",
                code=401,
                title="Nao autorizado",
                message="Voce precisa fazer login para acessar esta pagina.",
            ), 401
        if session.get("funcao") != "admin":
            return render_template(
                "error.html",
                code=403,
                title="Acesso negado",
                message="Sua conta nao possui permissao de administrador.",
            ), 403
        user = get_user_by_id(session["user_id"])
        if user is None or user.get("excluido", False):
            session.clear()
            return render_template(
                "error.html",
                code=401,
                title="Nao autorizado",
                message="Sua conta nao esta ativa.",
            ), 401
        return view(*args, **kwargs)

    return wrapped


ensure_database()


@app.template_filter("br_decimal")
def br_decimal_filter(value, decimals=None):
    return format_br_decimal(value, decimals)


@app.template_filter("br_datetime")
def br_datetime_filter(value):
    return format_br_datetime(value)


@app.context_processor
def inject_user():
    user = None
    if session.get("user_id"):
        user = get_user_by_id(session["user_id"])
    return {"current_user": user}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/sobre")
def about():
    return render_template("about.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    email_value = ""
    if request.method == "POST":
        email_value = request.form.get("email", "").strip()
        password = request.form.get("senha", "")
        user = get_user_by_email(email_value)
        if not user or user.get("excluido", False):
            flash("E-mail ou senha invalidos.", "danger")
        elif check_password_hash(user["senha_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["email"] = user["email"]
            session["funcao"] = user["funcao"]
            flash("Login realizado com sucesso.", "success")
            return redirect(url_for("index"))
        else:
            flash("E-mail ou senha invalidos.", "danger")
    return render_template("login.html", email_value=email_value)


@app.route("/logout")
def logout():
    session.clear()
    flash("Voce saiu da sua conta.", "success")
    return redirect(url_for("index"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("senha", "")
        confirm_password = request.form.get("confirmar_senha", "")

        if not name or not email or not password:
            flash("Preencha nome, e-mail e senha.", "danger")
        elif password != confirm_password:
            flash("As senhas nao conferem.", "danger")
        elif get_user_by_email(email):
            flash("Este e-mail ja esta cadastrado.", "danger")
        else:
            try:
                age, weight, height = parse_profile_measurements(
                    request.form,
                    age_default=25,
                    weight_default=70,
                    height_default=1.70,
                )
            except ValueError as error:
                flash(str(error), "danger")
                return render_template("register.html")

            users = read_users()
            create_user(
                users=users,
                name=name,
                email=email,
                password=password,
                role="comum",
                age=age,
                weight=weight,
                height=height,
                sex=request.form.get("sexo", "masculino"),
                photo_file=request.files.get("foto"),
            )
            flash("Conta criada com sucesso.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/profile")
@login_required
def profile():
    user = get_user_by_id(session["user_id"])
    return render_template("profile.html", user=user)


@app.route("/editar_usuario", methods=["GET", "POST"])
@app.route("/editar_usuario/<int:user_id>", methods=["GET", "POST"])
@login_required
def editar_usuario(user_id=None):
    target_id = user_id if session.get("funcao") == "admin" and user_id else session["user_id"]
    user = get_user_by_id(target_id)
    if not user:
        abort(404)

    if request.method == "POST":
        name = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("senha", "")
        role = request.form.get("funcao", user["funcao"])

        existing = get_user_by_email(email)
        if existing and existing["id"] != user["id"]:
            flash("Este e-mail ja esta sendo usado por outra conta.", "danger")
        elif not name or not email:
            flash("Nome e e-mail sao obrigatorios.", "danger")
        else:
            try:
                age, weight, height = parse_profile_measurements(request.form)
            except ValueError as error:
                flash(str(error), "danger")
                return render_template("editar_usuario.html", user=user)

            users = read_users()
            for item in users:
                if item["id"] == user["id"]:
                    item["nome"] = name
                    item["email"] = email
                    if password:
                        item["senha_hash"] = generate_password_hash(password, method="pbkdf2:sha256")
                    if session.get("funcao") == "admin" and role in {"comum", "admin"}:
                        item["funcao"] = role
                    item["idade"] = age
                    item["peso"] = weight
                    item["altura"] = height
                    item["sexo"] = request.form.get("sexo", "").strip() or None
                    photo = save_user_photo(request.files.get("foto"), item["id"])
                    if photo:
                        item["foto_perfil"] = photo
                    break
            write_users(users)
            if session["user_id"] == user["id"]:
                session["email"] = email
                session["funcao"] = next(u["funcao"] for u in users if u["id"] == user["id"])
            flash("Dados atualizados com sucesso.", "success")
            return redirect(url_for("profile") if session["user_id"] == user["id"] else url_for("admin_dashboard"))
    return render_template("editar_usuario.html", user=user)


@app.route("/excluir_usuario", methods=["POST"])
@app.route("/excluir_usuario/<int:user_id>", methods=["POST"])
@login_required
def excluir_usuario(user_id=None):
    target_id = user_id if session.get("funcao") == "admin" and user_id else session["user_id"]
    users = read_users()
    for user in users:
        if user["id"] == target_id:
            user["excluido"] = True
            write_users(users)
            if session["user_id"] == target_id:
                session.clear()
                flash("Sua conta foi desativada.", "success")
                return redirect(url_for("login"))
            flash("Conta excluida.", "success")
            return redirect(url_for("admin_dashboard"))
    abort(404)


@app.route("/admin")
@admin_required
def admin_dashboard():
    users = read_users()
    stats = {
        "total": len(users),
        "ativos": sum(not user.get("excluido", False) for user in users),
        "excluidos": sum(user.get("excluido", False) for user in users),
        "admins": sum(user.get("funcao") == "admin" for user in users),
    }
    return render_template("admin_dashboard.html", users=users, stats=stats)


@app.route("/admin/criar", methods=["GET", "POST"])
@admin_required
def admin_criar_usuario():
    if request.method == "POST":
        name = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip()
        role = request.form.get("funcao", "comum")
        password = "123456"

        if not name or not email:
            flash("Preencha nome e e-mail.", "danger")
        elif get_user_by_email(email):
            flash("Este e-mail ja esta cadastrado.", "danger")
        else:
            try:
                age, weight, height = parse_profile_measurements(request.form)
            except ValueError as error:
                flash(str(error), "danger")
                return render_template("admin_criar_usuario.html")

            users = read_users()
            create_user(
                users=users,
                name=name,
                email=email,
                password=password,
                role=role if role in {"comum", "admin"} else "comum",
                age=age,
                weight=weight,
                height=height,
                sex=request.form.get("sexo", "").strip() or None,
                photo_file=request.files.get("foto"),
            )
            flash("Usuario criado pelo administrador.", "success")
            return redirect(url_for("admin_dashboard"))

    return render_template("admin_criar_usuario.html")


@app.route("/admin/redefinir-senha/<int:user_id>", methods=["GET", "POST"])
@admin_required
def admin_redefinir_senha(user_id):
    user = get_user_by_id(user_id)
    if not user:
        abort(404)

    if request.method == "POST":
        password = request.form.get("senha", "")
        confirm_password = request.form.get("confirmar_senha", "")
        if not password:
            flash("Informe a nova senha.", "danger")
        elif password != confirm_password:
            flash("As senhas nao conferem.", "danger")
        else:
            users = read_users()
            for item in users:
                if item["id"] == user_id:
                    item["senha_hash"] = generate_password_hash(password, method="pbkdf2:sha256")
                    break
            write_users(users)
            flash(f"Senha de {user['nome']} redefinida com sucesso.", "success")
            return redirect(url_for("admin_dashboard"))

    return render_template("admin_redefinir_senha.html", user=user)


@app.route("/admin/reativar/<int:user_id>", methods=["POST"])
@admin_required
def reativar_usuario(user_id):
    users = read_users()
    for user in users:
        if user["id"] == user_id:
            user["excluido"] = False
            write_users(users)
            flash("Conta reativada.", "success")
            return redirect(url_for("admin_dashboard"))
    abort(404)


def body_fat_category(imc, age, sex):
    fat = (1.20 * imc) + (0.23 * age) - (10.8 * (1 if sex == "masculino" else 0)) - 5.4
    if sex == "masculino":
        limits = [(6, "Essencial"), (13, "Atletico"), (17, "Fitness"),
                  (25, "Aceitavel"), (float("inf"), "Obesidade")]
    else:
        limits = [(14, "Essencial"), (20, "Atletico"), (24, "Fitness"),
                  (32, "Aceitavel"), (float("inf"), "Obesidade")]
    category = "Obesidade"
    for limit, label in limits:
        if fat < limit:
            category = label
            break
    return round(fat, 1), category


def imc_category(imc):
    if imc < 18.5:
        return "Magreza", "info"
    if imc < 25:
        return "Normal", "success"
    if imc < 30:
        return "Sobrepeso", "warning"
    return "Obesidade", "danger"


@app.route("/imc/<peso>/<altura>")
def imc_result(peso, altura):
    try:
        peso = parse_br_decimal(peso)
        altura = parse_br_decimal(altura)
        age = int(request.args.get("idade", 25))
    except (TypeError, ValueError):
        abort(400)
    if peso <= 0 or altura <= 0 or age < 1 or age > 120:
        abort(400)
    sex = request.args.get("sexo", "masculino")
    if sex not in {"masculino", "feminino"}:
        sex = "masculino"

    imc = peso / (altura * altura)
    category, badge = imc_category(imc)
    ideal_weight = 22 * altura * altura
    fat, fat_category = body_fat_category(imc, age, sex)
    scale_min = 14 * altura * altura
    scale_max = 40 * altura * altura
    scale_boundaries = {
        "low": round(18.5 * altura * altura, 1),
        "normal": round(25 * altura * altura, 1),
        "high": round(30 * altura * altura, 1),
    }
    marker_position = ((peso - scale_min) / (scale_max - scale_min)) * 100
    marker_position = max(0, min(100, marker_position))
    scale_positions = {
        "low": round(((18.5 - 14) / (40 - 14)) * 100, 2),
        "normal": round(((25 - 14) / (40 - 14)) * 100, 2),
        "high": round(((30 - 14) / (40 - 14)) * 100, 2),
    }

    if category == "Normal":
        recommendation = "Mantenha uma alimentacao equilibrada e pratique atividade fisica regularmente."
    elif category == "Magreza":
        recommendation = "Procure um profissional de saude para avaliar sua alimentacao."
    elif category == "Sobrepeso":
        recommendation = "Considere atividades fisicas regulares e uma dieta equilibrada."
    else:
        recommendation = "Procure orientacao profissional para um plano seguro de acompanhamento."

    return render_template("imc.html", peso=peso, altura=altura, idade=age, sexo=sex,
                           imc=round(imc, 2), category=category, badge=badge,
                           ideal_weight=round(ideal_weight, 2), fat=fat,
                           fat_category=fat_category, recommendation=recommendation,
                           scale_min=round(scale_min, 1), scale_max=round(scale_max, 1),
                           scale_boundaries=scale_boundaries,
                           marker_position=round(marker_position, 2),
                           scale_positions=scale_positions)


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, title="Pagina nao encontrada",
                           message="O endereco solicitado nao existe."), 404


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, title="Requisicao invalida",
                           message="Verifique os dados enviados e tente novamente."), 400


if __name__ == "__main__":
    app.run(debug=True)
