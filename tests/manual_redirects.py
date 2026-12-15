
from app.database import SessionLocal
from app.services import get_url_by_short_code

db = SessionLocal()

try:
    result = get_url_by_short_code(db, "A5SnMcRIRs")

    if result:
        print("ID:", result.id)
        print("Short URL:", result.short_url)
        print("Original URL:", result.original_url)
    else:
        print("Short URL not found")

finally:
    db.close()
