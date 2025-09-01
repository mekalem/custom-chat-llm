"""
Database initialization script
Save this as: scripts/init_db.py
Run with: python -m scripts.init_db
"""

import sys
import os
import asyncio
from sqlalchemy import text

# Add the parent directory to the path so we can import our app
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import engine, SessionLocal, Base, check_db_connection
from app.models.chatbot import Chatbot, ChatSession, ChatMessage, User

def create_tables():
    """Create all database tables."""
    print("Creating database tables...")
    try:
        Base.metadata.create_all(bind=engine)
        print("✅ Tables created successfully!")
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        return False
    return True

def check_connection():
    """Check database connection."""
    print("Checking database connection...")
    if check_db_connection():
        print("✅ Database connection successful!")
        return True
    else:
        print("❌ Database connection failed!")
        return False

def create_sample_data():
    """Create some sample data for testing."""
    print("Creating sample data...")
    
    with SessionLocal() as db:
        try:
            # Create a sample chatbot
            sample_chatbot = Chatbot(
                name="General Assistant",
                description="A helpful general-purpose chatbot",
                color="#007bff",
                icon="robot",
                features={
                    "model": "GPT 4.1 mini - multimodal",
                    "system_prompt": "You are a helpful assistant. Be friendly and informative.",
                    "temperature": 0.7,
                    "max_tokens": 2000
                },
                custom_fields=[],
                is_active=True
            )
            
            # Check if chatbot already exists
            existing = db.query(Chatbot).filter(Chatbot.name == "General Assistant").first()
            if not existing:
                db.add(sample_chatbot)
                db.commit()
                print(f"✅ Sample chatbot created with ID: {sample_chatbot.id}")
            else:
                print("ℹ️  Sample chatbot already exists")
            
            # Create another sample chatbot
            code_chatbot = Chatbot(
                name="Code Assistant",
                description="A chatbot specialized in helping with code and programming",
                color="#28a745",
                icon="code",
                features={
                    "model": "GPT 4.1 - multimodal",
                    "system_prompt": "You are a helpful programming assistant. Help users with code, debugging, and programming concepts.",
                    "temperature": 0.3,
                    "max_tokens": 3000
                },
                custom_fields=[],
                is_active=True
            )
            
            existing_code = db.query(Chatbot).filter(Chatbot.name == "Code Assistant").first()
            if not existing_code:
                db.add(code_chatbot)
                db.commit()
                print(f"✅ Code chatbot created with ID: {code_chatbot.id}")
            else:
                print("ℹ️  Code chatbot already exists")
                
        except Exception as e:
            print(f"❌ Error creating sample data: {e}")
            db.rollback()
            return False
    
    return True

def show_tables():
    """Show all tables in the database."""
    print("Checking database tables...")
    
    with SessionLocal() as db:
        try:
            # Get table names
            result = db.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name;
            """))
            
            tables = result.fetchall()
            
            if tables:
                print("📋 Found tables:")
                for table in tables:
                    print(f"  - {table[0]}")
            else:
                print("⚠️  No tables found in database")
                
        except Exception as e:
            print(f"❌ Error checking tables: {e}")

def main():
    """Main initialization function."""
    print("🚀 Initializing Database...")
    print("=" * 50)
    
    # Step 1: Check connection
    if not check_connection():
        print("Please check your database configuration in .env file")
        return
    
    # Step 2: Create tables
    if not create_tables():
        return
    
    # Step 3: Show tables
    show_tables()
    
    # Step 4: Create sample data
    create_sample_data()
    
    print("=" * 50)
    print("✅ Database initialization complete!")
    print("\nNext steps:")
    print("1. Update your .env file with correct database credentials")
    print("2. Run your FastAPI application")
    print("3. Test the endpoints using the sample chatbots")

if __name__ == "__main__":
    main()

# Additional utility functions
def reset_database():
    """Reset the database by dropping and recreating all tables."""
    print("⚠️  WARNING: This will delete all data!")
    response = input("Are you sure you want to reset the database? (yes/no): ")
    
    if response.lower() == 'yes':
        print("Dropping all tables...")
        Base.metadata.drop_all(bind=engine)
        print("Recreating all tables...")
        Base.metadata.create_all(bind=engine)
        print("✅ Database reset complete!")
    else:
        print("Database reset cancelled.")

def show_sample_queries():
    """Show some sample SQL queries for testing."""
    print("\n📝 Sample SQL queries for testing:")
    print("=" * 40)
    
    queries = [
        ("Count all chatbots:", "SELECT COUNT(*) FROM chatbots;"),
        ("List all chatbots:", "SELECT id, name, description FROM chatbots;"),
        ("Count sessions:", "SELECT COUNT(*) FROM chat_sessions;"),
        ("Count messages:", "SELECT COUNT(*) FROM chat_messages;"),
        ("Recent messages:", """
            SELECT cm.content, cm.is_user, cm.timestamp, cb.name as chatbot_name
            FROM chat_messages cm
            JOIN chat_sessions cs ON cm.session_id = cs.id
            JOIN chatbots cb ON cs.chatbot_id = cb.id
            ORDER BY cm.timestamp DESC
            LIMIT 10;
        """)
    ]
    
    for description, query in queries:
        print(f"\n{description}")
        print(query)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] == "reset":
            reset_database()
        elif sys.argv[1] == "queries":
            show_sample_queries()
        else:
            print("Usage: python init_db.py [reset|queries]")
    else:
        main()