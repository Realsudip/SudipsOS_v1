import io
from datetime import timedelta
import pandas as pd
from typing import Dict, Any
from sqlalchemy.orm import Session
from .models import Person, ContactIdentity, Vehicle, VehiclePersonRelationship, InteractionLog, FollowUp
from .normalization import normalize_phone_in, normalize_registration, parse_flexible_date


def calc_wb_5yr_tax_due(reg_date, explicit_tax_date):
    if explicit_tax_date:
        return explicit_tax_date
    if not reg_date:
        return None
    try:
        return reg_date.replace(year=reg_date.year + 5) - timedelta(days=1)
    except ValueError:
        return reg_date.replace(year=reg_date.year + 5, day=28) - timedelta(days=1)


def preview_or_import_sheet(
    db: Session,
    file_bytes: bytes,
    filename: str,
    dry_run: bool = True,
    source_tag: str = "RTO_XLSX_2021_26"
) -> Dict[str, Any]:
    buf = io.BytesIO(file_bytes)
    if filename.lower().endswith(".csv"):
        df = pd.read_csv(buf)
        make_map = {}
        df_logs = pd.DataFrame()
        df_owners = pd.DataFrame()
    else:
        xls = pd.ExcelFile(buf)
        main_sheet = "Sheet1" if "Sheet1" in xls.sheet_names else xls.sheet_names[0]
        df = pd.read_excel(xls, sheet_name=main_sheet)

        make_map = {}
        if "Make_Mapping" in xls.sheet_names:
            df_mm = pd.read_excel(xls, sheet_name="Make_Mapping")
            for _, r in df_mm.iterrows():
                kw = str(r.get("Model Keyword", "")).strip().upper()
                mk = str(r.get("Make", "")).strip().upper()
                if kw and mk and kw != "NAN":
                    make_map[kw] = mk

        df_logs = pd.read_excel(xls, sheet_name="FOLLOWUP_LOG") if "FOLLOWUP_LOG" in xls.sheet_names else pd.DataFrame()
        df_owners = pd.read_excel(xls, sheet_name="OWNER_HISTORY") if "OWNER_HISTORY" in xls.sheet_names else pd.DataFrame()

    stats = {
        "dry_run": dry_run,
        "total_rows": len(df),
        "blank_skipped": 0,
        "new_persons": 0,
        "matched_existing_persons": 0,
        "new_vehicles": 0,
        "matched_existing_vehicles": 0,
        "new_vpr_links": 0,
        "existing_comments_migrated": 0,
        "followup_logs_migrated": 0,
        "owner_history_migrated": 0,
        "sample_preview": [],
    }

    seen_phones = {}
    seen_vehicles = {}
    seller_id_to_vehicle = {}
    seller_id_to_person = {}

    def s_val(row, col):
        v = row.get(col)
        if v is None or (isinstance(v, float) and pd.isna(v)) or pd.isna(v):
            return ""
        txt = str(v).strip()
        return "" if txt.lower() == "nan" else txt

    for idx, row in df.iterrows():
        raw_id = s_val(row, "ID")
        raw_name = s_val(row, "NAME")
        raw_phone = s_val(row, "MOBILE")
        alt_phone = s_val(row, "ALTERNATIVE MOBILE")
        raw_reg = s_val(row, "REG NO")
        addr1 = s_val(row, "ADDRESS")
        addr2 = s_val(row, "ADDRESS 2")
        full_addr = f"{addr1} {addr2}".strip()
        raw_make = s_val(row, "MAKE")
        raw_model = s_val(row, "MODEL VARIANT")
        reg_dt = parse_flexible_date(row.get("REG DATE"))
        explicit_tax = parse_flexible_date(row.get("TAX VALID UNTIL"))
        tax_due = calc_wb_5yr_tax_due(reg_dt, explicit_tax)
        ins_dt = parse_flexible_date(row.get("INSURANCE VALID UNTIL"))
        puc_dt = parse_flexible_date(row.get("PUC VALID UNTIL"))
        comment = s_val(row, "COMMENT")
        interest = s_val(row, "INTEREST STATUS")
        deal_status = s_val(row, "DEAL STATUS")
        next_fu = parse_flexible_date(row.get("NEXT FOLLOWUP"))
        next_act = s_val(row, "NEXT ACTION") or "CALL"
        exp_price_str = s_val(row, "EXPECTED PRICE")
        fuel = s_val(row, "FUEL")
        ver_status = s_val(row, "VEHICLE VERIFICATION STATUS") or "UNVERIFIED"

        # Infer MAKE from Make_Mapping if blank
        if not raw_make and raw_model:
            upper_mod = raw_model.upper()
            for kw, mk in make_map.items():
                if kw in upper_mod:
                    raw_make = mk
                    break

        norm_phone = normalize_phone_in(raw_phone)
        norm_alt = normalize_phone_in(alt_phone)
        norm_reg = normalize_registration(raw_reg)

        if not raw_name and not norm_phone and not norm_reg:
            stats["blank_skipped"] += 1
            continue

        # Person deduplication
        person = seen_phones.get(norm_phone) if norm_phone else None
        if not person and norm_phone and not dry_run:
            ci = db.query(ContactIdentity).filter(ContactIdentity.value_normalized == norm_phone).first()
            if ci:
                person = ci.person

        if person or (norm_phone and norm_phone in seen_phones):
            stats["matched_existing_persons"] += 1
        else:
            stats["new_persons"] += 1
            if dry_run:
                if norm_phone:
                    seen_phones[norm_phone] = True
            else:
                person = Person(
                    full_name=raw_name or f"Owner ({norm_phone or norm_reg})",
                    address=full_addr or None,
                    notes=f"Interest: {interest}" if interest else None,
                    provenance_source=source_tag,
                    confidence="MEDIUM",
                )
                db.add(person)
                db.flush()
                if norm_phone:
                    seen_phones[norm_phone] = person
                    db.add(ContactIdentity(person_id=person.id, channel="PHONE", value_raw=raw_phone, value_normalized=norm_phone, is_primary=True))
                if norm_alt and norm_alt != norm_phone:
                    db.add(ContactIdentity(person_id=person.id, channel="PHONE", value_raw=alt_phone, value_normalized=norm_alt, is_primary=False))

        # Vehicle deduplication
        vehicle = seen_vehicles.get(norm_reg) if norm_reg else None
        if not vehicle and norm_reg and not dry_run:
            vehicle = db.query(Vehicle).filter(Vehicle.registration_normalized == norm_reg).first()

        if vehicle or (norm_reg and norm_reg in seen_vehicles):
            stats["matched_existing_vehicles"] += 1
        else:
            stats["new_vehicles"] += 1
            if dry_run:
                if norm_reg:
                    seen_vehicles[norm_reg] = True
            else:
                inv_status = "SOLD" if deal_status.upper() == "CLOSED" else "LEAD"
                exp_price = float(exp_price_str) if exp_price_str.replace(".", "", 1).isdigit() else None
                vehicle = Vehicle(
                    registration_raw=raw_reg.upper(),
                    registration_normalized=norm_reg,
                    make=raw_make or None,
                    model=raw_model or None,
                    mfg_year=reg_dt.year if reg_dt else None,
                    fuel_type=fuel or None,
                    registration_date=reg_dt,
                    tax_valid_upto=tax_due,
                    insurance_valid_upto=ins_dt,
                    puc_valid_upto=puc_dt,
                    inventory_status=inv_status,
                    verification_status=ver_status,
                    expected_seller_price=exp_price,
                    provenance_source=source_tag,
                )
                db.add(vehicle)
                db.flush()
                if norm_reg:
                    seen_vehicles[norm_reg] = vehicle

        if not dry_run and person and vehicle:
            if raw_id:
                try:
                    sid = int(float(raw_id))
                    seller_id_to_vehicle[sid] = vehicle.id
                    seller_id_to_person[sid] = person.id
                except ValueError:
                    pass

            existing_vpr = db.query(VehiclePersonRelationship).filter_by(vehicle_id=vehicle.id, person_id=person.id).first()
            if not existing_vpr:
                db.add(VehiclePersonRelationship(
                    vehicle_id=vehicle.id,
                    person_id=person.id,
                    role="REGISTERED_OWNER",
                    confidence="MEDIUM",
                    provenance_source=source_tag,
                ))
                stats["new_vpr_links"] += 1

            if comment or interest:
                db.add(InteractionLog(
                    person_id=person.id,
                    vehicle_id=vehicle.id,
                    channel="NOTE",
                    outcome=interest.upper() if interest else "IMPORTED_NOTE",
                    summary_note=comment or f"Imported status: {interest}",
                    created_by="sheet_import",
                ))
                stats["existing_comments_migrated"] += 1

            if next_fu:
                db.add(FollowUp(
                    person_id=person.id,
                    vehicle_id=vehicle.id,
                    due_date=next_fu,
                    action_type=next_act.upper() if next_act.upper() in ("CALL", "WHATSAPP", "VISIT") else "CALL",
                    note=comment or f"Scheduled from sheet ({interest or 'Follow-up'})",
                    status="OPEN",
                ))

        if len(stats["sample_preview"]) < 5:
            stats["sample_preview"].append({
                "id": raw_id,
                "name": raw_name,
                "phone": norm_phone,
                "reg": norm_reg,
                "make_model": f"{raw_make} {raw_model}".strip(),
                "reg_date": str(reg_dt),
                "calculated_5yr_tax_due": str(tax_due),
                "interest": interest,
            })

    # Migrate FOLLOWUP_LOG & OWNER_HISTORY on live import
    if not dry_run:
        for _, r in df_logs.iterrows():
            try:
                sid = int(float(r.get("SELLER ID")))
            except Exception:
                continue
            vid = seller_id_to_vehicle.get(sid)
            pid = seller_id_to_person.get(sid)
            cmt = s_val(r, "COMMENT")
            if pid and cmt:
                db.add(InteractionLog(
                    person_id=pid,
                    vehicle_id=vid,
                    channel="CALL",
                    outcome=s_val(r, "INTEREST STATUS") or "LOGGED",
                    summary_note=cmt,
                    created_by=s_val(r, "USER") or "Sudip",
                ))
                stats["followup_logs_migrated"] += 1

        for _, r in df_owners.iterrows():
            try:
                sid = int(float(r.get("SELLER ID")))
            except Exception:
                continue
            vid = seller_id_to_vehicle.get(sid)
            old_name = s_val(r, "OLD OWNER")
            old_mob = normalize_phone_in(s_val(r, "OLD MOBILE"))
            if vid and old_name:
                old_p = Person(full_name=old_name, provenance_source="OWNER_HISTORY_SHEET", confidence="HIGH")
                db.add(old_p)
                db.flush()
                if old_mob:
                    db.add(ContactIdentity(person_id=old_p.id, channel="PHONE", value_raw=s_val(r, "OLD MOBILE"), value_normalized=old_mob))
                db.add(VehiclePersonRelationship(
                    vehicle_id=vid,
                    person_id=old_p.id,
                    role="HISTORICAL_OWNER",
                    is_current=False,
                    confidence="HIGH",
                    evidence_note=s_val(r, "REASON"),
                    provenance_source="OWNER_HISTORY_SHEET",
                ))
                stats["owner_history_migrated"] += 1

        db.commit()

    return stats
