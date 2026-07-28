<div align="center">
    <img src="./erpnext/public/images/rheinwerk-logo.svg" alt="Rheinwerk MES Core Logo" height="80px" width="80px"/>
    <h2>Rheinwerk MES Core</h2>
    <p>Manufacturing Execution System for the Rheinwerk Chemie GmbH plant</p>
</div>

---

**Rheinwerk MES Core** is the plant-floor execution and resource-planning system for **Rheinwerk Chemie GmbH**, a fictional specialty-chemicals plant on the Rhine. It is built on the open-source [Frappe Framework](https://frappeframework.com) and ERPNext, adapted and re-branded as the MES backbone for chemical batch production.

## What it covers

### Production Execution (MES Core)
- **Bills of Materials (BOM)** — multi-level recipes for chemical intermediates and finished products, with raw-material quantities, operations, and costing.
- **Work Orders** — planned and released production orders per batch, tracking material transfer, work-in-progress, and completion against target quantities.
- **Job Cards & Workstations** — shop-floor operation tracking per reactor, mixer, or filling line.
- **Batch & Serial Tracking** — full genealogy from raw-material lot to finished batch (SABB — Serial and Batch Bundles).
- **Quality Inspection** — incoming, in-process, and final inspections with acceptance criteria.

### Materials & Warehouse
- Stock ledger with per-warehouse balances (tank farm, raw-material store, finished-goods store).
- Perpetual inventory: every material movement posts to the general ledger in real time.
- Material Requests, Purchase Orders, and Purchase Receipts for inbound raw materials.

### Commercials & Finance
- Sales Orders → Delivery Notes → Sales Invoices → Payments for finished chemical products.
- Full double-entry general ledger, accounts receivable/payable, and financial reports.

## Technology

| Layer | Technology |
| --- | --- |
| Framework | Frappe (Python 3.14+, MariaDB, Redis) |
| Frontend | Frappe Desk UI with the **Rheinwerk industrial theme** (slate + teal, `erpnext/public/scss/rheinwerk_mes.scss`) |
| Realtime | Node.js / Socket.IO |
| Build | esbuild via `bench build` |

## Local development

```bash
# prerequisites: Python 3.14, Node >= 24, MariaDB, Redis, wkhtmltopdf
pip install frappe-bench
bench init --frappe-branch develop --python python3.14 frappe-bench
cd frappe-bench
bench get-app <path-or-url-of-this-repo>
bench new-site mes.localhost --install-app erpnext
bench start   # serves http://mes.localhost:8000
```

Run tests:

```bash
bench --site mes.localhost set-config allow_tests true
bench --site mes.localhost run-tests --app erpnext --module erpnext.tests.test_init
```

## Branding & theme

The Rheinwerk look lives in:
- `erpnext/public/scss/rheinwerk_mes.scss` — desk + website theme (navbar, buttons, cards, login page)
- `erpnext/public/images/rheinwerk-logo.svg` — plant logo
- `erpnext/hooks.py` — app title, publisher, and logo wiring

## Lineage & license

This system is derived from [ERPNext](https://github.com/frappe/erpnext) by Frappe Technologies Pvt. Ltd. and remains licensed under the **GNU General Public License v3** (see [license.txt](license.txt)). ERPNext is a trademark of Frappe Technologies; Rheinwerk Chemie GmbH is a fictional company used for demonstration purposes.
