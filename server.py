#!/usr/bin/env python3
"""FuelFlow 360 local web app backed by live Odoo data."""

from __future__ import annotations

import csv
import json
import mimetypes
import os
import secrets
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import xmlrpc.client

ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "web"
REQUIRED_ODOO_ENV = ("ODOO_URL", "ODOO_DB", "ODOO_USERNAME", "ODOO_API_KEY")
AUTH_FILE = ROOT / "data" / "auth_users.json"
USER_DATA_FILE = ROOT / "data" / "user_data.json"
SESSIONS: dict[str, dict[str, str]] = {}
PENDING_OTP: dict[str, dict[str, str]] = {}
DEFAULT_WORKSPACE = {"equipment": [], "requests": [], "employees": [], "locations": [], "audit": [], "notifications": []}

MODEL_CONFIG = {
    "equipment": {
        "model": "maintenance.equipment",
        "fields": ["name", "category_id", "location_id", "technician_user_id", "employee_id", "owner_user_id", "effective_date", "note"],
        "label": "Equipment",
    },
    "request": {
        "model": "maintenance.request",
        "fields": ["name", "equipment_id", "category_id", "stage_id", "priority", "maintenance_type", "user_id", "request_date", "schedule_date", "description"],
        "label": "Maintenance Request",
    },
    "employee": {
        "model": "hr.employee",
        "fields": ["name", "work_email", "job_title", "work_location", "department_id", "user_id"],
        "label": "Employee",
    },
    "location": {
        "model": "stock.location",
        "fields": ["name", "complete_name", "usage", "company_id"],
        "label": "Location",
    },
}


def count_csv_rows(name: str) -> int:
    with (ROOT / "data" / name).open(newline="", encoding="utf-8") as handle:
        return sum(1 for row in csv.DictReader(handle) if any(row.values()))


def load_auth_users() -> list[dict[str, str]]:
    if not AUTH_FILE.exists():
        return []
    return json.loads(AUTH_FILE.read_text(encoding="utf-8"))


def save_auth_users(users: list[dict[str, str]]) -> None:
    AUTH_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")


def load_user_data() -> dict[str, dict[str, list[dict[str, object]]]]:
    if not USER_DATA_FILE.exists():
        return {}
    return json.loads(USER_DATA_FILE.read_text(encoding="utf-8"))


def save_user_data(data: dict[str, dict[str, list[dict[str, object]]]]) -> None:
    USER_DATA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def workspace_for(user: dict[str, str]) -> dict[str, list[dict[str, object]]]:
    data = load_user_data()
    return data.setdefault(user["email"], json.loads(json.dumps(DEFAULT_WORKSPACE)))


def save_workspace(user: dict[str, str], workspace: dict[str, list[dict[str, object]]]) -> None:
    data = load_user_data()
    data[user["email"]] = workspace
    save_user_data(data)


def add_audit(user: dict[str, str], action: str, kind: str, record_id: int | None, note: str) -> None:
    if is_admin(user):
        return
    workspace = workspace_for(user)
    workspace["audit"].append({
        "id": len(workspace["audit"]) + 1,
        "action": action,
        "kind": kind,
        "record_id": record_id,
        "note": note,
    })
    save_workspace(user, workspace)


def add_notification(user: dict[str, str], title: str, body: str) -> None:
    if is_admin(user):
        return
    workspace = workspace_for(user)
    workspace["notifications"].append({
        "id": len(workspace["notifications"]) + 1,
        "title": title,
        "body": body,
        "read": False,
    })
    save_workspace(user, workspace)


def booking_conflict(user: dict[str, str], equipment_id: object, schedule_date: str) -> bool:
    if not schedule_date:
        return False
    workspace = workspace_for(user)
    for item in workspace["requests"]:
        if str(item.get("equipment_id", "")).strip() == str(equipment_id).strip() and str(item.get("schedule_date", "")).strip() == schedule_date:
            return True
    return False


def auth_header(headers) -> str:
    return headers.get("Authorization", "").replace("Bearer ", "").strip()


def current_user(headers) -> dict[str, str] | None:
    token = ""
    cookie = headers.get("Cookie", "")
    for part in cookie.split(";"):
        name, _, value = part.strip().partition("=")
        if name == "fuelflow_token":
            token = value.strip()
            break
    if not token:
        token = auth_header(headers)
    return SESSIONS.get(token)


def require_session(headers) -> dict[str, str]:
    user = current_user(headers)
    if not user:
        raise RuntimeError("Not authenticated")
    return user


def is_admin(user: dict[str, str] | None) -> bool:
    return bool(user and user.get("role") == "admin")


def env_status() -> dict[str, object]:
    present = {name: bool(os.getenv(name)) for name in REQUIRED_ODOO_ENV}
    return {
        "odoo_ready": all(present.values()),
        "openai_ready": bool(os.getenv("OPENAI_API_KEY")),
        "required": present,
        "counts": {
            "categories": count_csv_rows("odoo_equipment_categories.csv"),
            "employees": count_csv_rows("odoo_employees.csv"),
            "equipment": count_csv_rows("odoo_equipment.csv"),
            "maintenance_requests": count_csv_rows("odoo_maintenance_requests.csv"),
        },
    }


def auth_status() -> dict[str, object]:
    users = load_auth_users()
    return {
        "admin_user": "admin",
        "admin_password": "1234",
        "registered_users": len(users),
        "has_pending_otp": bool(PENDING_OTP),
    }


def odoo_config() -> dict[str, str]:
    missing = [name for name in REQUIRED_ODOO_ENV if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing Odoo credentials: " + ", ".join(missing))
    return {name: os.environ[name].rstrip("/") for name in REQUIRED_ODOO_ENV}


def try_send_otp_email(email: str, otp: str) -> bool:
    try:
        config = odoo_config()
        models, uid = connect_odoo(config)
        field_names = get_field_names(models, config, uid, "mail.mail")
        values: dict[str, object] = {
            "subject": "FuelFlow 360 signup OTP",
            "body_html": f"<p>Your FuelFlow 360 OTP is <strong>{otp}</strong>.</p>",
            "email_to": email,
        }
        payload = {key: value for key, value in values.items() if key in field_names}
        if "state" in field_names:
            payload["state"] = "outgoing"
        mail_id = execute(models, config, uid, "mail.mail", "create", payload)
        try:
            execute(models, config, uid, "mail.mail", "send", [mail_id])
        except Exception:
            pass
        return True
    except Exception:
        return False


def connect_odoo(config: dict[str, str]) -> tuple[xmlrpc.client.ServerProxy, int]:
    common = xmlrpc.client.ServerProxy(f"{config['ODOO_URL']}/xmlrpc/2/common")
    uid = common.authenticate(config["ODOO_DB"], config["ODOO_USERNAME"], config["ODOO_API_KEY"], {})
    if not uid:
        raise RuntimeError("Odoo authentication failed")
    models = xmlrpc.client.ServerProxy(f"{config['ODOO_URL']}/xmlrpc/2/object")
    return models, uid


def execute(models: xmlrpc.client.ServerProxy, config: dict[str, str], uid: int, model: str, method: str, *args: object, **kwargs: object) -> object:
    return models.execute_kw(config["ODOO_DB"], uid, config["ODOO_API_KEY"], model, method, list(args), kwargs)


def get_field_names(models: xmlrpc.client.ServerProxy, config: dict[str, str], uid: int, model: str) -> set[str]:
    fields = execute(models, config, uid, model, "fields_get", attributes=["string"])
    return set(fields.keys())


def x2many_name(value: object) -> str:
    if isinstance(value, list) and len(value) >= 2:
        return str(value[1])
    return ""


def int_or_none(value: object) -> int | None:
    try:
        if value in ("", None):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def build_record_values(kind: str, payload: dict[str, object], field_names: set[str]) -> dict[str, object]:
    data: dict[str, object] = {}
    if kind == "equipment":
        for key in ["name", "effective_date", "note"]:
            value = str(payload.get(key, "")).strip()
            if key in field_names and value:
                data[key] = value
        for key in ["category_id", "location_id", "technician_user_id", "employee_id", "owner_user_id"]:
            value = int_or_none(payload.get(key))
            if key in field_names and value is not None:
                data[key] = value
    elif kind == "request":
        for key in ["name", "maintenance_type", "description", "request_date", "schedule_date"]:
            value = str(payload.get(key, "")).strip()
            if key in field_names and value:
                data[key] = value
        if "priority" in field_names:
            priority = str(payload.get("priority", "2")).strip() or "2"
            data["priority"] = priority
        for key in ["equipment_id", "category_id", "stage_id", "user_id"]:
            value = int_or_none(payload.get(key))
            if key in field_names and value is not None:
                data[key] = value
    elif kind == "employee":
        for key in ["name", "work_email", "job_title", "work_location"]:
            value = str(payload.get(key, "")).strip()
            if key in field_names and value:
                data[key] = value
        for key in ["department_id", "user_id"]:
            value = int_or_none(payload.get(key))
            if key in field_names and value is not None:
                data[key] = value
    elif kind == "location":
        for key in ["name", "complete_name", "usage"]:
            value = str(payload.get(key, "")).strip()
            if key in field_names and value:
                data[key] = value
        company_id = int_or_none(payload.get("company_id"))
        if "company_id" in field_names and company_id is not None:
            data["company_id"] = company_id
    return data


def read_data(user: dict[str, str] | None) -> dict[str, object]:
    if not is_admin(user):
        workspace = workspace_for(user)
        equipment = workspace.get("equipment", [])
        requests = workspace.get("requests", [])
        employees = workspace.get("employees", [])
        locations = workspace.get("locations", [])
        return {
            "equipment": equipment,
            "requests": requests,
            "employees": employees,
            "locations": locations,
            "audit": workspace.get("audit", []),
            "notifications": workspace.get("notifications", []),
            "summary": {
                "equipment": len(equipment),
                "requests": len(requests),
                "employees": len(employees),
                "locations": len(locations),
                "by_location": {},
                "by_category": {},
                "by_stage": {},
            },
        }

    config = odoo_config()
    models, uid = connect_odoo(config)
    equipment_fields = get_field_names(models, config, uid, MODEL_CONFIG["equipment"]["model"])
    request_fields = get_field_names(models, config, uid, MODEL_CONFIG["request"]["model"])
    employee_fields = get_field_names(models, config, uid, MODEL_CONFIG["employee"]["model"])
    location_fields = get_field_names(models, config, uid, MODEL_CONFIG["location"]["model"])

    equipment = execute(
        models,
        config,
        uid,
        MODEL_CONFIG["equipment"]["model"],
        "search_read",
        [],
        fields=[f for f in MODEL_CONFIG["equipment"]["fields"] if f in equipment_fields],
        limit=100,
    )
    requests = execute(
        models,
        config,
        uid,
        MODEL_CONFIG["request"]["model"],
        "search_read",
        [],
        fields=[f for f in MODEL_CONFIG["request"]["fields"] if f in request_fields],
        limit=100,
        order="schedule_date desc",
    )
    employees = execute(
        models,
        config,
        uid,
        MODEL_CONFIG["employee"]["model"],
        "search_read",
        [],
        fields=[f for f in MODEL_CONFIG["employee"]["fields"] if f in employee_fields],
        limit=100,
        order="name asc",
    )
    locations = execute(
        models,
        config,
        uid,
        MODEL_CONFIG["location"]["model"],
        "search_read",
        [["usage", "=", "internal"]],
        fields=[f for f in MODEL_CONFIG["location"]["fields"] if f in location_fields],
        limit=100,
        order="name asc",
    )

    by_location = Counter(x2many_name(item.get("location_id")) or "Unassigned" for item in equipment)
    by_category = Counter(x2many_name(item.get("category_id")) or "Uncategorized" for item in equipment)
    by_stage = Counter(x2many_name(item.get("stage_id")) or "Unknown" for item in requests)

    return {
        "equipment": equipment,
        "requests": requests,
        "employees": employees,
        "locations": locations,
        "audit": [],
        "notifications": [],
        "summary": {
            "equipment": len(equipment),
            "requests": len(requests),
            "employees": len(employees),
            "locations": len(locations),
            "by_location": dict(by_location),
            "by_category": dict(by_category),
            "by_stage": dict(by_stage),
        },
    }


def crud_list(kind: str, user: dict[str, str] | None) -> list[dict[str, object]]:
    if not is_admin(user):
        workspace = workspace_for(user)
        collection = {"equipment": "equipment", "request": "requests", "employee": "employees", "location": "locations"}[kind]
        return workspace.get(collection, [])
    config = odoo_config()
    models, uid = connect_odoo(config)
    model = MODEL_CONFIG[kind]["model"]
    fields = get_field_names(models, config, uid, model)
    return execute(
        models,
        config,
        uid,
        model,
        "search_read",
        [],
        fields=[f for f in MODEL_CONFIG[kind]["fields"] if f in fields],
        limit=200,
        order="name asc",
    )


def crud_create(kind: str, payload: dict[str, object], user: dict[str, str] | None) -> dict[str, object]:
    if not is_admin(user):
        workspace = workspace_for(user)
        collection = {"equipment": "equipment", "request": "requests", "employee": "employees", "location": "locations"}[kind]
        record_id = (max([item.get("id", 0) for item in workspace[collection]] or [0]) + 1)
        record = {"id": record_id, **payload}
        if kind == "request" and booking_conflict(user, payload.get("equipment_id"), str(payload.get("schedule_date", "")).strip()):
            raise RuntimeError("Booking conflict for this asset and date")
        workspace[collection].append(record)
        save_workspace(user, workspace)
        add_audit(user, "create", kind, record_id, f"Created {kind}")
        add_notification(user, f"Created {MODEL_CONFIG[kind]['label']}", f"Record #{record_id} was created.")
        return {"id": record_id, "kind": kind}
    config = odoo_config()
    models, uid = connect_odoo(config)
    model = MODEL_CONFIG[kind]["model"]
    field_names = get_field_names(models, config, uid, model)
    values = build_record_values(kind, payload, field_names)
    if "name" not in values:
        raise RuntimeError("Missing name")
    record_id = execute(models, config, uid, model, "create", values)
    return {"id": record_id, "kind": kind}


def crud_update(kind: str, record_id: int, payload: dict[str, object], user: dict[str, str] | None) -> dict[str, object]:
    if not is_admin(user):
        workspace = workspace_for(user)
        collection = {"equipment": "equipment", "request": "requests", "employee": "employees", "location": "locations"}[kind]
        for row in workspace[collection]:
            if row.get("id") == record_id:
                row.update(payload)
                break
        save_workspace(user, workspace)
        add_audit(user, "update", kind, record_id, f"Updated {kind}")
        add_notification(user, f"Updated {MODEL_CONFIG[kind]['label']}", f"Record #{record_id} was updated.")
        return {"id": record_id, "kind": kind}
    config = odoo_config()
    models, uid = connect_odoo(config)
    model = MODEL_CONFIG[kind]["model"]
    field_names = get_field_names(models, config, uid, model)
    values = build_record_values(kind, payload, field_names)
    if values:
        execute(models, config, uid, model, "write", [record_id], values)
    return {"id": record_id, "kind": kind}


def crud_delete(kind: str, record_id: int, user: dict[str, str] | None) -> dict[str, object]:
    if not is_admin(user):
        workspace = workspace_for(user)
        collection = {"equipment": "equipment", "request": "requests", "employee": "employees", "location": "locations"}[kind]
        workspace[collection] = [row for row in workspace[collection] if row.get("id") != record_id]
        save_workspace(user, workspace)
        add_audit(user, "delete", kind, record_id, f"Deleted {kind}")
        add_notification(user, f"Deleted {MODEL_CONFIG[kind]['label']}", f"Record #{record_id} was deleted.")
        return {"id": record_id, "kind": kind}
    config = odoo_config()
    models, uid = connect_odoo(config)
    model = MODEL_CONFIG[kind]["model"]
    execute(models, config, uid, model, "unlink", [record_id])
    return {"id": record_id, "kind": kind}


def create_maintenance_request(payload: dict[str, object]) -> dict[str, object]:
    config = odoo_config()
    models, uid = connect_odoo(config)
    request_fields = get_field_names(models, config, uid, "maintenance.request")

    equipment_name = str(payload.get("equipment_name", "")).strip()
    title = str(payload.get("title", "")).strip()
    category_name = str(payload.get("category_name", "")).strip()
    description = str(payload.get("description", "")).strip()
    date_requested = str(payload.get("schedule_date", "")).strip()
    priority = str(payload.get("priority", "2")).strip()

    equipment_ids = execute(models, config, uid, "maintenance.equipment", "search", [["name", "=", equipment_name]], limit=1)
    if not equipment_ids:
        raise RuntimeError("Equipment not found")

    values: dict[str, object] = {"name": title, "equipment_id": equipment_ids[0]}
    if "description" in request_fields:
        values["description"] = description
    if "schedule_date" in request_fields and date_requested:
        values["schedule_date"] = date_requested
    if "request_date" in request_fields:
        values["request_date"] = date_requested or None
    if "priority" in request_fields:
        values["priority"] = priority
    if "category_id" in request_fields and category_name:
        category_ids = execute(models, config, uid, "maintenance.equipment.category", "search", [["name", "=", category_name]], limit=1)
        if category_ids:
            values["category_id"] = category_ids[0]

    request_id = execute(models, config, uid, "maintenance.request", "create", values)
    return {"id": request_id, "name": title, "equipment_name": equipment_name}


def read_copilot_answer(question: str) -> str:
    from odoo_copilot import call_openai, context_to_text, local_answer, read_odoo_context

    context = read_odoo_context()
    context_text = context_to_text(context)
    return call_openai(question, context_text) or local_answer(question, context)


def qr_url(kind: str, record_id: int) -> str:
    data = f"FuelFlow360:{kind}:{record_id}"
    return "https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=" + data


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            if current_user(self.headers):
                self.serve_static("/index.html")
            else:
                self.serve_static("/login.html")
            return
        if parsed.path == "/login":
            self.serve_static("/login.html")
            return
        if parsed.path == "/api/status":
            self.send_json(env_status())
            return
        if parsed.path == "/api/auth/status":
            self.send_json(auth_status())
            return
        if parsed.path == "/api/me":
            user = current_user(self.headers)
            if not user:
                self.send_json({"authenticated": False}, HTTPStatus.UNAUTHORIZED)
            else:
                self.send_json({"authenticated": True, "user": user})
            return
        if parsed.path == "/api/audit":
            try:
                user = require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            if is_admin(user):
                self.send_json({"items": []})
            else:
                self.send_json({"items": workspace_for(user).get("audit", [])})
            return
        if parsed.path == "/api/notifications":
            try:
                user = require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            workspace = workspace_for(user) if not is_admin(user) else {"notifications": []}
            self.send_json({"items": workspace.get("notifications", [])})
            return
        if parsed.path == "/api/qr":
            try:
                require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            query = parse_qs(parsed.query)
            kind = query.get("kind", [""])[0]
            record_id = int(query.get("id", ["0"])[0] or 0)
            self.send_json({"url": qr_url(kind, record_id)})
            return
        if parsed.path == "/api/data":
            try:
                user = require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            try:
                self.send_json(read_data(user))
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/copilot":
            try:
                user = require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            if not is_admin(user):
                self.send_json({"answer": "Copilot is available for the admin demo workspace."})
                return
            try:
                question = parse_qs(parsed.query).get("q", [""])[0].strip()
                if not question:
                    raise RuntimeError("Missing question")
                self.send_json({"answer": read_copilot_answer(question)})
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/maintenance-requests":
            try:
                user = require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            payload = json.loads(body or "{}")
            try:
                if is_admin(user):
                    result = create_maintenance_request(payload)
                else:
                    result = crud_create("request", payload, user)
                self.send_json(result, HTTPStatus.CREATED)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path.startswith("/api/"):
            self.handle_crud("POST", parsed.path)
            return
        if parsed.path.startswith("/api/") and parsed.path.split("/")[2] in MODEL_CONFIG:
            try:
                require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            self.handle_crud("POST", parsed.path)
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_PATCH(self) -> None:
        try:
            user = require_session(self.headers)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
            return
        self.handle_crud("PATCH", urlparse(self.path).path, user)

    def do_DELETE(self) -> None:
        try:
            user = require_session(self.headers)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
            return
        self.handle_crud("DELETE", urlparse(self.path).path, user)

    def do_POST_AUTH(self, action: str) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        payload = json.loads(body or "{}")
        try:
            if action == "login":
                username = str(payload.get("username", "")).strip()
                password = str(payload.get("password", "")).strip()
                if username == "admin" and password == "1234":
                    token = secrets.token_urlsafe(24)
                    SESSIONS[token] = {"username": "admin", "role": "admin", "email": "admin@fuelflow.local"}
                    self.send_json({"token": token, "user": SESSIONS[token]}, extra_headers={"Set-Cookie": f"fuelflow_token={token}; Path=/; SameSite=Lax"})
                    return
                users = load_auth_users()
                user = next((row for row in users if row["email"].lower() == username.lower() and row["password"] == password), None)
                if not user:
                    raise RuntimeError("Invalid username or password")
                token = secrets.token_urlsafe(24)
                SESSIONS[token] = {"username": user["name"], "role": "user", "email": user["email"]}
                self.send_json({"token": token, "user": SESSIONS[token]}, extra_headers={"Set-Cookie": f"fuelflow_token={token}; Path=/; SameSite=Lax"})
                return
            if action == "signup-request":
                name = str(payload.get("name", "")).strip()
                email = str(payload.get("email", "")).strip()
                password = str(payload.get("password", "")).strip()
                if not name or not email or not password:
                    raise RuntimeError("Missing signup details")
                otp = f"{secrets.randbelow(900000) + 100000}"
                PENDING_OTP[email.lower()] = {"name": name, "email": email, "password": password, "otp": otp}
                sent = try_send_otp_email(email, otp)
                self.send_json({"sent": sent, "email": email, "otp": None if sent else otp})
                return
            if action == "signup-verify":
                email = str(payload.get("email", "")).strip().lower()
                otp = str(payload.get("otp", "")).strip()
                pending = PENDING_OTP.get(email)
                if not pending or pending["otp"] != otp:
                    raise RuntimeError("Invalid OTP")
                users = load_auth_users()
                if not any(row["email"].lower() == email for row in users):
                    users.append({"name": pending["name"], "email": pending["email"], "password": pending["password"]})
                    save_auth_users(users)
                del PENDING_OTP[email]
                token = secrets.token_urlsafe(24)
                SESSIONS[token] = {"username": pending["name"], "role": "user", "email": pending["email"]}
                self.send_json({"token": token, "user": SESSIONS[token]}, extra_headers={"Set-Cookie": f"fuelflow_token={token}; Path=/; SameSite=Lax"})
                return
            raise RuntimeError("Unknown auth action")
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_crud(self, method: str, path: str, user: dict[str, str]) -> None:
        parts = [part for part in path.split("/") if part]
        if len(parts) != 3 or parts[0] != "api" or parts[1] not in MODEL_CONFIG:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        kind = parts[1]
        record_id = int(parts[2])
        try:
            if method == "DELETE":
                result = crud_delete(kind, record_id)
                self.send_json(result)
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            payload = json.loads(body or "{}")
            if method == "POST":
                result = crud_create(kind, payload, user)
            else:
                result = crud_update(kind, record_id, payload, user)
            self.send_json(result, HTTPStatus.CREATED if method == "POST" else HTTPStatus.OK)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def serve_static(self, path: str) -> None:
        relative = "index.html" if path in {"", "/"} else path.lstrip("/")
        target = (PUBLIC_DIR / relative).resolve()
        if not str(target).startswith(str(PUBLIC_DIR.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        payload = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, payload: object, status: HTTPStatus = HTTPStatus.OK, extra_headers: dict[str, str] | None = None) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/auth/login":
            self.do_POST_AUTH("login")
            return
        if parsed.path == "/api/auth/signup-request":
            self.do_POST_AUTH("signup-request")
            return
        if parsed.path == "/api/auth/signup-verify":
            self.do_POST_AUTH("signup-verify")
            return
        if parsed.path == "/api/maintenance-requests":
            try:
                require_session(self.headers)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            payload = json.loads(body or "{}")
            try:
                result = create_maintenance_request(payload)
                self.send_json(result, HTTPStatus.CREATED)
            except Exception as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        self.send_error(HTTPStatus.NOT_FOUND)


def main() -> int:
    port = int(os.getenv("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"FuelFlow 360 web app running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
