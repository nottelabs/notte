from notte_sdk import NotteClient
from pydantic import BaseModel

client = NotteClient()


class Product(BaseModel):
    name: str
    price: float


class Products(BaseModel):
    products: list[Product]


with client.Session() as session:
    session.execute(type="goto", url="https://example.com/products")

    # AI understands the page, picks the matching element and acts on it
    session.act("type laptops in the search box")

    # Structured extraction with LLM
    products = session.scrape(response_format=Products, instructions="Extract all products with names and prices")

# Every session is recorded
replay = session.replay()
replay.download("automation.mp4")
