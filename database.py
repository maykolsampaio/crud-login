import json
import math
import os
from datetime import datetime

from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
DATABASE_FILE = os.path.join(DATA_DIR, "database.json")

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


def parse_br_decimal(value):
    text = str(value).strip().replace("\u00a0", "")
    if not text:
        raise ValueError
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    return float(text)


def format_br_decimal(value, decimals=None):
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if decimals is None:
        text = f"{number:.15f}".rstrip("0").rstrip(".")
    else:
        text = f"{number:.{decimals}f}"
    return text.replace(".", ",")


def format_br_datetime(value):
    if not value:
        return "-"
    try:
        date_value = datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        try:
            date_value = datetime.strptime(str(value), "%d/%m/%Y %H:%M:%S")
        except ValueError:
            return str(value)
    return date_value.strftime("%d/%m/%Y %H:%M")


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
