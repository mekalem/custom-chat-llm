# test_db.py
from app.database import get_db, check_db_connection

def test_connection():
    if check_db_connection():
        print("✅ Database connection successful!")
    else:
        print("❌ Database connection failed!")

if __name__ == "__main__":
    test_connection()