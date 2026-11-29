from datetime import date
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from .models import Vehicle, VehiclePersonRelationship, Person, FollowUp


def ordinal(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def evaluate_vehicle_triggers(vehicle: Vehicle, today: date) -> List[Dict[str, Any]]:
    triggers = []
    if vehicle.inventory_status not in ("LEAD", "IN_INSPECTION"):
        return triggers

    # 1. Insurance Expiry within 10 days (Direct Revenue Model)
    if vehicle.insurance_valid_upto:
        days_to_ins = (vehicle.insurance_valid_upto - today).days
        if 0 <= days_to_ins <= 10:
            triggers.append({
                "priority": 105,
                "bucket": "INSURANCE",
                "action": "WHATSAPP",
                "intent_type": "INSURANCE_10D_REVENUE",
                "reason": f"Motor Insurance expires in {days_to_ins} day(s) ({vehicle.insurance_valid_upto}). High-margin renewal revenue + warm door-opener.",
                "evidence": f"Insurance Valid Upto: {vehicle.insurance_valid_upto}",
                "confidence": "HIGH",
            })
        elif -15 <= days_to_ins < 0:
            triggers.append({
                "priority": 102,
                "bucket": "INSURANCE",
                "action": "CALL",
                "intent_type": "INSURANCE_LAPSED_URGENT",
                "reason": f"Motor Insurance lapsed {abs(days_to_ins)} day(s) ago ({vehicle.insurance_valid_upto}). Urgent renewal opportunity.",
                "evidence": f"Insurance Expired: {vehicle.insurance_valid_upto}",
                "confidence": "HIGH",
            })

    # 2. Purchase Anniversary (Any Year: 1st, 2nd, 3rd, 4th, 5th+ — Today or within next 3 days)
    if vehicle.registration_date and today.year > vehicle.registration_date.year:
        try:
            anniv_this_year = vehicle.registration_date.replace(year=today.year)
        except ValueError:
            anniv_this_year = vehicle.registration_date.replace(year=today.year, day=28)
        days_to_anniv = (anniv_this_year - today).days
        if 0 <= days_to_anniv <= 3:
            completed_years = today.year - vehicle.registration_date.year
            when_str = "TODAY" if days_to_anniv == 0 else f"in {days_to_anniv} day(s)"
            pitch_note = (
                "Pure warm wish + insurance check-in (Years 1-2)."
                if completed_years < 3
                else f"{ordinal(completed_years)} Year milestone — includes subtle upgrade/5-yr tax pitch."
            )
            triggers.append({
                "priority": 99 if days_to_anniv == 0 else 93,
                "bucket": "ANNIVERSARY",
                "action": "WHATSAPP",
                "intent_type": "ANNIVERSARY_WISH",
                "reason": f"{ordinal(completed_years)} Car Anniversary {when_str} (Reg: {vehicle.registration_date}). {pitch_note}",
                "evidence": f"Registration Date: {vehicle.registration_date} ({ordinal(completed_years)} Anniversary)",
                "confidence": "HIGH",
            })

    # 3. WB Road Tax Expiry within 10 days (Gate-Opener to Car Acquisition)
    if vehicle.tax_valid_upto:
        days_to_tax = (vehicle.tax_valid_upto - today).days
        if 0 <= days_to_tax <= 10:
            triggers.append({
                "priority": 95,
                "bucket": "TAX_GATE",
                "action": "WHATSAPP",
                "intent_type": "TAX_10D_REMINDER",
                "reason": f"WB 5-Yr Road Tax due in {days_to_tax} day(s) ({vehicle.tax_valid_upto}). Gate-opener before owner pays renewal tax.",
                "evidence": f"Tax Valid Upto: {vehicle.tax_valid_upto}",
                "confidence": "HIGH",
            })

    # 4. 4.5 to 5.2 Year WB Tax Window
    if vehicle.registration_date:
        years_owned = (today - vehicle.registration_date).days / 365.25
        if 4.5 <= years_owned <= 5.25:
            triggers.append({
                "priority": 80,
                "bucket": "TAX_GATE",
                "action": "CALL",
                "intent_type": "5YR_ACQUISITION_PITCH",
                "reason": f"Vehicle is {years_owned:.1f} yrs old—entering West Bengal 5-year tax renewal zone.",
                "evidence": f"Reg Date: {vehicle.registration_date} ({years_owned:.1f} yrs)",
                "confidence": "HIGH" if years_owned >= 4.8 else "MEDIUM",
            })

    return triggers


def build_whatsapp_script(intent_type: str, owner_name: str, vehicle: Vehicle) -> str:
    car_label = f"{vehicle.make or ''} {vehicle.model or ''}".strip() or vehicle.registration_raw
    today = date.today()
    years = max(1, today.year - vehicle.registration_date.year) if vehicle.registration_date else 1
    ord_yr = ordinal(years)

    if intent_type == "ANNIVERSARY_WISH":
        if years in (1, 2):
            return (
                f"Namaskar {owner_name} ji! Warmest wishes on the {ord_yr} anniversary of your {car_label} ({vehicle.registration_raw}). "
                f"Hope every journey has been smooth and memorable! Whenever you need assistance with cashless insurance renewal, "
                f"service advice, or anything for your car, our team is always just a message away."
            )
        elif years == 3:
            return (
                f"Namaskar {owner_name} ji! Congratulations on completing {years} wonderful years ({ord_yr} Anniversary) with your {car_label} ({vehicle.registration_raw}). "
                f"Hope the car is running great! Usually from the 3rd year onwards, many car owners start exploring upgrade options before the 5-year West Bengal road tax cycle comes closer. "
                f"If you would ever like a free, no-obligation market valuation of your car or assistance with insurance renewal, feel free to reply anytime!"
            )
        elif years == 4:
            return (
                f"Namaskar {owner_name} ji! Heartiest wishes on the {ord_yr} anniversary of your {car_label} ({vehicle.registration_raw}). "
                f"With your car entering its 5th year—when West Bengal 5-year road tax renewal comes up next—this is often the best sweet spot for resale value before paying renewal tax. "
                f"If you are thinking of upgrading or want to check today's best spot-purchase offer for your car, let us know!"
            )
        else:
            return (
                f"Namaskar {owner_name} ji! Congratulations on completing {years} years ({ord_yr} Anniversary) with your {car_label} ({vehicle.registration_raw})! "
                f"Since the 5-year West Bengal road tax milestone is right around this period, many owners choose to upgrade or sell rather than spend on tax renewal. "
                f"If you'd like an instant valuation with spot payment and hassle-free RC transfer, just reply YES and we'll share today's best offer."
            )

    if intent_type in ("INSURANCE_10D_REVENUE", "INSURANCE_LAPSED_URGENT"):
        return (
            f"Namaskar {owner_name} ji, a friendly reminder that the motor insurance for your {car_label} ({vehicle.registration_raw}) "
            f"is due on {vehicle.insurance_valid_upto}. We offer instant cashless policy renewal with maximum NCB discount—and if you are "
            f"also considering upgrading or selling your car, we can give you a free spot valuation. Reply YES for a quick quote!"
        )

    if intent_type in ("TAX_10D_REMINDER", "5YR_ACQUISITION_PITCH"):
        return (
            f"Namaskar {owner_name} ji, quick reminder that the 5-year West Bengal road tax for your {car_label} ({vehicle.registration_raw}) "
            f"is coming up ({vehicle.tax_valid_upto}). Before spending on renewal, if you'd like to know today's best exchange or direct-purchase "
            f"offer for your car, let us know—we handle instant payment and full RC transfer."
        )

    return (
        f"Namaskar {owner_name} ji, we are currently looking for well-maintained {car_label} cars like yours ({vehicle.registration_raw}) "
        f"for verified buyers with instant payment and smooth RC transfer. Let us know if you're open to a quick valuation!"
    )


def generate_mission_queue(db: Session, today: date | None = None) -> List[Dict[str, Any]]:
    today = today or date.today()
    missions: List[Dict[str, Any]] = []

    open_followups = (
        db.query(FollowUp)
        .filter(FollowUp.status == "OPEN", FollowUp.due_date <= today)
        .order_by(FollowUp.due_date.asc())
        .all()
    )
    for fu in open_followups:
        person = db.query(Person).filter(Person.id == fu.person_id).first()
        vehicle = db.query(Vehicle).filter(Vehicle.id == fu.vehicle_id).first() if fu.vehicle_id else None
        phone = next((c.value_normalized for c in (person.contacts if person else []) if c.channel == "PHONE" and not c.do_not_contact), "")
        overdue_days = (today - fu.due_date).days
        missions.append({
            "mission_id": f"fu_{fu.id}",
            "bucket": "FOLLOW_UP",
            "source_type": "FOLLOW_UP",
            "source_id": fu.id,
            "priority": 120 + min(overdue_days, 25),
            "action": fu.action_type,
            "intent_type": "PRIORITY_FOLLOW_UP",
            "person_id": person.id if person else None,
            "person_name": person.full_name if person else "Unknown",
            "phone": phone,
            "vehicle_id": vehicle.id if vehicle else None,
            "vehicle_label": f"{vehicle.registration_raw} ({vehicle.make or ''} {vehicle.model or ''})".strip() if vehicle else "General Inquiry",
            "verification_status": vehicle.verification_status if vehicle else "UNVERIFIED",
            "reason": f"{'OVERDUE ' + str(overdue_days) + 'd — ' if overdue_days > 0 else 'DUE TODAY — '}{fu.note}",
            "evidence": f"Scheduled Due Date: {fu.due_date}",
            "confidence": "HIGH",
            "whatsapp_draft": f"Namaskar {person.full_name if person else ''} ji, following up regarding your {vehicle.registration_raw if vehicle else 'vehicle'}. {fu.note}",
        })

    vehicles = db.query(Vehicle).filter(Vehicle.deleted_at.is_(None), Vehicle.inventory_status.in_(["LEAD", "IN_INSPECTION"])).all()
    for v in vehicles:
        triggers = evaluate_vehicle_triggers(v, today)
        if not triggers:
            continue
        for trg in triggers:
            vpr = db.query(VehiclePersonRelationship).filter(VehiclePersonRelationship.vehicle_id == v.id, VehiclePersonRelationship.is_current.is_(True)).first()
            person = db.query(Person).filter(Person.id == vpr.person_id).first() if vpr else None
            if not person:
                continue
            phone = next((c.value_normalized for c in person.contacts if c.channel == "PHONE" and not c.do_not_contact), "")
            if not phone:
                continue

            missions.append({
                "mission_id": f"veh_{v.id}_{trg['intent_type']}",
                "bucket": trg["bucket"],
                "source_type": "KAIRA_TRIGGER",
                "source_id": v.id,
                "priority": trg["priority"],
                "action": trg["action"],
                "intent_type": trg["intent_type"],
                "person_id": person.id,
                "person_name": person.full_name,
                "phone": phone,
                "vehicle_id": v.id,
                "vehicle_label": f"{v.registration_raw} ({v.make or ''} {v.model or ''})".strip(),
                "verification_status": v.verification_status,
                "reason": trg["reason"],
                "evidence": trg["evidence"],
                "confidence": trg["confidence"],
                "whatsapp_draft": build_whatsapp_script(trg["intent_type"], person.full_name, v),
            })

    return sorted(missions, key=lambda m: m["priority"], reverse=True)
