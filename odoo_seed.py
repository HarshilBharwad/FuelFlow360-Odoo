#!/usr/bin/env python3
"""Seed FuelFlow 360 MVP data into real Odoo native models."""

from __future__ import annotations

import csv
import os
import sys
import xmlrpc.client
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
REQUIRED_ENV = ("ODOO_URL", "ODOO_DB", "ODOO_USERNAME", "ODOO_API_KEY")


def require_env() -> dict[str, str]:
    missing = [name for name in REQUIRED_ENV if not os.getenv(name)]
    if missing:
        raise SystemExit(
            "Missing Odoo credentials: "
            + ", ".join(missing)
            + "\nCopy .env.example values into your shell, then rerun this command."
        )
    return {name: os.environ[name].rstrip("/") for name in REQUIRED_ENV}


def read_csv(name: str) -> list[dict[str, str]]:
    with (DATA_DIR / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def connect(config: dict[str, str]) -> tuple[xmlrpc.client.ServerProxy, int]:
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


def fields_for(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    model: str,
) -> set[str]:
    fields = execute(models, config, uid, model, "fields_get", attributes=["string"])
    return set(fields.keys())


def create_or_find(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    model: str,
    name: str,
    values: dict[str, object] | None = None,
) -> int:
    existing = execute(models, config, uid, model, "search", [["name", "=", name]], limit=1)
    if existing:
        return int(existing[0])
    payload = {"name": name}
    if values:
        payload.update(values)
    return int(execute(models, config, uid, model, "create", payload))


def filtered_values(available_fields: set[str], values: dict[str, object]) -> dict[str, object]:
    return {key: value for key, value in values.items() if key in available_fields and value not in ("", None)}


def seed_categories(models: xmlrpc.client.ServerProxy, config: dict[str, str], uid: int) -> dict[str, int]:
    category_ids: dict[str, int] = {}
    for row in read_csv("odoo_equipment_categories.csv"):
        name = row["Name"].strip()
        category_ids[name] = create_or_find(models, config, uid, "maintenance.equipment.category", name)
    return category_ids


def seed_employees(models: xmlrpc.client.ServerProxy, config: dict[str, str], uid: int) -> dict[str, int]:
    employee_fields = fields_for(models, config, uid, "hr.employee")
    employee_ids: dict[str, int] = {}
    for row in read_csv("odoo_employees.csv"):
        name = row["Name"].strip()
        values = filtered_values(
            employee_fields,
            {
                "work_email": row["Work Email"].strip(),
                "job_title": row["Job Position"].strip(),
                "work_location": row["Work Location"].strip(),
            },
        )
        employee_ids[name] = create_or_find(models, config, uid, "hr.employee", name, values)
    return employee_ids


def seed_equipment(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    category_ids: dict[str, int],
    employee_ids: dict[str, int],
) -> dict[str, int]:
    equipment_fields = fields_for(models, config, uid, "maintenance.equipment")
    location_ids: dict[str, int] = {}
    if "location_id" in equipment_fields:
        location_field = execute(models, config, uid, "maintenance.equipment", "fields_get", ["location_id"])
        location_model = location_field["location_id"]["relation"]
        for row in read_csv("odoo_equipment.csv"):
            branch = row["Location"].strip()
            if branch in location_ids:
                continue
            location_ids[branch] = create_or_find(models, config, uid, location_model, branch)

    equipment_ids: dict[str, int] = {}
    for row in read_csv("odoo_equipment.csv"):
        name = row["Name"].strip()
        values = {
            "category_id": category_ids.get(row["Equipment Category"].strip()),
            "location_id": location_ids.get(row["Location"].strip()),
            "effective_date": row["Effective Date"].strip(),
            "note": row["Description"].strip(),
        }
        if "employee_id" in equipment_fields and row["Technician"].strip() in employee_ids:
            values["employee_id"] = employee_ids[row["Technician"].strip()]
        if "equipment_assign_to" in equipment_fields:
            values["equipment_assign_to"] = "employee" if "employee_id" in values else "department"
        equipment_ids[name] = create_or_find(
            models,
            config,
            uid,
            "maintenance.equipment",
            name,
            filtered_values(equipment_fields, values),
        )
    return equipment_ids


def priority_value(label: str) -> str:
    return {"Low": "1", "Medium": "2", "High": "3"}.get(label.strip(), "1")


def seed_requests(
    models: xmlrpc.client.ServerProxy,
    config: dict[str, str],
    uid: int,
    category_ids: dict[str, int],
    equipment_ids: dict[str, int],
) -> list[int]:
    request_fields = fields_for(models, config, uid, "maintenance.request")
    request_ids: list[int] = []
    for row in read_csv("odoo_maintenance_requests.csv"):
        name = row["Subject"].strip()
        values = {
            "equipment_id": equipment_ids.get(row["Equipment"].strip()),
            "category_id": category_ids.get(row["Category"].strip()),
            "maintenance_type": row["Maintenance Type"].strip().lower(),
            "priority": priority_value(row["Priority"]),
            "request_date": row["Request Date"].strip(),
            "schedule_date": row["Scheduled Date"].strip(),
            "description": row["Description"].strip(),
        }
        existing = execute(models, config, uid, "maintenance.request", "search", [["name", "=", name]], limit=1)
        if existing:
            request_ids.append(int(existing[0]))
            continue
        payload = {"name": name}
        payload.update(filtered_values(request_fields, values))
        request_ids.append(int(execute(models, config, uid, "maintenance.request", "create", payload)))
    return request_ids


def main() -> int:
    if "--yes" not in sys.argv:
        print("This will create FuelFlow 360 MVP records in the configured Odoo database.")
        print("Run with --yes after checking ODOO_URL, ODOO_DB, and ODOO_USERNAME.")
        return 2

    config = require_env()
    models, uid = connect(config)
    categories = seed_categories(models, config, uid)
    employees = seed_employees(models, config, uid)
    equipment = seed_equipment(models, config, uid, categories, employees)
    requests = seed_requests(models, config, uid, categories, equipment)
    print("Seeded FuelFlow 360 MVP data into Odoo.")
    print(f"Categories: {len(categories)}")
    print(f"Employees: {len(employees)}")
    print(f"Equipment: {len(equipment)}")
    print(f"Maintenance requests: {len(requests)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
