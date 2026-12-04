from functools import wraps

from flask import render_template, session

from database import get_user_by_id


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
