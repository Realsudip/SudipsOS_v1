import os
from pathlib import Path
env_file = Path(__file__).resolve().parent.parent / ".env"
if env_file.exists():
    for line in env_file.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ[k.strip()] = v.strip()

import os
import uuid
from datetime import date, timedelta
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
import jwt

from .models import (
    Base, User, Person, ContactIdentity, Vehicle, VehiclePersonRelationship,
    InteractionLog, FollowUp, VehicleFinance, DocumentRecord
)
from .normalization import normalize_phone_in, normalize_registration, parse_flexible_date
from .kaira_engine import generate_mission_queue, evaluate_vehicle_triggers, build_whatsapp_script
from .importer import preview_or_import_sheet
from .gsheet_sync import sync_vehicle_and_followup_to_gsheet

DATABASE_URL = "sqlite:///./sudipsos_v1.db"
JWT_SECRET = os.getenv("SUDIPSOS_SECRET", "sudipsos-local-dev-secret-key-2026")
UPLOAD_DIR = os.path.abspath("./uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SudipsOS v1 — Dealership Operating System", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(security), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(status_code=401, detail="Missing authentication token")
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])
        user = db.query(User).filter(User.id == int(payload["sub"]), User.is_active.is_(True)).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

def require_owner(user: User = Depends(get_current_user)) -> User:
    if user.role != "OWNER":
        raise HTTPException(status_code=403, detail="Owner authorization required for this action")
    return user

def seed_initial_data():
    db = SessionLocal()
    try:
        if not db.query(User).first():
            db.add(User(username="sudip", full_name="Sudip Das", password_hash="sudip123", role="OWNER"))
            db.add(User(username="staff", full_name="Dealership Executive", password_hash="staff123", role="AGENT"))
            db.commit()

        if db.query(Vehicle).count() == 0:
            today = date.today()
            p1 = Person(full_name="Arindam Chatterjee", address="Inda, Kharagpur", city="Kharagpur", confidence="HIGH")
            db.add(p1)
            db.flush()
            db.add(ContactIdentity(person_id=p1.id, channel="PHONE", value_raw="9832112233", value_normalized="+919832112233", is_verified=True))
            v1 = Vehicle(
                registration_raw="WB-34-AK-4521",
                registration_normalized="WB34AK4521",
                make="Maruti Suzuki",
                model="Swift ZXI",
                mfg_year=today.year - 5,
                fuel_type="Petrol",
                registration_date=date(today.year - 5, today.month, today.day),
                tax_valid_upto=today + timedelta(days=7),
                inventory_status="LEAD",
                verification_status="RC_VERIFIED",
                expected_seller_price=435000,
            )
            db.add(v1)
            db.flush()
            db.add(VehiclePersonRelationship(vehicle_id=v1.id, person_id=p1.id, role="REGISTERED_OWNER", confidence="HIGH"))

            p2 = Person(full_name="Subrata Mondal", address="Prembazar, Kharagpur", city="Kharagpur", confidence="HIGH")
            db.add(p2)
            db.flush()
            db.add(ContactIdentity(person_id=p2.id, channel="PHONE", value_raw="9434055667", value_normalized="+919434055667"))
            v2 = Vehicle(
                registration_raw="WB-34-BH-8890",
                registration_normalized="WB34BH8890",
                make="Hyundai",
                model="i20 Sportz",
                mfg_year=today.year - 5,
                fuel_type="Diesel",
                registration_date=today - timedelta(days=1819),
                tax_valid_upto=today + timedelta(days=6),
                inventory_status="LEAD",
                expected_seller_price=480000,
            )
            db.add(v2)
            db.flush()
            db.add(VehiclePersonRelationship(vehicle_id=v2.id, person_id=p2.id, role="REGISTERED_OWNER", confidence="HIGH"))
            db.add(FollowUp(person_id=p2.id, vehicle_id=v2.id, due_date=today, action_type="CALL", note="Call before tax renewal deadline; owner asked for ₹4.8L last week"))

            p3 = Person(full_name="Debashis Ghosh", address="Midnapore Town", city="Midnapore", confidence="HIGH")
            db.add(p3)
            db.flush()
            db.add(ContactIdentity(person_id=p3.id, channel="PHONE", value_raw="9732199887", value_normalized="+919732199887"))
            v3 = Vehicle(
                registration_raw="WB-33-C-1092",
                registration_normalized="WB33C1092",
                make="Tata",
                model="Nexon XZ+",
                mfg_year=2021,
                fuel_type="Petrol",
                registration_date=date(2021, 6, 15),
                tax_valid_upto=date(2026, 6, 14),
                inventory_status="ACQUIRED_IN_STOCK",
                verification_status="VAHAN_VERIFIED",
            )
            db.add(v3)
            db.flush()
            db.add(VehiclePersonRelationship(vehicle_id=v3.id, person_id=p3.id, role="REGISTERED_OWNER", is_current=False, confidence="HIGH"))
            db.add(VehicleFinance(vehicle_id=v3.id, acquisition_cost=560000, refurbishment_cost=18500, rto_transfer_cost=4500, selling_price=645000))
            db.commit()
    finally:
        db.close()

seed_initial_data()

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username, User.password_hash == req.password).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": str(user.id), "role": user.role}, JWT_SECRET, algorithm="HS256")
    return {"access_token": token, "role": user.role, "full_name": user.full_name}

@app.get("/api/missions")
def get_missions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"missions": generate_mission_queue(db)}

class SellerVehicleCreate(BaseModel):
    full_name: str
    phone: str
    address: Optional[str] = None
    registration_no: str
    make: Optional[str] = None
    model: Optional[str] = None
    mfg_year: Optional[int] = None
    fuel_type: Optional[str] = None
    registration_date: Optional[str] = None
    tax_valid_upto: Optional[str] = None
    expected_seller_price: Optional[float] = None
    relationship_role: str = "REGISTERED_OWNER"

@app.post("/api/intake")
def create_seller_vehicle_intake(payload: SellerVehicleCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    norm_phone = normalize_phone_in(payload.phone)
    norm_reg = normalize_registration(payload.registration_no)
    if not norm_phone or not norm_reg:
        raise HTTPException(status_code=400, detail="Valid phone and registration number are required")

    ci = db.query(ContactIdentity).filter(ContactIdentity.value_normalized == norm_phone).first()
    if ci:
        person = ci.person
    else:
        person = Person(full_name=payload.full_name.strip(), address=payload.address, confidence="HIGH")
        db.add(person)
        db.flush()
        db.add(ContactIdentity(person_id=person.id, channel="PHONE", value_raw=payload.phone, value_normalized=norm_phone, is_verified=True))

    vehicle = db.query(Vehicle).filter(Vehicle.registration_normalized == norm_reg).first()
    if not vehicle:
        vehicle = Vehicle(
            registration_raw=payload.registration_no.upper().strip(),
            registration_normalized=norm_reg,
            make=payload.make,
            model=payload.model,
            mfg_year=payload.mfg_year,
            fuel_type=payload.fuel_type,
            registration_date=parse_flexible_date(payload.registration_date),
            tax_valid_upto=parse_flexible_date(payload.tax_valid_upto),
            expected_seller_price=payload.expected_seller_price,
            inventory_status="LEAD",
        )
        db.add(vehicle)
        db.flush()

    existing_vpr = db.query(VehiclePersonRelationship).filter_by(vehicle_id=vehicle.id, person_id=person.id).first()
    if not existing_vpr:
        db.add(VehiclePersonRelationship(vehicle_id=vehicle.id, person_id=person.id, role=payload.relationship_role, confidence="HIGH"))

    db.commit()
    return {"status": "ok", "person_id": person.id, "vehicle_id": vehicle.id}

@app.get("/api/vehicles")
def list_vehicles(q: Optional[str] = None, filter_segment: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    today = date.today()
    query = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None))
    if q:
        term = f"%{q.strip()}%"
        query = query.filter((Vehicle.registration_raw.ilike(term)) | (Vehicle.make.ilike(term)) | (Vehicle.model.ilike(term)))
    if filter_segment == "IN_STOCK":
        query = query.filter(Vehicle.inventory_status == "ACQUIRED_IN_STOCK")
    elif filter_segment == "INSURANCE_DUE_10D":
        query = query.filter(Vehicle.insurance_valid_upto.isnot(None), Vehicle.insurance_valid_upto <= today + timedelta(days=10))
    elif filter_segment == "TAX_DUE_10D":
        query = query.filter(Vehicle.tax_valid_upto.isnot(None), Vehicle.tax_valid_upto <= today + timedelta(days=10))
    elif filter_segment == "AGE_4_TO_5_YR":
        query = query.filter(
            Vehicle.registration_date.isnot(None),
            Vehicle.registration_date <= today - timedelta(days=int(4 * 365.25)),
            Vehicle.registration_date >= today - timedelta(days=int(5.3 * 365.25)),
        )

    rows = query.order_by(Vehicle.id.desc()).limit(200).all()
    results = []
    for v in rows:
        vpr = db.query(VehiclePersonRelationship).filter_by(vehicle_id=v.id, is_current=True).first()
        person = db.query(Person).filter_by(id=vpr.person_id).first() if vpr else None
        phone = next((c.value_normalized for c in (person.contacts if person else []) if c.channel == "PHONE"), "")
        triggers = evaluate_vehicle_triggers(v, today)
        results.append({
            "id": v.id,
            "registration_raw": v.registration_raw,
            "make": v.make,
            "model": v.model,
            "mfg_year": v.mfg_year,
            "registration_date": str(v.registration_date) if v.registration_date else None,
            "tax_valid_upto": str(v.tax_valid_upto) if v.tax_valid_upto else None,
            "insurance_valid_upto": str(v.insurance_valid_upto) if v.insurance_valid_upto else None,
            "inventory_status": v.inventory_status,
            "verification_status": v.verification_status,
            "expected_seller_price": v.expected_seller_price,
            "owner_name": person.full_name if person else "Unlinked",
            "person_id": person.id if person else None,
            "phone": phone,
            "top_trigger": triggers[0]["reason"] if triggers else None,
            "whatsapp_script": build_whatsapp_script(triggers[0]["intent_type"], person.full_name if person else "Sir", v) if triggers else build_whatsapp_script("GENERAL", person.full_name if person else "Sir", v),
        })
    return {"vehicles": results}

@app.get("/api/vehicles/{vehicle_id}")
def get_vehicle_workspace(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v = db.query(Vehicle).filter(Vehicle.id == vehicle_id, Vehicle.deleted_at.is_(None)).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    vprs = db.query(VehiclePersonRelationship).filter_by(vehicle_id=v.id).all()
    linked_people = []
    for rel in vprs:
        p = db.query(Person).filter_by(id=rel.person_id).first()
        if p:
            linked_people.append({
                "vpr_id": rel.id,
                "person_id": p.id,
                "full_name": p.full_name,
                "address": p.address,
                "role": rel.role,
                "is_current": rel.is_current,
                "confidence": rel.confidence,
                "contacts": [{"channel": c.channel, "value": c.value_normalized} for c in p.contacts],
            })

    today = date.today()
    triggers = evaluate_vehicle_triggers(v, today)
    primary_owner_name = linked_people[0]["full_name"] if linked_people else "Sir"
    best_intent = triggers[0]["intent_type"] if triggers else "GENERAL"
    smart_wa_script = build_whatsapp_script(best_intent, primary_owner_name, v)
    logs = db.query(InteractionLog).filter_by(vehicle_id=v.id).order_by(InteractionLog.created_at.desc()).all()
    followups = db.query(FollowUp).filter_by(vehicle_id=v.id).order_by(FollowUp.due_date.asc()).all()
    docs = db.query(DocumentRecord).filter_by(entity_type="VEHICLE", entity_id=v.id).all()
    fin = v.finance if user.role == "OWNER" else None

    return {
        "vehicle": {
            "id": v.id,
            "registration_raw": v.registration_raw,
            "make": v.make,
            "model": v.model,
            "mfg_year": v.mfg_year,
            "fuel_type": v.fuel_type,
            "registration_date": str(v.registration_date) if v.registration_date else None,
            "tax_valid_upto": str(v.tax_valid_upto) if v.tax_valid_upto else None,
            "insurance_valid_upto": str(v.insurance_valid_upto) if v.insurance_valid_upto else None,
            "inventory_status": v.inventory_status,
            "verification_status": v.verification_status,
            "expected_seller_price": v.expected_seller_price,
            "smart_wa_script": smart_wa_script,
        },
        "linked_people": linked_people,
        "timeline": [{"id": l.id, "channel": l.channel, "outcome": l.outcome, "summary_note": l.summary_note, "quoted_price": l.quoted_price, "created_at": l.created_at.isoformat()} for l in logs],
        "followups": [{"id": f.id, "due_date": str(f.due_date), "action_type": f.action_type, "note": f.note, "status": f.status} for f in followups],
        "documents": [{"id": d.id, "doc_type": d.doc_type, "filename": d.original_filename, "verification_status": d.verification_status, "uploaded_at": d.uploaded_at.isoformat()} for d in docs],
        "finance": {
            "acquisition_cost": fin.acquisition_cost,
            "refurbishment_cost": fin.refurbishment_cost,
            "rto_transfer_cost": fin.rto_transfer_cost,
            "other_expenses": fin.other_expenses,
            "selling_price": fin.selling_price,
            "net_profit": fin.selling_price - (fin.acquisition_cost + fin.refurbishment_cost + fin.rto_transfer_cost + fin.other_expenses),
        } if fin else None,
    }

class InteractionCreate(BaseModel):
    person_id: int
    vehicle_id: Optional[int] = None
    channel: str
    outcome: str
    summary_note: str
    quoted_price: Optional[float] = None
    complete_followup_id: Optional[int] = None
    next_followup_date: Optional[str] = None
    next_followup_action: str = "CALL"
    next_followup_note: Optional[str] = None

@app.post("/api/interactions")
def log_interaction(payload: InteractionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    log = InteractionLog(
        person_id=payload.person_id,
        vehicle_id=payload.vehicle_id,
        channel=payload.channel,
        outcome=payload.outcome,
        summary_note=payload.summary_note,
        quoted_price=payload.quoted_price,
        created_by=user.username,
    )
    db.add(log)
    if payload.complete_followup_id:
        fu = db.query(FollowUp).filter_by(id=payload.complete_followup_id).first()
        if fu:
            fu.status = "DONE"
    elif payload.vehicle_id:
        # Close prior open follow-ups on this vehicle when logging a fresh update
        prior_fus = db.query(FollowUp).filter_by(vehicle_id=payload.vehicle_id, status="OPEN").all()
        for pfu in prior_fus:
            pfu.status = "DONE"
    if payload.next_followup_date:
        due = parse_flexible_date(payload.next_followup_date)
        if due:
            db.add(FollowUp(person_id=payload.person_id, vehicle_id=payload.vehicle_id, due_date=due, action_type=payload.next_followup_action, note=payload.next_followup_note or f"Follow up after {payload.outcome}"))
    db.commit()
    gsync = {"synced": False}
    if payload.vehicle_id:
        veh = db.query(Vehicle).filter_by(id=payload.vehicle_id).first()
        if veh:
            try:
                gsync = sync_vehicle_and_followup_to_gsheet(
                    reg_normalized=veh.registration_normalized,
                    comment=payload.summary_note,
                    interest_status=payload.outcome,
                    next_followup=payload.next_followup_date,
                    deal_status=veh.inventory_status,
                    user_name=user.full_name,
                    append_log=True,
                )
            except Exception as exc:
                gsync = {"synced": False, "error": str(exc)}
    return {"status": "logged", "interaction_id": log.id, "google_sheet_sync": gsync}

class FinanceUpdate(BaseModel):
    acquisition_cost: float = 0.0
    refurbishment_cost: float = 0.0
    rto_transfer_cost: float = 0.0
    other_expenses: float = 0.0
    selling_price: float = 0.0
    inventory_status: Optional[str] = None

@app.put("/api/vehicles/{vehicle_id}/finance")
def update_vehicle_finance(vehicle_id: int, payload: FinanceUpdate, db: Session = Depends(get_db), owner: User = Depends(require_owner)):
    v = db.query(Vehicle).filter_by(id=vehicle_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    fin = db.query(VehicleFinance).filter_by(vehicle_id=vehicle_id).first()
    if not fin:
        fin = VehicleFinance(vehicle_id=vehicle_id)
        db.add(fin)
    fin.acquisition_cost = payload.acquisition_cost
    fin.refurbishment_cost = payload.refurbishment_cost
    fin.rto_transfer_cost = payload.rto_transfer_cost
    fin.other_expenses = payload.other_expenses
    fin.selling_price = payload.selling_price
    if payload.inventory_status:
        v.inventory_status = payload.inventory_status
    db.commit()
    return {"status": "updated"}

@app.post("/api/documents/upload")
async def upload_document(entity_type: str = Form(...), entity_id: int = Form(...), doc_type: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    safe_name = f"{uuid.uuid4().hex}_{os.path.basename(file.filename or 'doc.bin')}"
    dest = os.path.join(UPLOAD_DIR, safe_name)
    content = await file.read()
    with open(dest, "wb") as f:
        f.write(content)
    rec = DocumentRecord(entity_type=entity_type.upper(), entity_id=entity_id, doc_type=doc_type.upper(), original_filename=file.filename or safe_name, stored_path=dest)
    db.add(rec)
    db.commit()
    return {"id": rec.id, "filename": rec.original_filename}

@app.get("/api/documents/{doc_id}/download")
def download_document(doc_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rec = db.query(DocumentRecord).filter_by(id=doc_id).first()
    if not rec or not os.path.exists(rec.stored_path):
        raise HTTPException(status_code=404, detail="Document not found")
    return FileResponse(rec.stored_path, filename=rec.original_filename)

@app.get("/api/reports/overview")
def get_live_reports(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    today = date.today()
    total_leads = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None), Vehicle.inventory_status == "LEAD").count()
    in_stock = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None), Vehicle.inventory_status == "ACQUIRED_IN_STOCK").count()
    sold_count = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None), Vehicle.inventory_status == "SOLD").count()
    tax_due_10d = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None), Vehicle.inventory_status == "LEAD", Vehicle.tax_valid_upto.isnot(None), Vehicle.tax_valid_upto <= today + timedelta(days=10)).count()
    overdue_followups = db.query(FollowUp).filter(FollowUp.status == "OPEN", FollowUp.due_date <= today).count()

    capital_tied_up = 0.0
    expected_gross_profit = 0.0
    if user.role == "OWNER":
        stock_finances = db.query(VehicleFinance).join(Vehicle, Vehicle.id == VehicleFinance.vehicle_id).filter(Vehicle.inventory_status == "ACQUIRED_IN_STOCK").all()
        for f in stock_finances:
            cost = f.acquisition_cost + f.refurbishment_cost + f.rto_transfer_cost + f.other_expenses
            capital_tied_up += cost
            if f.selling_price > 0:
                expected_gross_profit += (f.selling_price - cost)

    return {
        "total_seller_leads": total_leads,
        "vehicles_in_stock": in_stock,
        "vehicles_sold": sold_count,
        "tax_due_within_10_days": tax_due_10d,
        "due_or_overdue_followups": overdue_followups,
        "capital_tied_up_inr": capital_tied_up if user.role == "OWNER" else None,
        "projected_stock_profit_inr": expected_gross_profit if user.role == "OWNER" else None,
    }

@app.post("/api/import/sheet")
async def import_sheet_endpoint(dry_run: bool = Form(True), file: UploadFile = File(...), db: Session = Depends(get_db), owner: User = Depends(require_owner)):
    content = await file.read()
    return preview_or_import_sheet(db, content, file.filename or "sheet.csv", dry_run=dry_run)

import requests as http_requests

class VahanVerifyRequest(BaseModel):
    api_url: Optional[str] = None
    api_key: Optional[str] = None
    simulate_if_no_key: bool = True


def _deep_find(obj, keys):
    if isinstance(obj, dict):
        lower_map = {str(k).lower(): v for k, v in obj.items()}
        for k in keys:
            val = lower_map.get(k.lower())
            if val not in (None, "", "null", "NA", "N/A"):
                return val
        for v in obj.values():
            found = _deep_find(v, keys)
            if found not in (None, "", "null", "NA", "N/A"):
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _deep_find(item, keys)
            if found not in (None, "", "null", "NA", "N/A"):
                return found
    return None


def extract_vahan_fields(raw_json: dict) -> dict:
    """Recursively extracts Way2API /api/v1/rc/verify and standard VAHAN JSON fields."""
    return {
        "owner_name": _deep_find(raw_json, ["owner_name", "ownerName", "registered_owner", "owner", "name"]),
        "address": _deep_find(raw_json, ["present_address", "presentAddress", "permanent_address", "permanentAddress", "address"]),
        "make": _deep_find(raw_json, ["maker_description", "makerDescription", "vehicle_manufacturer_name", "maker", "make", "manufacturer"]),
        "model": _deep_find(raw_json, ["maker_model", "makerModel", "model", "vehicle_model"]),
        "fuel_type": _deep_find(raw_json, ["fuel_type", "fuelType", "fuel"]),
        "registration_date": _deep_find(raw_json, ["registration_date", "registrationDate", "reg_date", "regDate"]),
        "tax_valid_upto": _deep_find(raw_json, ["tax_upto", "taxUpto", "tax_paid_upto", "taxPaidUpto", "mv_tax_upto", "tax_valid_upto"]),
        "insurance_valid_upto": _deep_find(raw_json, ["insurance_upto", "insuranceUpto", "vehicle_insurance_upto", "insurance_validity", "insurance_expiry", "insuranceExpiryDate"]),
        "puc_valid_upto": _deep_find(raw_json, ["pucc_upto", "puccUpto", "puc_upto", "pucUpto"]),
        "financer": _deep_find(raw_json, ["financer", "financier", "hypothecation"]),
        "rc_status": _deep_find(raw_json, ["rc_status", "rcStatus", "status"]) or "ACTIVE",
    }


@app.post("/api/vehicles/{vehicle_id}/vahan-verify")
def verify_vehicle_with_vahan(
    vehicle_id: int,
    payload: VahanVerifyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    v = db.query(Vehicle).filter(Vehicle.id == vehicle_id, Vehicle.deleted_at.is_(None)).first()
    if not v:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    api_url = (payload.api_url or os.getenv("VAHAN_API_URL", "")).strip()
    api_key = (payload.api_key or os.getenv("VAHAN_API_KEY", "")).strip()

    if api_url and api_key:
        try:
            resp = http_requests.post(
                api_url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={"rc_number": v.registration_normalized},
                timeout=25,
            )
            if not resp.ok:
                raise HTTPException(status_code=502, detail=f"Way2API ({resp.status_code}): {resp.text[:300]}")
            raw_body = resp.json()
            print("WAY2API RAW RESPONSE:", raw_body)
            parsed = extract_vahan_fields(raw_body)
            source_label = "VAHAN_LIVE_API"
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"VAHAN API error: {exc}")
    elif payload.simulate_if_no_key:
        today = date.today()
        vpr = db.query(VehiclePersonRelationship).filter_by(vehicle_id=v.id, is_current=True).first()
        cur_p = db.query(Person).filter_by(id=vpr.person_id).first() if vpr else None
        parsed = {
            "owner_name": cur_p.full_name if cur_p else "VAHAN VERIFIED OWNER",
            "address": cur_p.address if (cur_p and cur_p.address) else "Kharagpur, Paschim Medinipur, WB",
            "make": v.make or "MARUTI SUZUKI",
            "model": v.model or "SWIFT VXI",
            "fuel_type": v.fuel_type or "PETROL",
            "registration_date": str(v.registration_date) if v.registration_date else None,
            "tax_valid_upto": str(v.tax_valid_upto) if v.tax_valid_upto else str(today + timedelta(days=9)),
            "insurance_valid_upto": str(v.insurance_valid_upto) if v.insurance_valid_upto else str(today + timedelta(days=8)),
            "puc_valid_upto": str(today + timedelta(days=140)),
            "financer": "NO HYPOTHECATION",
            "rc_status": "ACTIVE",
        }
        source_label = "VAHAN_SANDBOX_PREVIEW"
    else:
        raise HTTPException(status_code=400, detail="Provide VAHAN API URL and API Key")

    # Apply verified facts onto Vehicle & Person records
    if parsed.get("make"):
        v.make = parsed["make"]
    if parsed.get("model"):
        v.model = parsed["model"]
    if parsed.get("fuel_type"):
        v.fuel_type = parsed["fuel_type"]
    if parsed.get("registration_date"):
        dt = parse_flexible_date(parsed["registration_date"])
        if dt:
            v.registration_date = dt
    if parsed.get("tax_valid_upto"):
        dt = parse_flexible_date(parsed["tax_valid_upto"])
        if dt:
            v.tax_valid_upto = dt
    if parsed.get("insurance_valid_upto"):
        dt = parse_flexible_date(parsed["insurance_valid_upto"])
        if dt:
            v.insurance_valid_upto = dt
    if parsed.get("puc_valid_upto"):
        dt = parse_flexible_date(parsed["puc_valid_upto"])
        if dt:
            v.puc_valid_upto = dt

    v.verification_status = "VAHAN_VERIFIED"
    v.provenance_source = source_label

    vpr = db.query(VehiclePersonRelationship).filter_by(vehicle_id=v.id, is_current=True).first()
    if vpr:
        person = db.query(Person).filter_by(id=vpr.person_id).first()
        if person:
            if parsed.get("owner_name"):
                person.full_name = parsed["owner_name"]
            if parsed.get("address"):
                person.address = parsed["address"]
            person.confidence = "HIGH"
        vpr.confidence = "HIGH"
        vpr.provenance_source = source_label

    db.add(InteractionLog(
        person_id=vpr.person_id if vpr else 1,
        vehicle_id=v.id,
        channel="NOTE",
        outcome="VAHAN_VERIFIED",
        summary_note=f"VAHAN Verified ({source_label}): Owner={parsed.get('owner_name')}, Insurance Upto={parsed.get('insurance_valid_upto')}, Tax Upto={parsed.get('tax_valid_upto')}, Financer={parsed.get('financer') or 'None'}",
        created_by=user.username,
    ))
    db.commit()

    try:
        sync_vehicle_and_followup_to_gsheet(
            reg_normalized=v.registration_normalized,
            owner_name=parsed.get("owner_name"),
            address=parsed.get("address"),
            tax_valid_upto=str(v.tax_valid_upto) if v.tax_valid_upto else None,
            insurance_valid_upto=str(v.insurance_valid_upto) if v.insurance_valid_upto else None,
            verification_status=v.verification_status,
            user_name=user.full_name,
            append_log=False,
        )
    except Exception as exc:
        print("VAHAN GSheet sync warning:", exc)
    return {"status": "verified", "source": source_label, "vahan_data": parsed}


from io import BytesIO
import pandas as pd
from fastapi.responses import StreamingResponse

@app.get("/api/export/excel")
def export_updated_excel(db: Session = Depends(get_db), owner: User = Depends(require_owner)):
    vehicles = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None)).order_by(Vehicle.id.asc()).all()
    rows = []
    for idx, v in enumerate(vehicles, start=1):
        vpr = db.query(VehiclePersonRelationship).filter_by(vehicle_id=v.id, is_current=True).first()
        p = db.query(Person).filter_by(id=vpr.person_id).first() if vpr else None
        phones = [c.value_normalized for c in (p.contacts if p else []) if c.channel == "PHONE"]
        latest_log = db.query(InteractionLog).filter_by(vehicle_id=v.id).order_by(InteractionLog.created_at.desc()).first()
        open_fu = db.query(FollowUp).filter_by(vehicle_id=v.id, status="OPEN").order_by(FollowUp.due_date.asc()).first()

        rows.append({
            "ID": idx,
            "REG NO": v.registration_raw,
            "REG DATE": str(v.registration_date) if v.registration_date else "",
            "NAME": p.full_name if p else "",
            "ADDRESS": p.address if p else "",
            "MAKE": v.make or "",
            "MODEL VARIANT": v.model or "",
            "MOBILE": phones[0] if phones else "",
            "ALTERNATIVE MOBILE": phones[1] if len(phones) > 1 else "",
            "COMMENT": latest_log.summary_note if latest_log else "",
            "NEXT FOLLOWUP": str(open_fu.due_date) if open_fu else "",
            "INTEREST STATUS": latest_log.outcome if latest_log else "",
            "LAST FOLLOWUP": latest_log.created_at.strftime("%Y-%m-%d %H:%M") if latest_log else "",
            "DEAL STATUS": v.inventory_status,
            "EXPECTED PRICE": v.expected_seller_price or "",
            "FUEL": v.fuel_type or "",
            "TAX VALID UNTIL": str(v.tax_valid_upto) if v.tax_valid_upto else "",
            "INSURANCE VALID UNTIL": str(v.insurance_valid_upto) if v.insurance_valid_upto else "",
            "PUC VALID UNTIL": str(v.puc_valid_upto) if v.puc_valid_upto else "",
            "VEHICLE VERIFICATION STATUS": v.verification_status,
        })

    logs = db.query(InteractionLog).order_by(InteractionLog.created_at.desc()).all()
    log_rows = [
        {
            "LOG ID": l.id,
            "VEHICLE ID": l.vehicle_id,
            "PERSON ID": l.person_id,
            "DATE": l.created_at.strftime("%Y-%m-%d %H:%M"),
            "CHANNEL": l.channel,
            "OUTCOME": l.outcome,
            "COMMENT": l.summary_note,
            "QUOTED PRICE": l.quoted_price or "",
            "USER": l.created_by,
        }
        for l in logs
    ]

    out = BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer, sheet_name="Sheet1", index=False)
        pd.DataFrame(log_rows).to_excel(writer, sheet_name="FOLLOWUP_LOG", index=False)
    out.seek(0)

    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=SudipsOS_Updated_RTO_Data.xlsx"},
    )
