# Odoo Setup Checklist

## Apps

- Maintenance
- Employees
- Inventory, if available for native reporting and categories

## Records

Option A: import manually in Odoo.

- Import equipment categories from `data/odoo_equipment_categories.csv`.
- Import employees from `data/odoo_employees.csv`.
- Import equipment records from `data/odoo_equipment.csv`.
- Import maintenance requests from `data/odoo_maintenance_requests.csv`.

Option B: seed through Odoo XML-RPC.

```bash
export ODOO_URL="https://your-database.odoo.com"
export ODOO_DB="your-database-name"
export ODOO_USERNAME="admin@example.com"
export ODOO_API_KEY="your-odoo-api-key-or-password"
python3 odoo_seed.py --yes
```

## Suggested Equipment Fields

Use native fields where possible:

- Name: asset name
- Equipment Category: asset type, such as Dispenser or Fuel Tank
- Location: branch stock location, such as `Navrangpura Fuel Hub`
- Technician: responsible maintenance person
- Used By: keep native Odoo assignment value
- Effective Date: date the demo asset entered service
- Description: criticality and any quick operational notes

Do not create a custom Branch model for the MVP. Use Equipment Location as the branch field.

## Copilot Credentials

Set these environment variables before running the copilot:

```bash
export ODOO_URL="https://your-database.odoo.com"
export ODOO_DB="your-database-name"
export ODOO_USERNAME="admin@example.com"
export ODOO_API_KEY="your-odoo-api-key-or-password"
```

Then run:

```bash
python3 odoo_copilot.py "Which assets need maintenance?"
```

## Demo Filters

- Location equals `Navrangpura Fuel Hub`
- Category equals `Dispenser`
- Maintenance Request stage is not done

## Do Not Build Today

- Custom Odoo modules
- Full RBAC
- QR workflows
- AI write-back actions
- Audit logs
- Predictive analytics
