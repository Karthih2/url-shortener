import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

db_url = os.getenv("DB_URL")

if not db_url:
    raise ValueError("DB_URL is missing from the environment variables")

# Configure the database connection
engine = create_engine(
    db_url,
    pool_pre_ping=True
)

# Configure how database sessions are created
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Create the base for ORM models
Base = declarative_base()

# Provide db session to API requests
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        
# # Check if the database connection is successful
# try:
#     engine.connect()
#     print("Database connection successful!")
# except Exception as e:
#     print(f"Error connecting to database: {e}")