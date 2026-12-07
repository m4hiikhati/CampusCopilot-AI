
import requests
from bs4 import BeautifulSoup
import json
import time
from pathlib import Path
from datetime import datetime, timezone
from urllib.robotparser import RobotFileParser

BASE_URL = "https://kjsit.somaiya.edu.in"
USER_AGENT = "CampusCopilotAI"

PAGES = [
    ("library_services", "Library Services",
     "Library", "/en/library/services"),

    ("library_facilities", "Library Facilities",
     "Library", "/en/library/facilities/"),

    ("academic_process", "Academic Process",
     "Academics", "/en/academic-process/"),

    ("examination", "Examination Overview",
     "Examination", "/en/examination-overview/"),

    ("handbook", "Institute Handbooks",
     "Policies", "/en/handbook/"),

    ("teaching_learning", "Teaching Learning Processes",
     "Academics", "/en/teaching-learning-processes/"),

    ("faq", "Frequently Asked Questions",
     "FAQ", "/en/faq/")
]

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATA_DIR.mkdir(exist_ok=True)

HEADERS = {"User-Agent": USER_AGENT}

# Read crawling instructions
response = requests.get(
    BASE_URL + "/robots.txt",
    headers=HEADERS,
    timeout=30,
    allow_redirects=False
)

if response.status_code != 200:
    raise RuntimeError("Unable to verify robots.txt")

robots = RobotFileParser()
robots.parse(response.text.splitlines())


# Clean extracted content
def clean_text(text):
    lines = []

    for line in text.splitlines():
        line = " ".join(line.split())

        if not line or line in ["//", "/"]:
            continue

        if lines and line == lines[-1]:
            continue

        lines.append(line)

    return "\n".join(lines)


# Scrape an individual page
def scrape_page(filename, title, category, path):

    url = BASE_URL + path

    if not robots.can_fetch(USER_AGENT, url):
        raise PermissionError("Blocked by robots.txt")

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30,
        allow_redirects=False
    )

    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}")

    soup = BeautifulSoup(response.text, "html.parser")

    for tag in soup([
        "script", "style", "nav", "footer",
        "header", "iframe", "noscript"
    ]):
        tag.decompose()

    main = soup.find("main") or soup.body or soup

    text = clean_text(
        main.get_text(separator="\n", strip=True)
    )

    if len(text) < 100:
        raise ValueError("Insufficient content")

    document = {
        "title": title,
        "category": category,
        "source": url,
        "retrieved_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "content": text
    }

    output = DATA_DIR / f"{filename}.json"

    with output.open("w", encoding="utf-8") as file:
        json.dump(
            document,
            file,
            indent=4,
            ensure_ascii=False
        )

    return len(text)


# Run all pages
def main():

    successful = 0
    failed = 0
    total_characters = 0

    for page in PAGES:

        try:
            count = scrape_page(*page)

            successful += 1
            total_characters += count

            print(f"[SUCCESS] {page[1]}: {count} characters")

        except Exception as error:

            failed += 1

            print(f"[FAILED] {page[1]}: {error}")

        finally:
            time.sleep(3)

    print("\n--- SCRAPING REPORT ---")
    print("Successful:", successful)
    print("Failed:", failed)
    print("Total characters:", total_characters)


if __name__ == "__main__":
    main()

