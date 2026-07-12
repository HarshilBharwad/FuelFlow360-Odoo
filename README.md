# FuelFlow 360

AI-powered enterprise asset and resource management for fuel retail networks.

This repository is scoped for the MVP-1.0 hackathon submission. The real demo surface is Odoo 18 / Odoo Online using native apps, not a fake standalone dashboard.

The project contains:

- Odoo import files for Employees and Maintenance
- A real Odoo XML-RPC seed script
- A real Odoo XML-RPC AI Copilot script
- A local browser app that talks to live Odoo data
- Demo and setup documentation

## Run the Real MVP

1. Create or open an Odoo 18 / Odoo Online database.
2. Install these native Odoo apps:
   - Maintenance
   - Employees
   - Inventory, only if you want extra native reporting
3. Add the MVP data by either importing the files in `data/` or running the seed script.

Import order:

   - `odoo_equipment_categories.csv`
   - `odoo_employees.csv`
   - `odoo_equipment.csv`
   - `odoo_maintenance_requests.csv`

Seed script:

```bash
export ODOO_URL="https://your-database.odoo.com"
export ODOO_DB="your-database-name"
export ODOO_USERNAME="admin@example.com"
export ODOO_API_KEY="your-odoo-api-key-or-password"
python3 odoo_seed.py --yes
```

4. Use Odoo's native Maintenance dashboard, Equipment list, Maintenance Requests, list exports, and pivot views for the demo.
5. Run the copilot against the real Odoo database.

## MVP Scope

| Area | MVP approach | Status |
|---|---|---|
| Asset registry | Odoo Maintenance app `Equipment`, treated as FuelFlow assets | Odoo-native |
| Branches | Native Equipment `Location` value stores branch name | Odoo-native |
| Employees | Odoo Employees app | Demo-ready |
| Maintenance requests | Odoo Maintenance app native workflow | Demo-ready |
| Dashboard and reports | Native Odoo list, kanban, pivot, and export views | Demo-ready |
| AI Operations Copilot | Reads live Odoo Maintenance data through XML-RPC, then answers | Demo-ready after Odoo credentials are set |

## What Is Out of Scope Today

These are roadmap items, not hackathon MVP promises:

- Custom Odoo addons such as `ff_core`, `ff_assets`, or `ff_ai`
- Resource booking and overlap validation
- Audit cycles
- Full role-based access control matrix
- AI write-back actions, confirmation flows, guardrails, and audit logs
- QR generation and scanning
- Notifications engine
- Multi-company support, IoT integration, and predictive analytics

## Demo Flow

1. Log in to Odoo.
2. Open Maintenance / Equipment and show the FuelFlow asset registry.
3. Open one asset and show location, category, technician, and linked maintenance work.
4. Create or open a native Odoo maintenance request for that asset.
5. Run the AI Copilot demo:

   ```bash
   python3 odoo_copilot.py "Which assets need maintenance?"
   ```

6. Show native Odoo reporting through list, pivot, or export.
7. Close with the roadmap.

## AI Copilot

The copilot reads live Odoo data. It does not use CSV files as a fake database.

Set Odoo credentials:

```bash
export ODOO_URL="https://your-database.odoo.com"
export ODOO_DB="your-database-name"
export ODOO_USERNAME="admin@example.com"
export ODOO_API_KEY="your-odoo-api-key-or-password"
```

Optional LLM answer:

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_MODEL="gpt-4.1-mini"
```

Run:

```bash
python3 odoo_copilot.py "Which assets need maintenance?"
```

Without `OPENAI_API_KEY`, the script still summarizes the real Odoo maintenance records deterministically.

## Local Web App

The local app at `http://127.0.0.1:8000/` reads live Odoo data through XML-RPC and provides:

- Overview dashboard
- Assets view
- Maintenance requests view
- Employees view
- Branch locations view
- Admin links and quick actions

Start it with:

```bash
export ODOO_URL="https://your-database.odoo.com"
export ODOO_DB="your-database-name"
export ODOO_USERNAME="admin@example.com"
export ODOO_API_KEY="your-odoo-api-key-or-password"
python3 server.py
```

## Demo Data

The Odoo import files in `data/` contain:

- 3 branch locations
- 6 employees
- 15 assets across fuel tanks, dispensers, nozzles, POS, EV charger, generator, CCTV, compressor, and safety equipment
- 4 maintenance requests

These records are small enough to import manually into Odoo Online during the hackathon.

The seed script writes the same records into real Odoo models:

- `maintenance.equipment.category`
- `hr.employee`
- `maintenance.equipment`
- `maintenance.request`

## Success Criteria

- Live demo runs end to end without crashing.
- Copilot answers at least one real question using live Odoo Maintenance records.
- README is public-facing and clear about MVP versus roadmap.
- Presentation does not claim custom modules or advanced architecture were completed today.
