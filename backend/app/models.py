from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Float, Boolean, Date, DateTime, ForeignKey, Text
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(20), default="OWNER")
    is_active = Column(Boolean, default=True)

class Person(Base):
    __tablename__ = "persons"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False, index=True)
    address = Column(Text, nullable=True)
    city = Column(String(80), nullable=True)
    person_type = Column(String(30), default="SELLER")
    notes = Column(Text, nullable=True)
    provenance_source = Column(String(50), default="MANUAL")
    confidence = Column(String(20), default="MEDIUM")
    created_at = Column(DateTime, default=datetime.utcnow)
    deleted_at = Column(DateTime, nullable=True)

    contacts = relationship("ContactIdentity", back_populates="person", cascade="all, delete-orphan")
    vprs = relationship("VehiclePersonRelationship", back_populates="person")

class ContactIdentity(Base):
    __tablename__ = "contact_identities"
    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False)
    channel = Column(String(20), default="PHONE")
    value_raw = Column(String(100), nullable=False)
    value_normalized = Column(String(100), nullable=False, index=True)
    is_primary = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    do_not_contact = Column(Boolean, default=False)

    person = relationship("Person", back_populates="contacts")

class Vehicle(Base):
    __tablename__ = "vehicles"
    id = Column(Integer, primary_key=True, index=True)
    registration_raw = Column(String(30), nullable=False)
    registration_normalized = Column(String(20), unique=True, nullable=False, index=True)
    make = Column(String(80), nullable=True)
    model = Column(String(100), nullable=True)
    variant = Column(String(100), nullable=True)
    mfg_year = Column(Integer, nullable=True)
    fuel_type = Column(String(30), nullable=True)
    registration_date = Column(Date, nullable=True, index=True)
    tax_valid_upto = Column(Date, nullable=True, index=True)
    insurance_valid_upto = Column(Date, nullable=True)
    puc_valid_upto = Column(Date, nullable=True)
    inventory_status = Column(String(30), default="LEAD", index=True)
    verification_status = Column(String(30), default="UNVERIFIED")
    expected_seller_price = Column(Float, nullable=True)
    dealership_offer_price = Column(Float, nullable=True)
    provenance_source = Column(String(50), default="MANUAL")
    created_at = Column(DateTime, default=datetime.utcnow)
    deleted_at = Column(DateTime, nullable=True)

    vprs = relationship("VehiclePersonRelationship", back_populates="vehicle")
    finance = relationship("VehicleFinance", back_populates="vehicle", uselist=False)

class VehiclePersonRelationship(Base):
    __tablename__ = "vehicle_person_relationships"
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=False, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False, index=True)
    role = Column(String(30), default="REGISTERED_OWNER")
    is_current = Column(Boolean, default=True)
    confidence = Column(String(20), default="MEDIUM")
    evidence_note = Column(Text, nullable=True)
    provenance_source = Column(String(50), default="MANUAL")
    created_at = Column(DateTime, default=datetime.utcnow)

    vehicle = relationship("Vehicle", back_populates="vprs")
    person = relationship("Person", back_populates="vprs")

class InteractionLog(Base):
    __tablename__ = "interaction_logs"
    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True, index=True)
    channel = Column(String(20), nullable=False)
    outcome = Column(String(40), nullable=False)
    summary_note = Column(Text, nullable=False)
    quoted_price = Column(Float, nullable=True)
    created_by = Column(String(64), default="owner")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class FollowUp(Base):
    __tablename__ = "follow_ups"
    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True, index=True)
    due_date = Column(Date, nullable=False, index=True)
    action_type = Column(String(20), default="CALL")
    note = Column(Text, nullable=False)
    status = Column(String(20), default="OPEN", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class VehicleFinance(Base):
    __tablename__ = "vehicle_finances"
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), unique=True, nullable=False)
    acquisition_cost = Column(Float, default=0.0)
    refurbishment_cost = Column(Float, default=0.0)
    rto_transfer_cost = Column(Float, default=0.0)
    other_expenses = Column(Float, default=0.0)
    selling_price = Column(Float, default=0.0)
    amount_received = Column(Float, default=0.0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    vehicle = relationship("Vehicle", back_populates="finance")

class DocumentRecord(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String(20), nullable=False, index=True)
    entity_id = Column(Integer, nullable=False, index=True)
    doc_type = Column(String(30), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    verification_status = Column(String(20), default="UNVERIFIED")
    uploaded_at = Column(DateTime, default=datetime.utcnow)
