# FuelFlow 360 Demo Script

## 1. Setup

- Open Odoo Online trial.
- Install Maintenance, Employees, and Inventory if available.
- Import, seed, or manually create the records from `data/` using `docs/odoo_setup_checklist.md`.
- Explain the mapping honestly: Odoo Equipment equals FuelFlow asset, and Equipment Location equals branch for the MVP.

## 2. Live Flow

1. Show Maintenance dashboard.
2. Open Equipment and filter by location or category.
3. Open `Dispenser Bay 1`.
4. Point out location, category, technician, and linked maintenance request.
5. Create or open maintenance request `Dispenser Bay 1 flow calibration`.
6. Run:

   ```bash
   python3 odoo_copilot.py "Which assets need maintenance?"
   ```

7. Show native list or pivot export for maintenance requests.
8. Close by showing MVP versus roadmap from the README.

## 3. AI Backup Plan

If the LLM API is slow, run the same command without `OPENAI_API_KEY`. It still reads live Odoo records and prints a deterministic maintenance summary.

Question:

```text
Which assets need maintenance?
```

Expected shape:

```text
FuelFlow 360 Odoo Operations Copilot
Maintenance requests found in Odoo:
- Dispenser Bay 1, stage New, priority 3, scheduled 2026-07-13
- Nozzle 2B, stage New, priority 3, scheduled 2026-07-12
```

## 4. Judge Framing

Say clearly:

```text
For the hackathon MVP, we used Odoo's native Maintenance and Employees apps to get a working asset and maintenance workflow quickly. The custom addon architecture, RBAC, audit cycles, QR scanning, and AI action guardrails are documented roadmap items from the full FuelFlow 360 volumes.
```
