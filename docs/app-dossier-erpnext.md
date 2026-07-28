# Application Dossier — ERPNext (Chem_erpnext)

## 1. Overview & Method

### 1.1 Subject of analysis

| Attribute | Value |
|---|---|
| Repository | `SachetCognition/Chem_erpnext` |
| Branch analysed | `develop` |
| HEAD commit analysed | `73224d3650f5b6df7c9380dfd294ad85b8469000` |
| Application name | ERPNext ("ERP made simple") — `erpnext/hooks.py:1-4` |
| Declared version stream | `develop_version = "17.x.x-develop"` — `erpnext/hooks.py:25` |
| Publisher / licence | Frappe Technologies Pvt. Ltd., GNU GPL v3 — `erpnext/hooks.py:3-8` |

This dossier documents the application **on its own terms**, using its own vocabulary (DocTypes, Stock Ledger Entries, GL Entries, StatusUpdater, Serial and Batch Bundles, etc.). It makes **no comparison to any other product**.

### 1.2 Method

Evidence was gathered exclusively by static inspection of the working tree at the commit above:

1. Repository-wide structure survey (`erpnext/modules.txt`, module directories, DocType JSON schemas — 671 `*.json` files under `*/doctype/*` were enumerated).
2. Deep reading of the shared controller layer (`erpnext/controllers/`), especially the document lifecycle engine `status_updater.py`, and of the DocType-specific Python controllers for the entities most relevant to a chemical manufacturer (Work Order, Stock Entry, Quality Inspection, Batch, Serial and Batch Bundle, Sales/Purchase documents, General Ledger).
3. Extraction of status enumerations from DocType JSON field definitions (`"options"` of `status` Select fields) and of transition/gating conditions from the Python `status_map` and `get_status()` implementations.
4. Git history signals (`git log`) for maintenance-activity assessment.

**Citation convention.** Claims cite `path:line-range` (with symbol names where useful) plus a confidence label:
- **High** — the cited code directly states the claim (e.g. an enum literal, a `frappe.throw`).
- **Medium** — the claim is a sound inference from the cited code (e.g. a transition arrow inferred from status predicates).
- **Low** — indirect or partial evidence.

**Limitations.**
- Line-number citations are valid **only at commit `73224d3650f5b6df7c9380dfd294ad85b8469000`**; any other commit may shift them.
- The application depends on the Frappe framework, which is *not* part of this repository. Framework-provided behaviour (document `docstatus` submit/cancel machinery, `Version` change tracking, role/permission enforcement engine, REST API) is described only to the extent this repository configures or invokes it, and is labelled accordingly.
- No runtime execution, database inspection, or UI testing was performed for this dossier; all statements are static-analysis findings.
- State-machine diagrams: state *sets* are directly evidenced (status enums / `status_map`) and labelled **High**; the *arrows* are inferred from the predicates and normal document flow and are labelled **Medium** unless stated otherwise.

## 2. Business Layer

### 2.1 Purpose

ERPNext is a metadata-driven Enterprise Resource Planning application covering the full order-to-cash, procure-to-pay, plan-to-produce and record-to-report cycles. Its functional footprint is declared by its module list: Accounts, CRM, Buying, Projects, Selling, Setup, Manufacturing, Stock, Support, Utilities, Assets, Portal, Maintenance, Regional, ERPNext Integrations, Quality Management, Communication, Telephony, Bulk Transaction, Subcontracting, EDI (`erpnext/modules.txt:1-21`, High).

For a chemical manufacturer, the load-bearing modules are:

| Module | Business purpose | Evidence |
|---|---|---|
| Stock | Inventory, warehouses, batches/serials, valuation, quality inspection, reservation | `erpnext/stock/` directory; `erpnext/stock/stock_ledger.py` (High) |
| Manufacturing | BOMs, Work Orders, Job Cards, Production Plans, Workstations | `erpnext/manufacturing/` (High) |
| Buying / Selling | Purchase and sales order-management lifecycles | `erpnext/buying/`, `erpnext/selling/` (High) |
| Accounts | Double-entry GL, invoicing, payments, period closing, budgets, dimensions | `erpnext/accounts/general_ledger.py:34-74` (High) |
| Subcontracting | Outward and inward subcontracting orders/receipts | `erpnext/subcontracting/`, `erpnext/controllers/subcontracting_controller.py:27-52` (High) |
| Quality Management | Quality procedures/goals/reviews (distinct from stock-side Quality Inspection) | `erpnext/quality_management/` (Medium) |

### 2.2 Personas / roles (shipped role model)

Roles are shipped in two ways:

1. **Created programmatically at install** — `after_install` creates the `Analytics` role and the two shop-floor roles `Shop Floor Manager` and `Shop Floor User` (described in-code as driving "the Shop Floor page's two experiences (manager board vs operator view)") — `erpnext/setup/install.py:20-24` and `erpnext/setup/install.py:56-61` (High).
2. **Referenced by DocType permission rules** — every DocType JSON carries a `permissions` array binding roles to CRUD/submit/cancel/amend rights. A repo-wide extraction of `"role":` values in DocType JSONs yields the shipped persona set (High):

| Persona group | Roles (as shipped) |
|---|---|
| Selling | Sales User, Sales Manager, Sales Master Manager |
| Buying | Purchase User, Purchase Manager, Purchase Master Manager |
| Inventory | Stock User, Stock Manager, Item Manager |
| Manufacturing | Manufacturing User, Manufacturing Manager, Operator, Shop Floor User, Shop Floor Manager |
| Finance | Accounts User, Accounts Manager, Auditor |
| Quality | Quality Manager |
| Projects / Support / Maintenance | Projects User/Manager, Support Team, Maintenance User/Manager |
| Logistics | Delivery User, Delivery Manager, Fulfillment User, Fleet Manager |
| HR / generic | HR User, HR Manager, Employee, Employee Self Service, Desk User, All, System Manager, Website Manager, Administrator |
| External portal | Customer, Supplier |

Example binding: Sales Order grants rights to Sales User, Sales Manager, Maintenance User, Accounts User, Stock User (`erpnext/selling/doctype/sales_order/sales_order.json:1800-1855`, High).

3. **Role Profiles** — install also creates default *Role Profiles* (bundles of roles) including "Inventory" and "Manufacturing" profiles (`erpnext/setup/install.py:290-311` `create_default_role_profiles`, and the `DEFAULT_ROLE_PROFILES` map at `erpnext/setup/install.py:393-403`, High).

Roles are also used as **business overrides**, not just access control: a configurable role may bypass over-delivery/over-receipt limits and a (different) role may bypass over-billing limits (`erpnext/controllers/status_updater.py:449-466` `check_overflow_with_allowance` reading `Stock Settings.role_allowed_to_over_deliver_receive` and `Accounts Settings.role_allowed_to_over_bill`, High).

### 2.3 Business object model

Everything is a **DocType** — a JSON-defined schema plus a Python controller class. Transactional DocTypes are *submittable* (`"is_submittable": 1`, e.g. BOM at `erpnext/manufacturing/doctype/bom/bom.json:762`, High): they pass through the framework `docstatus` lifecycle 0 = Draft → 1 = Submitted → 2 = Cancelled, on top of which ERPNext layers business `status` fields.

Key object clusters and relationships (all High confidence, from DocType schemas and controllers):

```mermaid
erDiagram
    ITEM ||--o{ BATCH : "has_batch_no"
    ITEM ||--o{ SERIAL_NO : "has_serial_no"
    ITEM ||--o{ UOM_CONVERSION_DETAIL : "uoms child table"
    ITEM ||--o{ BOM : "production recipe"
    BOM ||--o{ BOM_ITEM : "components"
    BOM ||--o{ BOM_OPERATION : "routing"
    SALES_ORDER ||--o{ WORK_ORDER : "make-to-order"
    PRODUCTION_PLAN ||--o{ WORK_ORDER : "plans"
    WORK_ORDER ||--o{ JOB_CARD : "per operation"
    WORK_ORDER ||--o{ STOCK_ENTRY : "transfer / manufacture"
    STOCK_ENTRY ||--o{ STOCK_LEDGER_ENTRY : "posts"
    STOCK_ENTRY }o--o| SERIAL_AND_BATCH_BUNDLE : "row-level bundle"
    SERIAL_AND_BATCH_BUNDLE ||--o{ SERIAL_AND_BATCH_ENTRY : "serial/batch rows"
    SALES_ORDER ||--o{ DELIVERY_NOTE : "fulfil"
    DELIVERY_NOTE ||--o{ SALES_INVOICE : "bill"
    PURCHASE_ORDER ||--o{ PURCHASE_RECEIPT : "receive"
    PURCHASE_RECEIPT ||--o{ PURCHASE_INVOICE : "bill"
    SALES_INVOICE ||--o{ GL_ENTRY : "posts"
    PAYMENT_ENTRY ||--o{ GL_ENTRY : "posts"
    PURCHASE_RECEIPT }o--o| QUALITY_INSPECTION : "row gating"
    STOCK_ENTRY }o--o| QUALITY_INSPECTION : "row gating"
```

Central ledger objects:

- **Stock Ledger Entry (SLE)** — the immutable movement record; posted by every stock-affecting document via `make_sl_entries` (`erpnext/stock/stock_ledger.py:104`, and controller entry point `erpnext/controllers/stock_controller.py:274`, High).
- **GL Entry** — the double-entry accounting record; created via `make_gl_entries(gl_map, ...)` which validates accounting periods and disabled accounts, runs budget validation, creates Payment Ledger Entries for receivable/payable rows, and merges/saves entries (`erpnext/accounts/general_ledger.py:34-74`, High).
- **Bin** — per item-warehouse aggregate quantities, updated e.g. with planned qty from Work Orders (`erpnext/manufacturing/doctype/work_order/services/status.py:327-347` `update_planned_qty` → `update_bin_qty`, High).
- **Serial and Batch Bundle (SABB)** — the row-level carrier of serial numbers / batch numbers and their quantities for any stock voucher (`erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py:56` class `SerialandBatchBundle`, High).

### 2.4 Business consequences of the design

- **Percent-driven order fulfilment.** Order statuses are *derived*, not user-set: `per_delivered`, `per_billed`, `per_received`, `per_ordered` roll up from downstream documents and drive statuses like "To Deliver and Bill" (`erpnext/controllers/status_updater.py:43-92` status_map for Sales Order / Purchase Order, High). Consequence: fulfilment state is always reconstructible from documents; manual status manipulation is limited to explicit overrides (Close, Hold, Stop).
- **Everything audited through documents.** Because stock and accounting effects only arise from submitted documents, and cancellation posts reversing entries (`make_reverse_gl_entries` branch in `erpnext/accounts/general_ledger.py:73-74`, High), the business history is append-oriented.
- **Tolerance-with-role-escape-hatch.** Over-delivery/over-billing is blocked beyond configurable allowances, unless the user holds a designated bypass role (`erpnext/controllers/status_updater.py:419-466`, High). Consequence: process discipline by default, supervisor override by exception.
- **Metadata-driven extensibility** (custom fields, hooks, overridable class per DocType) means a chemical manufacturer can add e.g. hazard classifications without schema migrations (see §4.4).

## 3. Functional Layer

### 3.1 The lifecycle engine: StatusUpdater

`erpnext/controllers/status_updater.py` is the shared state engine:

- A declarative `status_map` defines, per DocType, an ordered list of `[status, predicate]` pairs; predicates are either `eval:` expressions over the document (`per_delivered`, `docstatus`, …) or controller method names (`erpnext/controllers/status_updater.py:21-179`, High).
- `set_status()` recomputes the status on save/submit/related-document events, writes it, and adds a timeline comment for most transitions (`erpnext/controllers/status_updater.py:198-217`, High). `get_status()` evaluates the map in reverse order — the *last* matching rule wins (`erpnext/controllers/status_updater.py:243-264`, High).
- `update_prevdoc_status()` = `update_qty()` + `validate_qty()`: it rolls quantities/amounts up into predecessor documents and enforces over-limits (`erpnext/controllers/status_updater.py:194-196, 533-548`, High).
- Over-flow gating: if the overflow percentage beyond the item/global allowance exceeds 0.01%, `limits_crossed_error` raises `OverAllowanceError` — unless the user holds the configured bypass role, in which case only a warning is shown (`erpnext/controllers/status_updater.py:419-531`, High).
- Row-sign validation: non-return documents must have positive quantities; returns must have negative quantities; negative rates are blocked unless enabled in Selling/Buying Settings (`erpnext/controllers/status_updater.py:288-314`, High).
- Discarding a draft sets status "Cancelled" (`on_discard`, `erpnext/controllers/status_updater.py:190-192`, High).

### 3.2 Controller inheritance (shared business rules)

`TransactionBase → AccountsController → StockController → SubcontractingController → BuyingController` and `StockController → SellingController` (`erpnext/controllers/accounts_controller.py:77`, `erpnext/controllers/stock_controller.py:40`, `erpnext/controllers/buying_controller.py:33`, `erpnext/controllers/selling_controller.py:19`, High). Tax/total computation is centralised in `class calculate_taxes_and_totals` (`erpnext/controllers/taxes_and_totals.py:30-46`, High).

### 3.3 State machines

Notation: state sets High (from enums/`status_map`), arrows Medium (inferred from predicates) unless noted.

#### 3.3.1 Sales Order

Status enum: Draft, On Hold, To Pay, To Deliver and Bill, To Bill, To Deliver, Completed, Cancelled, Closed (`erpnext/selling/doctype/sales_order/sales_order.json:1234`, High). Predicates: `erpnext/controllers/status_updater.py:43-68` (High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> ToPay : submit + advance payment Requested
    Draft --> ToDeliverAndBill : submit (per_delivered<100, per_billed<100)
    ToPay --> ToDeliverAndBill : advance settled
    ToDeliverAndBill --> ToBill : fully delivered (or skip_delivery_note), per_billed<100
    ToDeliverAndBill --> ToDeliver : fully billed, per_delivered<100
    ToBill --> Completed : per_billed>=100
    ToDeliver --> Completed : per_delivered>=100
    ToDeliverAndBill --> Completed : delivered & billed
    ToDeliverAndBill --> OnHold : user holds
    OnHold --> ToDeliverAndBill : resume
    ToDeliverAndBill --> Closed : user closes
    Closed --> ToDeliverAndBill : reopen
    Draft --> Cancelled : cancel
    ToDeliverAndBill --> Cancelled : cancel
    state "To Pay" as ToPay
    state "To Deliver and Bill" as ToDeliverAndBill
    state "To Bill" as ToBill
    state "To Deliver" as ToDeliver
    state "On Hold" as OnHold
```

#### 3.3.2 Purchase Order

Status enum: Draft, On Hold, To Receive and Bill, To Bill, To Receive, Completed, Cancelled, Closed, Delivered (`erpnext/buying/doctype/purchase_order/purchase_order.json:898`, High). Predicates: `erpnext/controllers/status_updater.py:69-92` (High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> ToPay : submit + advance payment Initiated
    Draft --> ToReceiveAndBill : submit
    ToPay --> ToReceiveAndBill : advance settled
    ToReceiveAndBill --> ToBill : per_received>=100, per_billed<100
    ToReceiveAndBill --> ToReceive : per_billed==100, per_received<100
    ToBill --> Completed : per_billed==100
    ToReceive --> Completed : per_received>=100
    ToReceiveAndBill --> OnHold : user holds
    OnHold --> ToReceiveAndBill : resume
    ToReceiveAndBill --> Closed : user closes
    Closed --> ToReceiveAndBill : reopen
    ToReceiveAndBill --> Delivered : marked Delivered
    Draft --> Cancelled : cancel
    ToReceiveAndBill --> Cancelled : cancel
    state "To Pay" as ToPay
    state "To Receive and Bill" as ToReceiveAndBill
    state "To Bill" as ToBill
    state "To Receive" as ToReceive
    state "On Hold" as OnHold
```

#### 3.3.3 Material Request

Enum: Draft, Submitted, Stopped, Cancelled, Pending, Partially Ordered, Partially Received, Ordered, Issued, Transferred, Received (`erpnext/stock/doctype/material_request/material_request.json:187`, High); predicates differentiate by `material_request_type` (Purchase / Manufacture / Subcontracting / Material Transfer / Material Issue / Customer Provided) (`erpnext/controllers/status_updater.py:116-149`, High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Pending : submit (per_ordered==0)
    Pending --> PartiallyOrdered : 0<per_ordered<100 (Purchase/Manufacture/Subcontracting)
    PartiallyOrdered --> Ordered : per_ordered==100
    Pending --> PartiallyReceived : partial receipt/transfer
    PartiallyReceived --> Received : per_received==100 (Purchase) / per_ordered==100 (Customer Provided)
    Pending --> Transferred : per_ordered==100 (Material Transfer)
    Pending --> Issued : per_ordered==100 (Material Issue)
    Pending --> Stopped : user stops
    Stopped --> Pending : user restarts
    Draft --> Cancelled : cancel
    Pending --> Cancelled : cancel
    state "Partially Ordered" as PartiallyOrdered
    state "Partially Received" as PartiallyReceived
```

#### 3.3.4 Delivery Note and Purchase Receipt

Delivery Note enum: Draft, To Bill, Partially Billed, Completed, Return, Return Issued, Cancelled, Closed (`erpnext/stock/doctype/delivery_note/delivery_note.json:1073`, High; predicates `erpnext/controllers/status_updater.py:93-102`). Purchase Receipt enum adds "Partly Billed" and a zero-grand-total auto-Completed rule (`erpnext/stock/doctype/purchase_receipt/purchase_receipt.json:890`; predicates `erpnext/controllers/status_updater.py:103-115`, High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> ToBill : submit (per_billed==0)
    ToBill --> PartiallyBilled : 0<per_billed<100
    PartiallyBilled --> Completed : per_billed==100
    ToBill --> Completed : per_billed==100
    ToBill --> Return : is_return submission
    ToBill --> ReturnIssued : per_returned==100
    ToBill --> Closed : user closes
    Closed --> ToBill : reopen
    Draft --> Cancelled : cancel
    ToBill --> Cancelled : cancel
    state "To Bill" as ToBill
    state "Partially Billed" as PartiallyBilled
    state "Return Issued" as ReturnIssued
```

#### 3.3.5 Work Order

Enum: Draft, Submitted, Not Started, In Process, Stock Reserved, Stock Partially Reserved, Completed, Stopped, Closed, Cancelled (`erpnext/manufacturing/doctype/work_order/work_order.json:124`, High). Transition logic lives in `StatusService.get_status` (`erpnext/manufacturing/doctype/work_order/services/status.py:107-144`, High):

- Draft while `docstatus == 0`; Cancelled when `docstatus == 2`.
- Submitted → "Not Started" until material is transferred; becomes "In Process" once `material_transferred_for_manufacturing > 0`, or `skip_transfer` is set, or pick-list/material-request-sourced transfers exist (`_submitted_status` + `_has_transferred_material`, lines 129-173, High).
- "Completed" when `produced_qty + process_loss_qty >= qty` (lines 140-144, High).
- Any non-Pending operation forces "In Process" (line 121-122, High).
- With `reserve_stock`, "Not Started" refines to "Stock Reserved" / "Stock Partially Reserved" (`_reservation_status`, lines 124-126 and 182-191, High).
- Stop/Unstop is an explicit whitelisted action guarded by write permission (`erpnext/manufacturing/doctype/work_order/work_order.py:1122-1131` `stop_unstop`, High); "Closed" is sticky — `update_status` refuses to move off Closed (`services/status.py:96-101`, High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> NotStarted : submit
    NotStarted --> StockPartiallyReserved : partial reservation
    NotStarted --> StockReserved : full reservation
    StockReserved --> InProcess : material transferred
    StockPartiallyReserved --> InProcess : material transferred
    NotStarted --> InProcess : transfer / skip_transfer / operation started
    InProcess --> Completed : produced+process_loss >= qty
    NotStarted --> Stopped : stop_unstop
    InProcess --> Stopped : stop_unstop
    Stopped --> InProcess : unstop
    InProcess --> Closed : close (sticky)
    NotStarted --> Closed : close (sticky)
    Draft --> Cancelled : cancel
    NotStarted --> Cancelled : cancel
    state "Not Started" as NotStarted
    state "In Process" as InProcess
    state "Stock Reserved" as StockReserved
    state "Stock Partially Reserved" as StockPartiallyReserved
```

Gating rules around the Work Order (all High):
- **Over-production vs Sales Order**: total WO qty against an SO may not exceed SO qty plus `overproduction_percentage_for_sales_order` allowance; violation raises `OverProductionError` (`services/status.py:29-47`).
- **Over-production vs Work Order**: transferred/manufactured qty may not exceed planned qty plus `overproduction_percentage_for_work_order` allowance; violation raises `StockOverProductionError` (`services/status.py:208-226`).
- Disassembly cannot exceed produced quantity (`services/status.py:255-265`).
- Produced/transferred quantities are recomputed from submitted Stock Entries, not hand-entered (`services/status.py:193-233, 267-291`).

#### 3.3.6 Job Card

Enum: Open, Work In Progress, Partially Transferred, Material Transferred, On Hold, Submitted, To Manufacture, Cancelled, Completed (`erpnext/manufacturing/doctype/job_card/job_card.json:274`, states High; transitions below Medium, inferred from typical time-log/material flows in `erpnext/manufacturing/doctype/job_card/job_card.py`).

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> WorkInProgress : time log started
    Open --> PartiallyTransferred : partial material transfer
    PartiallyTransferred --> MaterialTransferred : all material transferred
    WorkInProgress --> OnHold : pause
    OnHold --> WorkInProgress : resume
    WorkInProgress --> Completed : qty completed + submit
    Completed --> [*]
    Open --> Cancelled : cancel
    state "Work In Progress" as WorkInProgress
    state "Partially Transferred" as PartiallyTransferred
    state "Material Transferred" as MaterialTransferred
    state "On Hold" as OnHold
```

#### 3.3.7 Stock Entry

Stock Entry has **no user-facing business status field in `status_map`** (the StatusUpdater docstring notes some DocTypes lack one — `erpnext/controllers/status_updater.py:238-241`, High); its lifecycle is the framework docstatus plus a **purpose** dimension. Purposes: Material Issue, Material Receipt, Material Transfer, Material Transfer for Manufacture, Material Consumption for Manufacture, Manufacture, Repack, Send to Subcontractor, Disassemble, Receive from Customer, Return Raw Material to Customer, Subcontracting Delivery, Subcontracting Return (`erpnext/stock/doctype/stock_entry/stock_entry.json:149`, High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Submitted : submit (posts SLEs and GL entries)
    Submitted --> Cancelled : cancel (posts reversing entries)
    Draft --> [*] : discard
    note right of Submitted
        Purpose determines effect:
        Manufacture consumes inputs and
        produces FG; Repack re-batches;
        Disassemble reverses a Manufacture
    end note
```

States High (docstatus semantics); the posting side-effects are High (`erpnext/controllers/stock_controller.py:178, 274, 281`).

#### 3.3.8 Quality Inspection

Enum: (blank/Draft), Accepted, Rejected, Cancelled (`erpnext/stock/doctype/quality_inspection/quality_inspection.json:235-238`, High). Outcome is computed per reading: value-based acceptance, numeric min/max ranges, or a Python `acceptance_formula` over readings (`erpnext/stock/doctype/quality_inspection/quality_inspection.py:265-311` `inspect_and_set_status`, `set_status_based_on_acceptance_values`, `set_status_based_on_acceptance_formula`; formula semantics documented at `erpnext/stock/doctype/quality_inspection_reading/quality_inspection_reading.json:154`, High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Accepted : all readings within acceptance criteria
    Draft --> Rejected : any reading fails criteria
    Accepted --> Cancelled : cancel
    Rejected --> Cancelled : cancel
```

States High; arrows Medium.

#### 3.3.9 Batch and Serial No

Serial No status enum: Active, Inactive, Consumed, Delivered, Expired (`erpnext/stock/doctype/serial_no/serial_no.json:262`, High). Batch has no status enum; its lifecycle is expressed through `expiry_date` and `disabled` (`erpnext/stock/doctype/batch/batch.py:194-213` `set_expiry_date`; `erpnext/stock/doctype/batch/batch.json:41` `disabled`, High).

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Delivered : outward to customer
    Active --> Consumed : consumed in manufacture
    Active --> Expired : past expiry / warranty logic
    Active --> Inactive : deactivated
    Delivered --> Active : return inward
```

States High; arrows Medium (inferred from SLE-driven updates in `erpnext/stock/serial_batch_bundle.py`).

#### 3.3.10 Sales Invoice / Purchase Invoice / Payment Entry

Sales Invoice enum: Draft, Return, Credit Note Issued, Submitted, Paid, Partly Paid, Unpaid, Unpaid and Discounted, Partly Paid and Discounted, Overdue and Discounted, Overdue, Cancelled, Internal Transfer (`erpnext/accounts/doctype/sales_invoice/sales_invoice.json:1656`, High; status is computed via a dedicated `StatusService` — `erpnext/accounts/doctype/sales_invoice/sales_invoice.py:1174-1175`, High). Purchase Invoice mirrors it with Debit Note Issued (`erpnext/accounts/doctype/purchase_invoice/purchase_invoice.json:1289`, High).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Unpaid : submit (outstanding > 0)
    Unpaid --> PartlyPaid : partial allocation
    PartlyPaid --> Paid : outstanding == 0
    Unpaid --> Paid : full payment
    Unpaid --> Overdue : due date passed
    Overdue --> Paid : payment
    Unpaid --> CreditNoteIssued : return raised
    Draft --> Cancelled : cancel
    Unpaid --> Cancelled : cancel
    state "Partly Paid" as PartlyPaid
    state "Credit Note Issued" as CreditNoteIssued
```

States High; arrows Medium. Payment Entry is a simple three-state document: Draft / Submitted / Cancelled, set directly from docstatus (`erpnext/accounts/doctype/payment_entry/payment_entry.py:923-931` `set_status`; enum at `erpnext/accounts/doctype/payment_entry/payment_entry.json:572`, High).

#### 3.3.11 Stock Reservation Entry

Enum: Draft, Partially Reserved, Reserved, Partially Delivered, Partially Used, Delivered, Cancelled, Closed (`erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.json:175`, High). Work Orders can reserve stock and surface it in their own status (§3.3.5).

#### 3.3.12 Pick List, Quotation, Lead/Opportunity

- Pick List: Draft, Open, Completed, Partially Transferred, Partly Delivered, Cancelled (`erpnext/controllers/status_updater.py:167-178`, High).
- Quotation: Draft, Open, Lost, Partially Ordered, Ordered, Cancelled (`erpnext/controllers/status_updater.py:35-42`, High).
- Lead/Opportunity progressions (Lost/Quotation/Converted/Closed) at `erpnext/controllers/status_updater.py:21-34` (High).

### 3.4 Focus capabilities for a chemical manufacturer

#### 3.4.1 Batch/lot & serial traceability (Serial and Batch Bundle)

- Every serialised/batched stock movement carries a **Serial and Batch Bundle** with child `Serial and Batch Entry` rows (`erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py:56`, High).
- Negative-batch protection: on save/cancel, batch-wise available quantity is recomputed and negative balances are rejected (`validate_batch_inventory` lines 1555-1586 and `validate_batch_quantity` lines 1592-1608 of `serial_and_batch_bundle.py`, High).
- Cancelling a bundle detaches serial/batch reference documents (`remove_source_document_no`, lines 1610-1645, High).
- Auto-picking of batches excludes expired batches (`(expiry_date >= today) OR expiry_date IS NULL` filter at `serial_and_batch_bundle.py:3256`, High) and supports **FEFO ordering** — batches sorted by expiry date (`serial_and_batch_bundle.py:3033` and `orderby(Max(expiry_date))` at line 3289, High). Pick-preference is configurable as FIFO / LIFO / Expiry in Stock Settings (`erpnext/stock/doctype/stock_settings/stock_settings.json:369`, High).
- Bundle contents are exposed to print formats via a Jinja method (`erpnext/hooks.py:106-110` `get_serial_or_batch_nos`, High).

#### 3.4.2 Expiry handling

- Batch expiry auto-derivation: `expiry_date = manufacturing_date + Item.shelf_life_in_days` when the item `has_expiry_date`; an expiry-flagged item without a derivable date is rejected (`erpnext/stock/doctype/batch/batch.py:194-213`, High).
- Serial No carries warranty expiry maintenance driven from SLE posting dates (`erpnext/stock/serial_batch_bundle.py:504-508`, High).
- Expired batches are excluded from automatic batch selection (§3.4.1) — High.

#### 3.4.3 Quality Inspection gating

A dedicated `QualityInspectionService` gates stock transactions (`erpnext/stock/services/quality_inspection_service.py`, all High):

- Document-level flags map: Purchase Receipt / Purchase Invoice / Subcontracting Receipt gate on `Item.inspection_required_before_purchase`; Sales Invoice / Delivery Note on `Item.inspection_required_before_delivery` (lines 21-27).
- Stock Entry rows are gated by purpose: inward purposes (Material Receipt, Repack, Receive from Customer, Subcontracting Return) inspect the target-warehouse row; an explicit allow-list of outgoing purposes inspects the source-warehouse row; for Manufacture only the finished-good row is inspected (lines 30-64 `stock_entry_row_requires_inspection`).
- Enforcement escalates by docstatus: missing QI is a warning on save but **blocks submission** (`QualityInspectionRequiredError`); a draft QI blocks (`QualityInspectionNotSubmittedError` import at lines 13-17 with `validate_qi_submission`), and a **Rejected QI blocks submission** (`QualityInspectionRejectedError`) (lines 70-120).
- A Stock Settings switch `allow_to_make_quality_inspection_after_purchase_or_delivery` relaxes the gate for purchase/delivery documents (lines 96-104).
- Acceptance logic supports value lists, numeric min/max per reading, and free Python formulas over readings (§3.3.8).

#### 3.4.4 BOM / Work Order / Job Card

- BOM is submittable and versioned through `is_active` / `is_default` flags (`erpnext/manufacturing/doctype/bom/bom.json:166, 177, 762`, High); costs can be recomputed via `BOM.update_cost` (`erpnext/manufacturing/doctype/bom/bom.py:996`, High) and currency consistency is validated (`bom.py:989`, High).
- Work Order quantities (transferred, produced, process loss, disassembled) are rolled up from submitted Stock Entries per purpose (`services/status.py:18-22, 193-305`, High); process loss is summed from Manufacture entries (`set_process_loss_qty`, lines 293-305, High).
- Work Orders feed back into Sales Orders (`update_work_order_qty_in_so`, lines 406-434), Production Plans (`update_production_plan_status` / `update_ordered_qty`, lines 307-404) and Material Requests (`update_completed_qty_in_material_request`, lines 461-465) — all High.
- Job Cards carry per-operation status including material-transfer sub-states (§3.3.6).
- Disassembly is a first-class flow: Stock Entry purpose "Disassemble" with available-qty guard (`erpnext/manufacturing/doctype/work_order/work_order.py:1090-1107` `get_disassembly_available_qty`, High).

#### 3.4.5 Stock valuation & costing

- Valuation methods per item: FIFO, Moving Average, LIFO, Standard Cost (`erpnext/stock/doctype/item/item.json:390`; global default in `erpnext/stock/doctype/stock_settings/stock_settings.json:138`, High).
- The stock ledger implements FIFO/LIFO queues via `FIFOValuation` / `LIFOValuation` (`erpnext/stock/stock_ledger.py:47, 1726-1729`, High) with Moving Average branches (`stock_ledger.py:1114-1119`, High); serial/batch-specific valuation interacts with FIFO queues for non-batchwise-valued batches (`stock_ledger.py:2658-2660`, High).
- Retrospective corrections are handled by a dedicated **Repost Item Valuation** DocType (`erpnext/stock/doctype/repost_item_valuation/`, High) with its own Stock Reposting Settings; period-end stock snapshots via Stock Closing Balance / Stock Closing Entry DocTypes (directory listing, High).
- Perpetual inventory: `StockController.make_gl_entries`/`get_gl_entries` post accounting entries for stock vouchers and reverse them on cancel (`erpnext/controllers/stock_controller.py:178-281`, High).
- Customer-provided items are forced to zero valuation (`stock_controller.py:341-345` `validate_customer_provided_item`, High).

#### 3.4.6 UOM conversions

- Items carry a `uoms` child table (UOM Conversion Detail) (`erpnext/stock/doctype/item/item.json:442`, High).
- `get_conversion_factor(item_code, uom)` resolves conversion factors, falling back from variant to template item and returning 1.0 for the stock UOM (`erpnext/stock/get_item_details.py:1503-1512`, High).
- Buying documents normalise rates to the stock UOM (`erpnext/controllers/stock_controller.py:347-351` `set_rate_of_stock_uom`, High).

#### 3.4.7 Subcontracting

- A whole `Subcontracting` module exists (`erpnext/modules.txt`, High). `SubcontractingController` extends `StockController` and parameterises both **outward** subcontracting (Subcontracting Order/Receipt) and **inward** subcontracting ("Subcontracting Inward Order" branch with `scio_detail` raw-material linkage) (`erpnext/controllers/subcontracting_controller.py:27-52`, High).
- Stock Entry purposes cover the material flows: Send to Subcontractor, Subcontracting Delivery, Subcontracting Return, Return Raw Material to Customer, Receive from Customer (`erpnext/stock/doctype/stock_entry/stock_entry.json:149`, High).
- Production Plan sub-assembly items may be `type_of_manufacturing = "Subcontract"` and are validated separately in the over-limit engine (`erpnext/controllers/status_updater.py:337-365`, High).

#### 3.4.8 Accounting core

- Single GL choke point `make_gl_entries` (§2.3): budget validation (`BudgetValidation`), accounting-period validation, disabled-account validation, Payment Ledger Entry creation for receivable/payable, and reverse-posting on cancel (`erpnext/accounts/general_ledger.py:34-74`, High).
- **Accounting Dimensions** with automatic offsetting entries per dimension (`general_ledger.py:77-110` `make_acc_dimensions_offsetting_entry`, High); the dimension-carrying doctypes are declared in hooks (`erpnext/hooks.py:573`, High).
- **Period closing** is enforced for a declared doctype list (Sales Invoice, Purchase Invoice, Journal Entry, Bank Clearance, Stock Entry, Dunning, …) (`erpnext/hooks.py:339-366`, High).
- Multi-currency payment allocation converts allocated amounts across exchange rates (`erpnext/accounts/doctype/payment_entry/payment_entry.py:913-921`, High).
- Invoice repost-on-change guard: `needs_repost` triggers validated accounting repost (`erpnext/accounts/doctype/sales_invoice/sales_invoice.py:1170-1172`, High).

#### 3.4.9 Replenishment

Automatic reorder of items runs as `reorder_item` (`erpnext/stock/reorder_item.py:14-24`, High) — scheduled material-request generation from reorder levels (mechanism High; scheduling wiring in hooks `scheduler_events`, `erpnext/hooks.py:468-495`, Medium for exact cadence).

### 3.5 Capabilities not evidenced

The following were **not found** in this repository and are therefore *not evidenced* (searching for the concepts returned no dedicated implementations): regulatory chemical-compliance artifacts (e.g. SDS/GHS document management), hazardous-material transport classification, laboratory instrument integration, and recipe-scaling beyond BOM quantity math. Any such requirements would rely on the extensibility model (§4.4) rather than shipped features. (High confidence in the *absence of evidence*, not in absence of possibility.)

## 4. Technical Layer

### 4.1 Language, framework, runtime

| Aspect | Evidence | Confidence |
|---|---|---|
| Python `>=3.14` required | `pyproject.toml:8` `requires-python = ">=3.14"` | High |
| Frappe framework app (metadata-driven, hooks-based) | `erpnext/hooks.py` throughout; app builds with `flit_core` (`pyproject.toml:36-38`) | High |
| Version stream `17.x.x-develop` | `erpnext/hooks.py:25` | High |
| JS/CSS bundles built through framework asset pipeline | `erpnext/hooks.py:27-30` (`erpnext.bundle.js` etc.) | High |
| Python deps: Unidecode, barcodenumber, rapidfuzz, holidays, googlemaps, plaid-python, python-youtube, mt-940, pdfplumber | `pyproject.toml:11-31` | High |
| Database | MariaDB/PostgreSQL via framework ORM (`frappe.qb`, `frappe.db` used ubiquitously, e.g. `status_updater.py:570-593`) | Medium (engines provided by framework, not this repo) |

### 4.2 Architecture

- **Module → DocType → Controller** layering: 25 business modules (`erpnext/modules.txt:1-21`), each containing `doctype/<name>/{<name>.json, <name>.py, <name>.js, test_<name>.py}` bundles (repo layout, High).
- **Shared controller hierarchy** for cross-cutting transaction behaviour (§3.2, High).
- **Service extraction pattern**: newer code splits controller logic into service classes — e.g. Work Order `StatusService` ("Extracted from work_order.py … work_order.py keeps thin delegating stubs", `services/status.py:4-9`, High) and `QualityInspectionService` ("Extracted from StockController", `quality_inspection_service.py:4-8`, High).
- **Event wiring via hooks**: global `doc_events` apply SLA logic, transaction-deletion guards and company restrictions to every DocType (`erpnext/hooks.py:368-374`, High); scheduler events for periodic jobs (`erpnext/hooks.py:468-495`, High).
- **Raw-SQL + query-builder mix**: rollups use string-formatted SQL with escaped parameters (`status_updater.py:570-593`) alongside `frappe.qb` query-builder code (`services/status.py:49-61`) — High.

### 4.3 Persistence model

- Each DocType JSON defines its table; submittable documents are immutable-after-submit at the framework level, with ERPNext posting **ledger records** (SLE, GL Entry, Payment Ledger Entry) as the accounting/inventory source of truth (§2.3, High).
- Cancellation is reversal, not deletion (`make_reverse_gl_entries` path, `general_ledger.py:73-74`; `make_gl_entries_on_cancel`, `stock_controller.py:281`, High).
- Aggregates (Bin planned qty, SO `work_order_qty`, Production Plan produced qty) are denormalised via `db_set`/`set_value` rollups (`services/status.py:327-459`, High).

### 4.4 Extensibility model

- **Hooks**: `hooks.py` exposes doctype JS injection (`doctype_js`), class extension (`extend_doctype_class` — Address is overridden with `ERPNextAddress`), whitelisted-method overrides, website generators, jinja methods, calendars, treeviews (`erpnext/hooks.py:38-120`, High).
- **Regional overrides**: a `regional` module carries country-specific logic (`erpnext/regional/`, module list, High).
- **Custom fields / server scripts / fixtures** are framework capabilities configured by this app (e.g. install-time fixtures in `erpnext/setup/setup_wizard/operations/install_fixtures.py`, High for fixtures; Medium for the general mechanism since it lives in the framework).
- **Auto-cancel exemptions & accounting-dimension registration** are hook-declared extension points (`erpnext/hooks.py:453, 573`, High).

### 4.5 Test coverage signals

- **515 `test_*.py` files** ship in the app (repo count at HEAD, High), colocated with their DocTypes (e.g. `erpnext/setup/doctype/authorization_control/test_authorization_control.py`).
- The build config includes a Frappe testing section with function-type validation (`pyproject.toml:40-42` `[tool.frappe.testing.function_type_validation]`, High).
- Controllers keep dedicated test packages (`erpnext/controllers/tests/`, High).

### 4.6 Maintenance activity (git signals)

- HEAD commit dated 2026-07-27 (+0530) (`git log -1 --format=%ci`, High).
- **4,162 commits in the 6 months preceding HEAD** (`git log --since="6 months ago" --oneline | wc -l`, High) — a very actively maintained codebase.
- Recent commits are conventional-commit fixes referencing upstream PR numbers (e.g. `fix(stock): keep manufactured item rate at zero when inputs are free (#57334)`, `git log --oneline -5`, High), indicating the repo tracks the upstream ERPNext develop stream.

## 5. Non-Functional Snapshot

### 5.1 Security / role model

- Role-based permissions are declared per DocType (`permissions` arrays; e.g. `sales_order.json:1800-1855`), enforced by the framework (High for declarations, Medium for enforcement).
- Whitelisted RPC endpoints check permissions explicitly where they mutate documents (e.g. `stop_unstop` checks `frappe.has_permission("Work Order", "write")` — `work_order.py:1126-1127`, High).
- Business-rule bypass is itself role-gated (over-delivery / over-billing roles, §2.2, High).
- Portal roles (Customer/Supplier) get scoped website permissions (`erpnext/hooks.py:333-336`, High); session creation can auto-provision a customer/supplier (`erpnext/hooks.py:78` `on_session_creation`, High).
- App access is gated by `check_app_permission` (`erpnext/hooks.py:13-21`, High).

### 5.2 Auditability

- **309 DocType schemas enable `track_changes`** (repo-wide count, High), including Sales Invoice (`sales_invoice.json:2417`) and Stock Entry (`stock_entry.json:849`) — the framework then records field-level Version documents (Medium: Version storage is framework-side).
- Status transitions add timeline comments (`status_updater.py:211-213`, High).
- Ledgers are reversal-based, never destructive (§4.3, High); a governed **Transaction Deletion Record** flow exists for bulk deletion with a running-job guard applied to every doctype (`erpnext/hooks.py:372`, High).
- Period closing prevents back-posting for the declared doctype list (`erpnext/hooks.py:339-366` with `validate_accounting_period` at `general_ledger.py:53`, High).

### 5.3 Scalability signals

- Background reposting of valuation (Repost Item Valuation + Stock Reposting Settings) decouples heavy recalculation from user transactions (`erpnext/stock/doctype/repost_item_valuation/`, High).
- Bulk Transaction module for mass document processing (`erpnext/modules.txt`, High as existence).
- Rollup queries are set-based SQL rather than per-row ORM loops (`status_updater.py:386-417` single query for pending-qty validation, High).
- Scheduler-driven jobs (hourly/daily) for reorder and similar batch work (`erpnext/hooks.py:468-495`, High).

### 5.4 Technical health / age

- Codebase shows active refactoring toward service extraction with explanatory docstrings (§4.2), typed auto-generated annotation blocks in controllers (`serial_and_batch_bundle.py:57-62`, High), and modern Python requirements (>=3.14).
- Legacy residue is acknowledged in-code (e.g. `deprecation_dumpster.py` at app root; `oldfieldname` keys in DocType JSONs; a `use_legacy_budget_controller` accounting toggle at `general_ledger.py:45`) — High.
- A known-debt comment survives in the status engine ("TODO: revise accidential complexity where update has a double meaning", `status_updater.py:207`, High).

## 6. Evidence Index

| # | File path | Lines | Symbol / artifact | What it proves | Confidence |
|---|---|---|---|---|---|
| 1 | erpnext/hooks.py | 1-8 | app metadata | App name, publisher, GPLv3 licence | High |
| 2 | erpnext/hooks.py | 25 | develop_version | Version stream 17.x.x-develop | High |
| 3 | erpnext/hooks.py | 13-21 | add_to_apps_screen / check_app_permission | App-level access gate | High |
| 4 | erpnext/hooks.py | 38-60 | doctype_js / extend_doctype_class | JS injection & class-extension extensibility | High |
| 5 | erpnext/hooks.py | 78 | on_session_creation | Portal auto-provisioning of customer/supplier | High |
| 6 | erpnext/hooks.py | 81-92 | treeviews | Hierarchical masters (Account, Warehouse, …) | High |
| 7 | erpnext/hooks.py | 106-110 | jinja methods | SABB serial/batch print exposure | High |
| 8 | erpnext/hooks.py | 333-336 | has_website_permission | Portal permission scoping | High |
| 9 | erpnext/hooks.py | 339-366 | period_closing_doctypes | Period-closing enforcement list | High |
| 10 | erpnext/hooks.py | 368-374 | doc_events "*" | Global validate hooks (SLA, deletion guard, company restriction) | High |
| 11 | erpnext/hooks.py | 453 | auto_cancel_exempted_doctypes | Cancellation policy extension point | High |
| 12 | erpnext/hooks.py | 468-495 | scheduler_events | Hourly/daily scheduled jobs | High |
| 13 | erpnext/hooks.py | 573 | accounting_dimension_doctypes | Dimension-carrying doctypes | High |
| 14 | pyproject.toml | 8 | requires-python | Python >=3.14 | High |
| 15 | pyproject.toml | 11-31 | dependencies | Third-party Python deps | High |
| 16 | pyproject.toml | 36-42 | build-system / frappe.testing | flit build; framework test validation config | High |
| 17 | erpnext/modules.txt | 1-21 | module list | 25 business modules incl. Subcontracting, Quality Management | High |
| 18 | erpnext/setup/install.py | 20-24 | after_install | Analytics + shop-floor role creation | High |
| 19 | erpnext/setup/install.py | 56-61 | create_shop_floor_roles | Shop Floor Manager/User roles with desk access | High |
| 20 | erpnext/setup/install.py | 290-311 | create_default_role_profiles | Default Role Profiles | High |
| 21 | erpnext/setup/install.py | 393-403 | DEFAULT_ROLE_PROFILES | Inventory / Manufacturing role bundles | High |
| 22 | erpnext/selling/doctype/sales_order/sales_order.json | 1800-1855 | permissions | Role bindings on Sales Order | High |
| 23 | erpnext/selling/doctype/sales_order/sales_order.json | 1234 | status options | Sales Order state set | High |
| 24 | erpnext/buying/doctype/purchase_order/purchase_order.json | 898 | status options | Purchase Order state set | High |
| 25 | erpnext/stock/doctype/delivery_note/delivery_note.json | 1073 | status options | Delivery Note state set | High |
| 26 | erpnext/stock/doctype/purchase_receipt/purchase_receipt.json | 890 | status options | Purchase Receipt state set | High |
| 27 | erpnext/stock/doctype/material_request/material_request.json | 187 | status options | Material Request state set | High |
| 28 | erpnext/controllers/status_updater.py | 21-179 | status_map | Declarative status predicates for 10 doctypes | High |
| 29 | erpnext/controllers/status_updater.py | 190-217 | on_discard / set_status | Status recomputation + timeline comment | High |
| 30 | erpnext/controllers/status_updater.py | 238-264 | get_status | Reverse-order rule evaluation; doctypes without status field | High |
| 31 | erpnext/controllers/status_updater.py | 266-314 | validate_qty | Sign rules for returns; negative-rate gate | High |
| 32 | erpnext/controllers/status_updater.py | 337-365 | pp_subcontract_items | Subcontracted sub-assembly validation split | High |
| 33 | erpnext/controllers/status_updater.py | 386-417 | fetch_items_with_pending_qty | Set-based over-limit query | High |
| 34 | erpnext/controllers/status_updater.py | 419-466 | check_overflow_with_allowance | Allowance % + role bypass for over-delivery/billing | High |
| 35 | erpnext/controllers/status_updater.py | 468-514 | limits_crossed_error | OverAllowanceError; internal-party exemption | High |
| 36 | erpnext/controllers/status_updater.py | 533-548 | update_qty | Rollup into predecessor docs | High |
| 37 | erpnext/controllers/status_updater.py | 570-593 | _update_children | Raw-SQL rollup implementation | High |
| 38 | erpnext/controllers/accounts_controller.py | 77 | AccountsController | Base transactional controller | High |
| 39 | erpnext/controllers/stock_controller.py | 40 | StockController | Stock controller extends AccountsController | High |
| 40 | erpnext/controllers/stock_controller.py | 178-281 | make_gl_entries / make_sl_entries / make_gl_entries_on_cancel | Perpetual-inventory posting & reversal | High |
| 41 | erpnext/controllers/stock_controller.py | 331-334 | validate_inspection | Delegation to QualityInspectionService | High |
| 42 | erpnext/controllers/stock_controller.py | 341-351 | validate_customer_provided_item / set_rate_of_stock_uom | Zero valuation for customer items; stock-UOM rate | High |
| 43 | erpnext/controllers/selling_controller.py | 19 | SellingController | Selling controller inheritance | High |
| 44 | erpnext/controllers/buying_controller.py | 33 | BuyingController | Buying extends SubcontractingController | High |
| 45 | erpnext/controllers/subcontracting_controller.py | 27-52 | SubcontractingController.__init__ | Outward + inward subcontracting parameterisation | High |
| 46 | erpnext/controllers/taxes_and_totals.py | 30-46 | calculate_taxes_and_totals | Centralised tax/total engine | High |
| 47 | erpnext/manufacturing/doctype/work_order/work_order.json | 124 | status options | Work Order state set incl. reservation states | High |
| 48 | erpnext/manufacturing/doctype/work_order/work_order.py | 1034-1071 | delegating stubs | StatusService composition pattern | High |
| 49 | erpnext/manufacturing/doctype/work_order/work_order.py | 1090-1107 | get_disassembly_available_qty | Disassembly quantity guard | High |
| 50 | erpnext/manufacturing/doctype/work_order/work_order.py | 1122-1131 | stop_unstop | Permission-gated Stop/Unstop; Closed is blocked | High |
| 51 | erpnext/manufacturing/doctype/work_order/services/status.py | 4-9 | module docstring | Service-extraction refactor pattern | High |
| 52 | erpnext/manufacturing/doctype/work_order/services/status.py | 29-47 | validate_work_order_against_so | SO over-production allowance gate | High |
| 53 | erpnext/manufacturing/doctype/work_order/services/status.py | 88-127 | update_status / get_status | WO status derivation incl. Closed stickiness | High |
| 54 | erpnext/manufacturing/doctype/work_order/services/status.py | 129-191 | _submitted_status … _reservation_status | Not Started/In Process/Completed/reservation rules | High |
| 55 | erpnext/manufacturing/doctype/work_order/services/status.py | 193-243 | update_work_order_qty / _qty_allowance | Qty rollup from Stock Entries; overproduction allowance | High |
| 56 | erpnext/manufacturing/doctype/work_order/services/status.py | 255-305 | update_disassembled_qty / set_process_loss_qty | Disassembly cap; process loss rollup | High |
| 57 | erpnext/manufacturing/doctype/work_order/services/status.py | 307-465 | plan/SO/MR rollups | Cross-document quantity propagation | High |
| 58 | erpnext/manufacturing/doctype/job_card/job_card.json | 274 | status options | Job Card state set | High |
| 59 | erpnext/manufacturing/doctype/bom/bom.json | 166-182, 762 | is_active / is_default / is_submittable | BOM lifecycle flags & submittability | High |
| 60 | erpnext/manufacturing/doctype/bom/bom.py | 989-996 | validate_bom_currency / update_cost | BOM costing behaviours | High |
| 61 | erpnext/stock/doctype/stock_entry/stock_entry.json | 149 | purpose options | 13 Stock Entry purposes incl. subcontracting flows | High |
| 62 | erpnext/stock/doctype/stock_entry/stock_entry.json | 849 | track_changes | Stock Entry change tracking | High |
| 63 | erpnext/stock/doctype/quality_inspection/quality_inspection.json | 235-238 | status options | QI state set (Accepted/Rejected/Cancelled) | High |
| 64 | erpnext/stock/doctype/quality_inspection/quality_inspection.py | 265-311 | inspect_and_set_status etc. | Value/numeric/formula acceptance logic | High |
| 65 | erpnext/stock/doctype/quality_inspection_reading/quality_inspection_reading.json | 13-19, 154 | numeric / acceptance_formula | Reading types and formula semantics | High |
| 66 | erpnext/stock/services/quality_inspection_service.py | 21-27 | INSPECTION_FIELDNAME_MAP | Document-level QI flags per doctype | High |
| 67 | erpnext/stock/services/quality_inspection_service.py | 30-64 | QI_INCOMING/OUTGOING_PURPOSES | Purpose-based Stock Entry QI gating | High |
| 68 | erpnext/stock/services/quality_inspection_service.py | 70-120 | validate_inspection / validate_qi_presence | Warn-on-save, block-on-submit escalation | High |
| 69 | erpnext/stock/doctype/batch/batch.py | 194-213 | set_expiry_date | Shelf-life-derived batch expiry; mandatory when flagged | High |
| 70 | erpnext/stock/doctype/batch/batch.json | 41 | disabled field | Batch deactivation flag | High |
| 71 | erpnext/stock/doctype/serial_no/serial_no.json | 262 | status options | Serial No state set incl. Expired | High |
| 72 | erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py | 56-62 | SerialandBatchBundle | SABB document class + typed annotations | High |
| 73 | erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py | 1555-1608 | validate_batch_inventory / validate_batch_quantity | Negative-batch protection on save/cancel | High |
| 74 | erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py | 1610-1645 | remove_source_document_no | Reference detachment on cancel | High |
| 75 | erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py | 3033, 3256, 3289 | get_auto_batch_nos internals | Expired-batch exclusion + FEFO ordering | High |
| 76 | erpnext/stock/serial_batch_bundle.py | 504-508 | warranty_expiry_date | Serial warranty expiry maintenance | High |
| 77 | erpnext/stock/stock_ledger.py | 47, 1114-1119, 1726-1729 | FIFO/LIFO/Moving Average | Valuation engine implementations | High |
| 78 | erpnext/stock/stock_ledger.py | 104 | make_sl_entries | SLE posting entry point | High |
| 79 | erpnext/stock/stock_ledger.py | 2658-2660 | non_batchwise_valuation_batches | Batch/FIFO valuation interaction | High |
| 80 | erpnext/stock/doctype/item/item.json | 390, 442 | valuation_method / uoms | Per-item valuation options; UOM conversion table | High |
| 81 | erpnext/stock/doctype/stock_settings/stock_settings.json | 138, 369 | defaults | Global valuation default; FIFO/LIFO/Expiry pick preference | High |
| 82 | erpnext/stock/get_item_details.py | 1503-1512 | get_conversion_factor | UOM conversion resolution incl. variant fallback | High |
| 83 | erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.json | 175 | status options | Stock Reservation state set | High |
| 84 | erpnext/stock/reorder_item.py | 14-24 | reorder_item | Automatic reorder mechanism | High |
| 85 | erpnext/accounts/general_ledger.py | 34-74 | make_gl_entries | GL choke point: budget, period, disabled-account checks; PLE; reversal | High |
| 86 | erpnext/accounts/general_ledger.py | 77-110 | make_acc_dimensions_offsetting_entry | Dimension offsetting entries | High |
| 87 | erpnext/accounts/general_ledger.py | 377-379 | make_entry | GL Entry document creation | High |
| 88 | erpnext/accounts/doctype/sales_invoice/sales_invoice.json | 1656, 2417 | status options / track_changes | SI state set; SI change tracking | High |
| 89 | erpnext/accounts/doctype/sales_invoice/sales_invoice.py | 1170-1175 | needs_repost / set_status | Repost guard; StatusService delegation | High |
| 90 | erpnext/accounts/doctype/purchase_invoice/purchase_invoice.json | 1289 | status options | PI state set | High |
| 91 | erpnext/accounts/doctype/payment_entry/payment_entry.py | 913-931 | allocation conversion / set_status | Multi-currency allocation; 3-state lifecycle | High |
| 92 | erpnext/accounts/doctype/payment_entry/payment_entry.json | 572 | status options | Payment Entry state set | High |
| 93 | git metadata at HEAD | — | 73224d3650…; log counts | HEAD SHA; 4,162 commits in prior 6 months; HEAD dated 2026-07-27 | High |
| 94 | repo-wide counts | — | 671 doctype JSONs; 515 test files; 309 track_changes schemas | Scale, test and audit signals | High |

## 7. Assumptions & Open Questions

### Assumptions

1. **Framework behaviour is standard.** docstatus submit/cancel immutability, Version storage for `track_changes`, and permission enforcement are provided by the Frappe framework (not in this repo) and were assumed to behave as configured here (Medium).
2. **Transition arrows** in §3.3 assume documents advance through downstream-document creation in the usual order; the code derives statuses from percentages and does not forbid states being skipped (e.g. Draft → Completed for a zero-value Purchase Receipt) (Medium).
3. Upstream-tracking: commit messages reference `frappe/erpnext` PR numbers, so this repo is assumed to be a tracked fork/mirror of upstream ERPNext develop rather than an independently diverged codebase (Medium).
4. The database engines (MariaDB/PostgreSQL) and background workers (Redis queues) are assumed from framework convention; this repo contains no engine configuration (Low).

### Open questions

1. **Deployment configuration** — no site config, worker sizing, or infrastructure definitions exist in this repo; actual scalability posture depends on the hosting bench, which is out of scope here.
2. **Which roles/allowances are actually configured** at the deploying organisation (over-delivery role, over-billing role, QI relaxation switch, valuation defaults) cannot be determined from code — they are runtime settings (`Stock Settings`, `Accounts Settings`, `Manufacturing Settings`).
3. **Chemical-industry-specific compliance** (SDS management, GHS labelling, ADR transport data) is not evidenced (§3.5); whether it is handled by custom fields/apps in the live system is unknown.
4. **Local divergence from upstream** — a diff against upstream `frappe/erpnext` was not performed; whether this fork carries customer-specific patches (beyond the commits sampled) is an open question.
5. The Job Card transition diagram (§3.3.6) is inferred from the status enum and controller flows; exact trigger conditions per transition were not exhaustively traced.
