# @sniptest filename=linkedin_step.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as page:
    url = "https://www.linkedin.com/"

    # observe the page, pick an action and run it, in one step
    page.execute(type="goto", url=url)
    res = page.act("click 'jobs'")
    print(res.status, res.action)

    # another one
    res = page.act("dismiss the sign in check")
    print(res.status, res.action)
