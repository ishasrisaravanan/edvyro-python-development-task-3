"""Polite scraper for the EdVyro practice bookshop (Python Task 3).

Usage:
    python scraper.py --offline   # parse the bundled practice HTML
    python scraper.py             # check robots.txt and make one live request
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
import urllib.robotparser
from collections import defaultdict
from pathlib import Path
from statistics import mean

import requests
from bs4 import BeautifulSoup

URL = "https://edvyro.in/datasets/source-materials/book-catalogue-practice.html"
HEADERS = {
    "User-Agent": "EdVyroScrapingPractice/1.0 (educational project; contact: student@example.com)"
}
RATINGS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
BASE_DIR = Path(__file__).resolve().parent


def allowed(url: str) -> bool:
    """Check robots.txt before fetching; a missing robots.txt has no rules."""
    response = requests.get("https://edvyro.in/robots.txt", headers=HEADERS, timeout=15)
    if response.status_code == 404:
        return True
    response.raise_for_status()
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser.can_fetch(HEADERS["User-Agent"], url)


def fetch(url: str) -> str:
    """Make one timed request and return HTML only for a successful response."""
    response = requests.get(url, headers=HEADERS, timeout=15)
    response.raise_for_status()
    return response.text


def _required_text(card, selector: str, field: str) -> str:
    element = card.select_one(selector)
    if element is None:
        raise ValueError(f"Book {card.get('data-id', '<unknown>')} is missing {field}")
    return element.get_text(" ", strip=True)


def parse_books(html: str) -> list[dict]:
    """Parse book records; pages is None when the page-count element is absent."""
    soup = BeautifulSoup(html, "html.parser")
    books = []
    for card in soup.select("article.book"):
        book_id = card.get("data-id", "").strip()
        title = _required_text(card, ".title", "title")
        author = _required_text(card, ".author", "author")
        if author.lower().startswith("by "):
            author = author[3:].strip()
        category = _required_text(card, ".category", "category")

        price_text = _required_text(card, ".price", "price")
        price_digits = "".join(ch for ch in price_text if ch.isdigit())
        if not price_digits:
            raise ValueError(f"Invalid price for {book_id}: {price_text!r}")

        rating_element = card.select_one(".rating")
        if rating_element is None:
            raise ValueError(f"Book {book_id} is missing rating")
        rating_label = rating_element.get("aria-label", "")
        rating_class = next((c for c in rating_element.get("class", []) if c in RATINGS), None)
        if rating_label:
            rating = int(rating_label.split()[0])
        elif rating_class:
            rating = RATINGS[rating_class]
        else:
            raise ValueError(f"Invalid rating for {book_id}")
        if not 1 <= rating <= 5:
            raise ValueError(f"Rating out of range for {book_id}: {rating}")

        availability = card.select_one(".availability")
        if availability is None:
            raise ValueError(f"Book {book_id} is missing stock status")
        in_stock = "in-stock" in availability.get("class", [])

        pages_element = card.select_one(".pages")
        pages = None
        if pages_element is not None:
            page_digits = "".join(ch for ch in pages_element.get_text() if ch.isdigit())
            if page_digits:
                pages = int(page_digits)

        books.append({
            "id": book_id,
            "title": title,
            "author": author,
            "category": category,
            "price_inr": int(price_digits),
            "rating": rating,
            "in_stock": in_stock,
            "pages": pages,
        })
    return books


def save_csv(books: list[dict], path: str | Path) -> None:
    """Write all records to CSV; None page counts become empty cells."""
    fieldnames = ["id", "title", "author", "category", "price_inr", "rating", "in_stock", "pages"]
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(books)


def summarise(books: list[dict]) -> None:
    """Print category price averages and top in-stock books.

    Ties are broken alphabetically by title, then by ID.
    """
    if not books:
        print("No books found.")
        return
    prices_by_category = defaultdict(list)
    for book in books:
        prices_by_category[book["category"]].append(book["price_inr"])

    print("Average price by category (INR):")
    for category in sorted(prices_by_category):
        print(f"  {category}: ₹{mean(prices_by_category[category]):.2f}")

    in_stock = [book for book in books if book["in_stock"]]
    top_books = sorted(in_stock, key=lambda b: (-b["rating"], b["title"].casefold(), b["id"]))[:5]
    print("\nFive highest-rated books in stock:")
    for book in top_books:
        print(f"  {book['title']} — {book['author']} | {book['rating']}/5 | ₹{book['price_inr']}")
    print("Tie-break: title A–Z, then book ID.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="use the bundled saved HTML; no network request")
    args = parser.parse_args()
    if args.offline:
        html_path = BASE_DIR / "data" / "book-catalogue-practice.html"
        html = html_path.read_text(encoding="utf-8")
        print(f"Using saved HTML: {html_path.name}")
    else:
        try:
            if not allowed(URL):
                sys.exit("robots.txt does not allow this page for our User-Agent.")
            time.sleep(1)
            html = fetch(URL)
        except requests.RequestException as exc:
            sys.exit(f"Could not fetch the practice page: {exc}")

    books = parse_books(html)
    if len(books) != 30:
        print(f"Warning: expected 30 books, found {len(books)}.", file=sys.stderr)
    csv_path = BASE_DIR / "books.csv"
    save_csv(books, csv_path)
    print(f"Saved {len(books)} books to {csv_path.name}.")
    summarise(books)


if __name__ == "__main__":
    main()
