import os
from datetime import datetime
from flask import Flask, request, redirect, url_for, jsonify, render_template, make_response
import redis
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Todo

app = Flask(__name__)

def _env(name: str, *, cast=str, required: bool = False, default=None):
    val = os.getenv(name, default)
    if required and (val is None or (isinstance(val, str) and val.strip() == "")):
        raise RuntimeError(f"Missing required environment variable: {name}")
    if cast is not str and val is not None:
        try:
            return cast(val)
        except Exception as e:
            raise RuntimeError(f"Invalid value for {name!r}: {val!r} (cast {cast.__name__})") from e
    return val

REDIS_HOST = _env("REDIS_HOST", required=True)
REDIS_PORT = _env("REDIS_PORT", cast=int, required=True)
REDIS_DB = _env("REDIS_DB", cast=int, required=True)
REDIS_PASSWORD = _env("REDIS_PASSWORD", required=True)
REDIS_KEY = _env("REDIS_KEY", required=True)

r = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    password=REDIS_PASSWORD,
    decode_responses=True,
)

DATABASE_URL = _env("DATABASE_URL", required=True)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

def get_filtered_todos(s, filter_value: str | None):
    q = s.query(Todo).order_by(Todo.created_at.desc(), Todo.id.desc())
    if filter_value == "active":
        q = q.filter(Todo.done.is_(False))
    elif filter_value == "done":
        q = q.filter(Todo.done.is_(True))
    return q.all()

@app.route("/", methods=["GET"])
def home():
    skip_once = request.cookies.get("skip_visit") == "1"

    try:
        if skip_once:
            raw = r.get(REDIS_KEY)
            visit_count = int(raw) if raw is not None else 0
        else:
            visit_count = r.incr(REDIS_KEY)
    except Exception:
        visit_count = "redis unavailable"

    filter_value = request.args.get("filter")
    with SessionLocal() as s:
        todos = get_filtered_todos(s, filter_value)

    resp = make_response(render_template(
        "index.html",
        todos=todos,
        visit_count=visit_count,
        filter=filter_value or "",
    ))

    if skip_once:
        resp.delete_cookie("skip_visit", path="/", samesite="Lax")

    return resp

def _redirect_home_with_skip(filter_value: str | None = ""):
    resp = redirect(url_for("home", filter=filter_value or ""))
    resp.set_cookie("skip_visit", "1", max_age=10, path="/", samesite="Lax")
    return resp

@app.route("/todos", methods=["POST"])
def create_todo():
    title = (request.form.get("title") or "").strip()
    if title:
        with SessionLocal() as s:
            s.add(Todo(title=title))
            s.commit()
    return _redirect_home_with_skip()

@app.route("/todos/<int:todo_id>/toggle", methods=["POST"])
def toggle_todo(todo_id: int):
    with SessionLocal() as s:
        t = s.get(Todo, todo_id)
        if t:
            t.done = not bool(t.done)
            s.commit()
    return _redirect_home_with_skip(request.args.get("filter"))

@app.route("/todos/<int:todo_id>/delete", methods=["POST"])
def delete_todo(todo_id: int):
    with SessionLocal() as s:
        t = s.get(Todo, todo_id)
        if t:
            s.delete(t)
            s.commit()
    return _redirect_home_with_skip(request.args.get("filter"))

@app.route("/todos/clear-done", methods=["POST"])
def clear_done():
    with SessionLocal() as s:
        s.query(Todo).filter(Todo.done.is_(True)).delete(synchronize_session=False)
        s.commit()
    return _redirect_home_with_skip(request.args.get("filter"))

@app.route("/todos.json", methods=["GET"])
def todos_json():
    with SessionLocal() as s:
        todos = s.query(Todo).order_by(Todo.created_at.desc(), Todo.id.desc()).all()
    return jsonify([{"id": t.id, "title": t.title, "done": bool(t.done), "created_at": t.created_at.isoformat()} for t in todos])

@app.route("/count")
def count():
    try:
        new_value = r.incr(REDIS_KEY)
        return f"Visit count: {new_value}\n"
    except Exception as e:
        return (f"Error talking to Redis: {e}\n", 500)

@app.route("/healthz")
def health():
    try:
        r.ping()
        return "ok\n"
    except Exception as e:
        return (f"redis error: {e}\n", 500)

@app.route("/db/health")
def db_health():
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return "ok\n"
    except Exception as e:
        return (f"db error: {e}\n", 500)

if __name__ == "__main__":
    host = _env("APP_HOST", required=False, default="0.0.0.0")
    port = _env("APP_PORT", cast=int, required=False, default=5000)
    app.run(host=host, port=port)
