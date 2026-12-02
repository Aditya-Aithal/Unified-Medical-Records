from datetime import date

from backend.auth import hash_password
from backend.db import SessionLocal, init_db
from backend.models import Hospital, Patient, User


def _get_or_create_hospital(db, name: str) -> Hospital:
    hosp = db.query(Hospital).filter(Hospital.name == name).first()
    if hosp is None:
        hosp = Hospital(name=name)
        db.add(hosp)
        db.flush()
    return hosp


def _get_or_create_patient(
    db,
    hospital_id: str,
    full_name: str,
    dob: date,
    sex: str,
    external_id: str,
) -> Patient:
    patient = (
        db.query(Patient)
        .filter(Patient.hospital_id == hospital_id, Patient.full_name == full_name)
        .first()
    )
    if patient is None:
        patient = Patient(
            hospital_id=hospital_id,
            full_name=full_name,
            date_of_birth=dob,
            sex=sex,
            external_id=external_id,
        )
        db.add(patient)
        db.flush()
    return patient


def seed() -> None:
    """Create two hospitals, hospital_admins, doctors, synthetic patients, system admin, and patient user."""
    init_db()
    db = SessionLocal()
    try:
        hosp_a = _get_or_create_hospital(db, "Metro General Hospital")
        hosp_b = _get_or_create_hospital(db, "City Heart Institute")

        p_a1 = _get_or_create_patient(
            db, hosp_a.id, "Test Patient 01", date(1985, 3, 12), "female", "SYN-001"
        )
        _get_or_create_patient(
            db, hosp_a.id, "Test Patient 02", date(1978, 7, 24), "male", "SYN-002"
        )

        _get_or_create_patient(
            db, hosp_b.id, "Arjun Mehta", date(1982, 11, 5), "male", "B-SYN-001"
        )
        _get_or_create_patient(
            db, hosp_b.id, "Nisha Kapoor", date(1991, 4, 18), "female", "B-SYN-002"
        )

        demo_users = [
            ("admin", "admin123", "admin", None, None),
            ("h_admin_a", "hadmin123", "hospital_admin", hosp_a.id, None),
            ("dr_rao", "doctor123", "doctor", hosp_a.id, None),
            ("h_admin_b", "hadmin123", "hospital_admin", hosp_b.id, None),
            ("dr_sen", "doctor123", "doctor", hosp_b.id, None),
            ("patient_01", "patient123", "patient", hosp_a.id, p_a1.id),
        ]
        for username, password, role, hospital_id, patient_id in demo_users:
            if db.query(User).filter(User.username == username).first() is None:
                db.add(
                    User(
                        username=username,
                        password_hash=hash_password(password),
                        role=role,
                        hospital_id=hospital_id,
                        patient_id=patient_id,
                    )
                )

        db.commit()
        print("Seeded hospitals and demo users (local demo only):")
        print(f"  Hospital A: {hosp_a.name} ({hosp_a.id})")
        print(f"  Hospital B: {hosp_b.name} ({hosp_b.id})")
        for username, password, role, hospital_id, _ in demo_users:
            hosp_tag = f" [hospital={hospital_id}]" if hospital_id else " [all hospitals]"
            print(f"  {role}: {username} / {password}{hosp_tag}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
