#!/usr/bin/env python3
"""FuelFlow 360 AI Operations Copilot for real Odoo data.

This script connects to an Odoo 18 database through XML-RPC, reads native
Maintenance app records, and answers a question from that live context.
It does not use local CSV demo data as a substitute for Odoo.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import xmlrpc.client


REQUIRED_ENV = ("ODOO_URL", "ODOO_DB", "ODOO_USERNAME", "ODOO_API_KEY")


def require_env() -> dict[str, str]:
    missing = [name for name in REQUIRED_ENV if not os.getenv(name)]
    if missing:
        raise SystemExit(
            "Missing Odoo credentials: "
            + ", ".join(missing)
            + "\nSet them first, then rerun the command."
        )
    return {name: os.environ[name].rstrip("/") for name in REQUIRED_ENV}


def connect_odoo(config: dict[str, str]) -> tuple[xmlrpc.client.ServerProxy, int]:
    common = xmlrpc.client.ServerProxy(f"{config['ODOO_URL']}/xmlrpc/2/common")
    uid = common.authenticate(
        config["ODOO_DB"],
        config["ODOO_USERNAME"],
        config["ODOO_API_KEY"],
        {},
    )
    if not uid:
        raise SystemExit("Odoo authentication failed. Check database, user, and API key.")
    models = xmlrpc.client.ServerProxy(f"{config['ODOO_URL']}/xmlrpc/2/object")
    return models, uid


def execute(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    model: str,
    method: str,
    *args: object,
    **kwargs: object,
) -> object:
    return models.execute_kw(
        config["ODOO_DB"],
        uid,
        config["ODOO_API_KEY"],
        model,
        method,
        list(args),
        kwargs,
    )


def existing_fields(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    model: str,
    requested: list[str],
) -> list[str]:
    fields = execute(models, config, uid, model, "fields_get", attributes=["string"])
    return [field for field in requested if field in fields]


def search_read_safe(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    model: str,
    domain: list[object],
    requested_fields: list[str],
    limit: int = 50,
) -> list[dict[str, object]]:
    fields = existing_fields(models, config, uid, model, requested_fields)
    return execute(
        models,
        config,
        uid,
        model,
        "search_read",
        domain,
        fields=fields,
        limit=limit,
    )


def read_odoo_context() -> dict[str, list[dict[str, object]]]:
    config = require_env()
    models, uid = connect_odoo(config)
    equipment = search_read_safe(
        models,
        config,
        uid,
        "maintenance.equipment",
        [],
        [
            "name",
            "category_id",
            "location_id",
            "technician_user_id",
            "owner_user_id",
            "employee_id",
            "effective_date",
            "note",
        ],
    )
    requests = search_read_safe(
        models,
        config,
        uid,
        "maintenance.request",
        [],
        [
            "name",
            "equipment_id",
            "category_id",
            "stage_id",
            "priority",
            "maintenance_type",
            "user_id",
            "request_date",
            "schedule_date",
            "description",
        ],
    )
    return {"equipment": equipment, "maintenance_requests": requests}


def display_value(value: object) -> str:
    if isinstance(value, list) and len(value) >= 2:
        return str(value[1])
    if value in (False, None):
        return ""
    return str(value)


def context_to_text(context: dict[str, list[dict[str, object]]]) -> str:
    equipment_lines = []
    for item in context["equipment"]:
        equipment_lines.append(
            "- "
            + " | ".join(
                part
                for part in [
                    display_value(item.get("name")),
                    display_value(item.get("category_id")),
                    display_value(item.get("location_id")),
                    display_value(item.get("technician_user_id")),
                    display_value(item.get("employee_id")),
                ]
                if part
            )
        )

    request_lines = []
    for request in context["maintenance_requests"]:
        request_lines.append(
            "- "
            + " | ".join(
                part
                for part in [
                    display_value(request.get("name")),
                    f"asset={display_value(request.get('equipment_id'))}",
                    f"stage={display_value(request.get('stage_id'))}",
                    f"priority={display_value(request.get('priority'))}",
                    f"scheduled={display_value(request.get('schedule_date'))}",
                ]
                if part and part.split("=", 1)[-1]
            )
        )

    return "\n".join(
        [
            "Odoo maintenance equipment:",
            *(equipment_lines or ["- No equipment records found."]),
            "",
            "Odoo maintenance requests:",
            *(request_lines or ["- No maintenance request records found."]),
        ]
    )


def local_answer(question: str, context: dict[str, list[dict[str, object]]]) -> str:
    question_lower = question.lower()
    requests = context["maintenance_requests"]
    if not requests:
        return "No maintenance requests were found in Odoo."

    if "maintenance" in question_lower or "need" in question_lower or "open" in question_lower:
        lines = ["Maintenance requests found in Odoo:"]
        for request in requests:
            lines.append(
                "- "
                + ", ".join(
                    part
                    for part in [
                        display_value(request.get("equipment_id")) or display_value(request.get("name")),
                        f"stage {display_value(request.get('stage_id'))}",
                        f"priority {display_value(request.get('priority'))}",
                        f"scheduled {display_value(request.get('schedule_date'))}",
                    ]
                    if part.split(" ", 1)[-1]
                )
            )
        return "\n".join(lines)

    return context_to_text(context)


def call_openai(question: str, context_text: str) -> str | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None

    payload = {
        "model": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        "input": (
            "You are the FuelFlow 360 operations copilot. "
            "Answer only from the live Odoo Maintenance context below. "
            "If the data is insufficient, say what is missing.\n\n"
            f"{context_text}\n\nQuestion: {question}"
        ),
        "max_output_tokens": 500,
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"OpenAI unavailable, using deterministic Odoo summary: {exc}", file=sys.stderr)
        return None

    chunks: list[str] = []
    for item in data.get("output", []):
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                chunks.append(content.get("text", ""))
    return "\n".join(chunk for chunk in chunks if chunk).strip() or None


def main() -> int:
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: python3 odoo_copilot.py "Which assets need maintenance?"')
        return 2

    context = read_odoo_context()
    context_text = context_to_text(context)
    answer = call_openai(question, context_text) or local_answer(question, context)
    print("FuelFlow 360 Odoo Operations Copilot")
    print("=" * 39)
    print(f"Question: {question}\n")
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
