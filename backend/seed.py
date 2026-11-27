from datetime import date

from backend.auth import hash_password
from backend.db import SessionLocal, init_db
from backend.models import Patient, User


def seed() -> None:
    """Create demo admin, doctor, patient user, and synthetic patients."""
    init_db()
    db = SessionLocal()
    try:
        p1 = db.query(Patient).filter(Patient.full_name == "Test Patient 01").first()
        if p1 is None:
            p1 = Patient(
                full_name="Test Patient 01",
                date_of_birth=date(1985, 3, 12),
                sex="female",
                external_id="SYN-001",
            )
            db.add(p1)
            db.flush()

        p2 = db.query(Patient).filter(Patient.full_name == "Test Patient 02").first()
        if p2 is None:
            p2 = Patient(
                full_name="Test Patient 02",
                date_of_birth=date(1978, 7, 24),
                sex="male",
                external_id="SYN-002",
            )
            db.add(p2)
            db.flush()

        demo_users = [
            ("admin", "admin123", "admin", None),
            ("dr_rao", "doctor123", "doctor", None),
            ("patient_01", "patient123", "patient", p1.id),
        ]
        for username, password, role, patient_id in demo_users:
            if db.query(User).filter(User.username == username).first() is None:
                db.add(
                    User(
                        username=username,
                        password_hash=hash_password(password),
                        role=role,
                        patient_id=patient_id,
                    )
                )

        db.commit()
        print("Seeded demo users (local demo only):")
        for username, password, role, _ in demo_users:
            print(f"  {role}: {username} / {password}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
