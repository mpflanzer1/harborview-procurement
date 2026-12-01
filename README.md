# Harborview Hotels | Procurement Intelligence

MGT145 — Stage 4: Agent development and implementation

This is a local Python + Streamlit prototype of the two proposed procurement agents, using the original Stage 3 synthetic datasets. It produces actual simulated outputs, not just a slide or mockup. No real supplier systems, payments, orders, contracts, or guest information are involved.

## 1. Start the dashboard

**Windows (easiest):** Install Python 3.10–3.12 from https://www.python.org/downloads/ if necessary (check “Add Python to PATH”). Extract the entire ZIP into a regular folder. Double-click `Start_Harborview.bat`. The first launch installs dependencies from the internet, then starts the local dashboard. If the browser does not open automatically, visit the Local URL printed in the terminal, usually http://localhost:8501. Keep the terminal open while using the app; Ctrl+C stops the server.

**Manual installation (Windows/macOS/Linux):** Open a terminal in the extracted Harborview_Stage4 folder. Run:

```bash
python -m venv .venv
```

Activate the environment using one of these commands:

- Windows Command Prompt: `.venv\Scripts\activate.bat`
- Windows PowerShell: `.venv\Scripts\Activate.ps1` (if blocked, use Command Prompt instead)
- macOS/Linux: `source .venv/bin/activate`

Then run:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On macOS/Linux, use `python3` for the initial command if `python` is unavailable. No AI API key or paid service is needed. Network access is needed to install packages; the prototype runs locally afterward.

## 2. Dashboard workflow

1. **Data & scenarios:** Start with the bundled data, upload the original Excel workbook or ZIP, or upload one or more correctly named CSV files. Click **Load & validate uploaded data**. Inspect the input tables and data dictionary. Complete packages must contain all 14 datasets. Individual CSVs replace the corresponding bundled tables; select all files you want to replace together. Uploading new data invalidates displayed results, not saved prior run files.
2. Choose **BASE** or another operating scenario in the sidebar. Click **Run both agents**. The agents automatically generate draft requisitions, supplier scorecards, recommendations, exception records, and forecasts. The chosen scenario applies only to that run.
3. **Overview:** Inspect metrics and exception summaries. These are simulated draft amounts, projected conditions, and actual local computation times, not realized cost savings.
4. **Inventory & replenishment:** Filter hotel/product, inspect dated inventory forecasts and receipt audit, review draft calculations, and approve, reject or override a quantity. Rejections and overrides need reasons; override quantities must meet supplier minimum/pack constraints.
5. **Supplier evaluation:** Select a sourcing requirement, inspect eligibility, costs, scores, weights and explanations. Approve a top-ranked supplier, override to another eligible supplier with a reason, or reject with a reason. Ineligible suppliers cannot be approved through this prototype. A sourcing approval never updates the separate approved replenishment agreements.
6. **Activity & approvals:** Inspect human decisions and exceptions and download the full current or archived run. The original agent outputs remain unchanged as an audit trail; review outcomes are separately recorded in `approval_log.csv`.

## 3. Recommended demonstration

| Step | Scenario and record | Expected behavior (verified in engine checks) |
|---|---|---|
| 1 | BASE, Hotel 03 / SHAMPOO | 100 units projected at lead time; 700-unit draft, $560 |
| 2 | BASE, REQ001 | SUP_C 96.83 vs SUP_A 94.30; SUP_B excluded |
| 3 | Record an inventory approval and a supplier decision | A timestamped review is saved; no transaction occurs |
| 4 | PEAK, Hotel 01 / SHAMPOO | Monitor changes to an 850-unit draft |
| 5 | DELAY, Hotel 02 / SHAMPOO | Urgent pre-arrival shortage on November 22 |
| 6 | PRICE_CHANGE, REQ001 | SUP_A becomes first at 94.30 |
| 7 | MISSING_STOCK, Hotel 08 / TRASH_BAG | Blocked, rather than treating missing data as zero |

Use the remaining scenarios for your Stage 5 testing: MISSING_OCC, MOQ_PACK, NO_ELIGIBLE, NO_APPROVED, ZERO_STOCK. Stage 3 documentation supplies the independent expected behavior.

## 4. How the system implements the business requirements

| File | Responsibility |
|---|---|
| app.py | Shared Streamlit interface, upload, charts, filtering, approvals and downloads |
| data_loader.py | CSV/ZIP/XLSX parsing, typed schema, duplicate/foreign-key checks, isolated scenario application |
| inventory_agent.py | Demand = rooms × occupancy × usage; dated receipts; lead-time reserve check; target horizon = lead time + 7 days; minimum/pack rounding; automated draft and exception records |
| supplier_agent.py | Eligibility, delivered cost, weighted supplier scores, ranking, exclusions and scorecard recommendations |
| engine.py | Runs both agents, persists input snapshots and generated outputs, validates and records human reviews |
| data/ | Unchanged original Stage 3 CSV inputs |
| data_dictionary.csv | Original schema and input definitions |
| run_simulation.py | CLI execution without Streamlit |
| test_agents.py | Executable engine and upload acceptance checks |
| implementation_checks.txt | Actual unit-test output recorded during development |
| outputs/ | Local run directories containing input snapshot, metadata, forecast, requisitions, supplier scorecards, exceptions and approval log |

The agents use deterministic, explainable decision rules rather than a live generative model. The user starts an analysis cycle; draft actions are initiated by the agents without another prompt. This is a supervised, rule-based agentic simulation, not an independently operating production AI platform. It is consistent with the Stage 2 decision formulas and Stage 4's emphasis on accessible workflows. There is no background daily scheduler in this prototype. A new run simulates the next decision cycle using the supplied snapshot; it does not consume inventory or place approved orders automatically.

**Implementation choices:** A close supplier score difference is flagged at one point or less (illustrative review threshold). Normal deliveries are assumed to arrive before that day's consumption, and urgent stockouts are checked strictly before the normal arrival day. Forecasts cover the relevant target horizon, not a rolling multi-period business simulation. Missing relevant inputs block affected decisions. The original input snapshot and agent drafts are preserved; review decisions are append-only within a run. Human review cannot be authenticated in this local classroom prototype: reviewer name is self-entered. No actual security/access-control infrastructure is implemented.

## 5. Reproducibility and checks

From the project folder:

```bash
python -m unittest -v
python run_simulation.py --scenario BASE
python run_simulation.py --scenario DELAY
```

The development environment executed 16 automated checks successfully, covering all ten supplied scenarios, receipt treatment, review safeguards, and CSV/ZIP/XLSX uploads. Python syntax compilation passed. A baseline CLI run and its output files are included. The original complete Stage 3 ZIP was also directly imported during development. These checks establish the engine behavior, but are not a substitute for the Stage 5 business evaluation or classroom UI acceptance testing.

**Important verification limit:** Streamlit was unavailable in the development container and package installation was blocked by network restrictions. Consequently the Streamlit UI was written and syntax-checked but not launched or browser-tested here. First run the dashboard locally and verify the upload, buttons, plots, approval forms, and archive download before presenting. If a Python or package error occurs, copy the terminal traceback for troubleshooting.

No savings, realized stockout reduction or manual processing-time improvement are claimed: Stage 5 should establish a comparable baseline and measure results. Other future work includes rolling daily simulations, approval delays, delivery uncertainty, automated scheduling, persistent multiuser identities and permissions, and optional LLM-generated explanations grounded in the deterministic calculations.
