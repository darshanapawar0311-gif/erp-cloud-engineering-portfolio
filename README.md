# End-to-End SAP Procurement & Cloud Engineering Suite

A unified full-stack cloud portfolio demonstrating **SAP S/4HANA Sourcing & Procurement (`MD04` / `ME49` / `ME51N` / `ME21N`)** workflows across both a live front-end web portal and a containerized Python backend microservice.

---

## System Modules

### 1. [Supplier RFQ & L1 Bid Evaluation Portal](./supplier-rfq-cloud-portal) *(Front-End Cloud Hosting)*
* **Live Cloud Demo:** [Open Interactive Supplier RFQ Portal](https://darshanapawar0311-gif.github.io/erp-cloud-engineering-portfolio/supplier-rfq-cloud-portal/)
* **Function:** Simulates **SAP `ME49` / `ME21N`** vendor quotation evaluation by comparing unit pricing and delivery lead times across suppliers to automatically identify the lowest compliant bidder (**L1**) for Purchase Order award.
* **Tech Stack:** HTML5, CSS3, JavaScript, Linux Git CLI, GitHub Pages (HTTPS CI/CD)

### 2. [SAP MRP & Purchase Requisition Microservice](./mrp-reorder-microservice) *(Back-End Docker Container)*
* **Source Code & Container:** [View Microservice & Dockerfile](./mrp-reorder-microservice)
* **Function:** Containerized **Python (`FastAPI`)** REST API simulating **SAP `MD04` Stock/Requirements** and **`ME51N` Purchase Requisition** creation:
  * **`GET /mrp/{part_code}`** — Computes dynamic `Reorder Point = (Daily Demand × Lead Time) + Safety Stock` for plant materials (`SOLENOID-24V`, `GEAR-402`, `BEARING-6205`) and flags shortfalls.
  * **`POST /create-pr`** — Validates order quantities, computes total INR commitment, and applies automated release strategy routing (`Auto-Approved` vs. `Plant Head Approval > ₹50,000`).
* **Tech Stack:** Python, FastAPI, Uvicorn, Docker (`python:3.11-slim`), REST JSON APIs
