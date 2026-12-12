from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="SAP MRP & Purchase Requisition Microservice")

# Plant inventory master data (Mirrors SAP Material Master MRP views)
MATERIALS = {
    "SOLENOID-24V": {
        "description": "24V DC Industrial Solenoid Valve",
        "current_stock": 35,
        "daily_demand": 8,
        "lead_time_days": 5,
        "safety_stock": 20,
        "unit_price_inr": 650,
        "preferred_vendor": "VND-101 (Pune Precision Controls)",
    },
    "GEAR-402": {
        "description": "CNC Hardened Helical Gear",
        "current_stock": 180,
        "daily_demand": 12,
        "lead_time_days": 7,
        "safety_stock": 40,
        "unit_price_inr": 425,
        "preferred_vendor": "VND-103 (Apex Engineering Chakan)",
    },
    "BEARING-6205": {
        "description": "Deep Groove Ball Bearing 6205-2RS",
        "current_stock": 18,
        "daily_demand": 10,
        "lead_time_days": 4,
        "safety_stock": 25,
        "unit_price_inr": 190,
        "preferred_vendor": "VND-102 (Western Bearings Mumbai)",
    },
}

PR_LOG = []


class PurchaseReqInput(BaseModel):
    part_code: str
    order_qty: int
    plant: str = "PUNE-01"


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """
    <html>
    <head><title>SAP MRP & PR Microservice</title></head>
    <body style="font-family: Arial, sans-serif; max-width: 760px; margin: 40px auto; color: #1f2937;">
      <h2>Plant MRP Inventory &amp; Purchase Requisition Microservice</h2>
      <p>Containerized FastAPI service simulating <b>SAP MD04 (Stock/Requirements)</b> and <b>ME51N (Purchase Requisition)</b> workflows.</p>
      <ul>
        <li><b>Interactive API Docs (Swagger UI):</b> <a href="/docs">/docs</a></li>
        <li><b>Check MRP Reorder Math:</b> <code>GET /mrp/SOLENOID-24V</code> | <code>GET /mrp/GEAR-402</code> | <code>GET /mrp/BEARING-6205</code></li>
        <li><b>Create Purchase Requisition:</b> <code>POST /create-pr</code></li>
      </ul>
    </body>
    </html>
    """


@app.get("/mrp/{part_code}")
def evaluate_mrp(part_code: str):
    code = part_code.upper()
    if code not in MATERIALS:
        raise HTTPException(status_code=404, detail=f"Material {code} not in plant master")

    item = MATERIALS[code]
    # Standard Supply Chain Formula: ROP = (Daily Demand * Lead Time) + Safety Stock
    reorder_point = (item["daily_demand"] * item["lead_time_days"]) + item["safety_stock"]
    shortfall = reorder_point - item["current_stock"]
    needs_pr = shortfall > 0
    suggested_qty = max(shortfall + item["safety_stock"], 0) if needs_pr else 0

    return {
        "material": code,
        "description": item["description"],
        "current_stock": item["current_stock"],
        "calculated_reorder_point": reorder_point,
        "formula_breakdown": f"({item['daily_demand']}/day * {item['lead_time_days']}d lead) + {item['safety_stock']} safety",
        "mrp_status": "TRIGGER_PR_ME51N" if needs_pr else "STOCK_SUFFICIENT",
        "suggested_order_qty": suggested_qty,
        "estimated_cost_inr": suggested_qty * item["unit_price_inr"],
        "preferred_vendor": item["preferred_vendor"],
    }


@app.post("/create-pr")
def create_purchase_requisition(req: PurchaseReqInput):
    code = req.part_code.upper()
    if code not in MATERIALS:
        raise HTTPException(status_code=404, detail=f"Material {code} not in plant master")
    if req.order_qty <= 0:
        raise HTTPException(status_code=400, detail="Order quantity must be greater than zero")

    item = MATERIALS[code]
    total_value = req.order_qty * item["unit_price_inr"]
    approval_level = "Plant Head Approval (> ₹50,000)" if total_value > 50000 else "Auto-Approved (< ₹50,000)"

    pr_record = {
        "pr_number": f"PR-1000{len(PR_LOG) + 1}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "plant": req.plant,
        "material": code,
        "order_qty": req.order_qty,
        "total_value_inr": total_value,
        "release_strategy": approval_level,
        "assigned_vendor": item["preferred_vendor"],
    }
    PR_LOG.append(pr_record)
    return {"message": "Purchase Requisition created", "requisition": pr_record}
