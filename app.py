import os
import secrets

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from auth import admin_required, login_required
from database import (
    create_user,
    ensure_database,
    format_br_datetime,
    format_br_decimal,
    get_user_by_email,
    get_user_by_id,
    parse_profile_measurements,
    parse_br_decimal,
    read_users,
    save_user_photo,
    write_users,
)
from fitness import body_fat_category, imc_category

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)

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
