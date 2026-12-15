import csv
import re
from playwright.sync_api import sync_playwright

def fetch_ratings():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://clubelo.com/", timeout=60000)
        page.get_by_text("Rankings", exact=True).first.click()

        page.wait_for_function(
            "document.querySelectorAll('#eloTable tbody tr').length >= 50",
            timeout=60000
        )

        rows = page.locator("#eloTable tbody tr")
        ratings = {}

        for row in rows.all():
            cells = row.locator("td").all_inner_texts()

            if len(cells) < 4:
                continue

            try:
                club = re.sub(r"^\s*\d+\s*", "", cells[0]).strip()
                elo = float(cells[1].strip())
                golo = float(cells[3].strip())
                if club and elo > 0 and golo > 0:
                    ratings.setdefault(club, (elo, golo))
            except ValueError:
                continue

        browser.close()

    if len(ratings) < 36:
        raise RuntimeError("Not enough valid ratings")

    with open("ratings.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Club", "Elo", "Golo"])

        for club, (elo, golo) in ratings.items():
            writer.writerow([club, elo, golo])

    print(f"Downloaded {len(ratings)} club ratings")

if __name__ == "__main__":
    fetch_ratings()
