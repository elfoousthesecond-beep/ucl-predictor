import csv
import re
import requests
from bs4 import BeautifulSoup

def fetch_ratings():
    response = requests.get(
        "https://clubelo.com/",
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    ratings = {}

    for table in soup.find_all("table"):
        headers = [
            x.get_text(strip=True).lower()
            for x in table.find_all("th")
        ]

        if not all(x in headers for x in ["club", "elo", "golo"]):
            continue

        for row in table.find_all("tr"):
            cells = row.find_all("td")

            if len(cells) != 4:
                continue

            try:
                club = cells[0].get_text(" ", strip=True)
                club = re.sub(r"^\d+\s*", "", club)
                elo = float(cells[1].get_text(strip=True))
                golo = float(cells[3].get_text(strip=True))

                if club and elo > 0 and golo > 0:
                    ratings[club] = (elo, golo)

            except ValueError:
                continue

    if len(ratings) < 36:
        raise RuntimeError(
            "Could not extract enough ClubElo ratings."
        )

    with open("ratings.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Club", "Elo", "Golo"])

        for club, (elo, golo) in ratings.items():
            writer.writerow([club, elo, golo])

    print(f"Downloaded {len(ratings)} club ratings.")

if __name__ == "__main__":
    fetch_ratings()
