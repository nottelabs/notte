# Scrape Nike products

<img src="https://github.com/user-attachments/assets/8555bf30-73b4-45b4-b7b6-fe9bdb209ff7" width=600>


This example shows how you can scrape a website using Notte.

We will focus on scraping the Nike website, but the same approach can be used to scrape any website.

Goal:
1. Scrape the categories of products on the Nike website (i.e men's shoes, women's shoes, etc.)
2. For each category, scrape the products on the page (name, price, product page url)

## Setup

Follow the setup instructions in the [README](../README.md).

## Run

```bash
python agent.py
```

For a shorter run that scrapes one category, use `python agent.py --max-categories 1`.

## Output

The output will be saved in the `nike_results` directory.
