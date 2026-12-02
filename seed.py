from app import create_app
from extensions import db
from models import User


def seed_database():
    """Development seed script: creates only the Super Administrator account (no pre-filled companies or students)."""
    app = create_app()
    with app.app_context():
        existing_admin = User.query.filter_by(email="admin@hiresync.local").first()
        if existing_admin:
            print("Super Administrator account already exists (admin@hiresync.local).")
            return

        admin = User(
            full_name="Platform Super Admin",
            email="admin@hiresync.local",
            role="super_admin",
            account_status="active",
        )
        admin.set_password("Admin@12345")
        db.session.add(admin)
        db.session.commit()

        print("Created Super Administrator account:")
        print("  Super Admin : admin@hiresync.local / Admin@12345  (via /admin/login)")


if __name__ == "__main__":
    seed_database()
