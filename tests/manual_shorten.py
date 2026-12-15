
from app.database import SessionLocal
from app.services import shorten_url
from app.schemas import URLCreate

db = SessionLocal()

try:
    #     url_data = URLCreate(
#     original_url="https://fastapi.tiangolo.com",
#     custom_url="fastapi"
# )
    # url_data = URLCreate(
    #     original_url="https://example.org",
    #     custom_url="fastapi"
    # )
    url_data = URLCreate(
    original_url="https://www.python.org",
    custom_url=None
)

    try:
        result = shorten_url(db, url_data)

        print("ID:", result.id)
        print("Original URL:", result.original_url)
        print("Short URL:", result.short_url)
        print("Custom URL:", result.custom_url)

    except ValueError as error:
        print("Validation failed:", error)

finally:
    db.close()
