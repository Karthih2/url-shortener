import hashlib
import secrets

max_value = 62 ** 10

def base62_encode(number: int) -> str:
    characters = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"

    # Handle the case when number is 0
    if number == 0:
        return characters[0]

    # Create an empty string/list to store encoded characters
    encoded = []
    while number > 0:
        quotient, remainder = divmod(number, 62)
        encoded.append(characters[remainder])

        number = quotient

    # Reverse the list and join it into a string
    return ''.join(reversed(encoded))

def generate_short_code(url: str, attempt: int = 0) -> str:
    salt = secrets.token_hex(8)
    hash_input = f"{url}:{attempt}:{salt}"
    digest = hashlib.sha256(hash_input.encode()).digest()
    number = int.from_bytes(digest,byteorder="big")

    short_number = number % max_value
    short_code = base62_encode(short_number)
    short_code = short_code.zfill(10)

    return short_code


# Run tests only when this file is executed directly
if __name__ == "__main__":

    url = "https://example.com"

    for attempt in range(3):
        code = generate_short_code(url, attempt)
        print(attempt, code, len(code))


# test_urls = [
#     "hello",
#     "https://www.example.com",
#     "https://google.com"
# ]

# for url in test_urls:
#     digest = hashlib.sha256(url.encode()).digest()
#     number = int.from_bytes(digest, byteorder="big")

#     short_number = number % (62 ** 10)
#     short_code = base62_encode(short_number).zfill(10)

#     print(url, "->", short_code, "->", len(short_code))

