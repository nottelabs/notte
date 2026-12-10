# @sniptest filename=notte_sdk_methods.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    session.act("click the first link")  # The AI picks the matching action and runs it
    data = session.scrape(instructions="Extract the main heading of the page")
