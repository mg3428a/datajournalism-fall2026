# /// script
# requires-python = ">=3.10"
# ///

"""Create three Datawrapper charts from the bill category CSV."""

import csv
import io
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


# Keep all chart categories in the same order, including categories with zero.
STATUS_ORDER = [
    "New",
    "Under Council Review",
    "Enacted",
    "Under Congressional Review",
    "Official Law",
]
CATEGORIES = ["Housing", "Education", "Business"]
API_ROOT = "https://api.datawrapper.de/v3"
CHART_TEXT = {
    "Housing": {
        "title": "Most D.C. housing bills are still waiting in Council review",
        "description": (
            "Number of D.C. Council bills that match housing keywords, by legislative status. "
            "Of the 90 housing bills shown, 68 are under Council review and 20 are official law."
        ),
    },
    "Education": {
        "title": "Only 17 education bills have become law, while 40 are still under review",
        "description": (
            "Number of D.C. Council bills that match education keywords, by legislative status. "
            "Of the 59 education bills shown, 40 are under Council review and 17 are official law."
        ),
    },
    "Business": {
        "title": "Business has the most bills of the three topics, and most are still in review",
        "description": (
            "Number of D.C. Council bills that match business keywords, by legislative status. "
            "Of the 123 business bills shown, 90 are under Council review and 29 are official law."
        ),
    },
}
BYLINE = "Megan Greaves"
SOURCE_NAME = "D.C. Council"
SOURCE_URL = "https://dccouncil.gov"
NOTE = (
    "A bill can match more than one topic, so the same bill may appear in more than one chart. "
    "Topics are assigned by keywords. Withdrawn bills are not shown."
)


def api_request(token, method, endpoint, body=None, content_type="application/json"):
    """Send one request to Datawrapper and return its response, if any."""
    data = body.encode("utf-8") if isinstance(body, str) else body
    headers = {"Authorization": f"Bearer {token}"}
    if data is not None:
        headers["Content-Type"] = content_type
    request = Request(f"{API_ROOT}{endpoint}", data=data, headers=headers, method=method)
    with urlopen(request, timeout=30) as response:
        result = response.read()
    return json.loads(result.decode("utf-8")) if result else None


def count_bills(csv_path):
    """Count true category values for each included status."""
    counts = {category: {status: 0 for status in STATUS_ORDER} for category in CATEGORIES}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            status = (row.get("Status") or "").strip()
            # Ignore Withdrawn and any status outside the requested list.
            if status not in STATUS_ORDER:
                continue
            for category in CATEGORIES:
                if (row.get(category) or "").strip().lower() == "true":
                    counts[category][status] += 1
    return counts


def make_chart(token, category, status_counts):
    """Create a fresh chart and upload its five status totals."""
    text = CHART_TEXT[category]
    chart = api_request(
        token,
        "POST",
        "/charts",
        json.dumps({"title": text["title"], "type": "d3-bars"}),
    )
    chart_id = chart["id"]

    # Make a small CSV table in memory for Datawrapper to display.
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(["Status", "Number of Bills"])
    for status in STATUS_ORDER:
        writer.writerow([status, status_counts[status]])
    api_request(
        token,
        "PUT",
        f"/charts/{chart_id}/data",
        table.getvalue(),
        content_type="text/csv",
    )

    # Set the description, source, byline, and note through the API.
    # Bars are horizontal by default; these settings keep the requested order
    # and show values while making the five bars easier to distinguish.
    api_request(
        token,
        "PATCH",
        f"/charts/{chart_id}",
        json.dumps(
            {
                "metadata": {
                    "describe": {
                        "intro": text["description"],
                        "byline": BYLINE,
                        "source-name": SOURCE_NAME,
                        "source-url": SOURCE_URL,
                    },
                    "annotate": {"notes": NOTE},
                    "visualize": {
                        "sort-bars": False,
                        "category-order": STATUS_ORDER,
                        "show-value-labels": True,
                        "thick": True,
                    },
                }
            }
        ),
    )
    return chart_id


def main():
    # Find the CSV beside this script, wherever the folder is located.
    csv_path = Path(__file__).resolve().parent / "bill_categories_sample.csv"
    if not csv_path.is_file():
        print(f"Could not find the CSV file: {csv_path.name}", file=sys.stderr)
        return 1

    # input() shows the typed key; it is used in memory and never saved.
    token = input("Enter your Datawrapper API key: ").strip()
    if not token:
        print("No API key was entered.", file=sys.stderr)
        return 1

    print(f"Reading bill counts from {csv_path.name}...")
    counts = count_bills(csv_path)

    try:
        for category in CATEGORIES:
            print(f"\nCreating the {category} chart...")
            for status in STATUS_ORDER:
                print(f"  {status}: {counts[category][status]}")
            chart_id = make_chart(token, category, counts[category])
            print(f"Created draft chart {chart_id}.")
    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        print(f"Datawrapper returned HTTP {error.code}: {details}", file=sys.stderr)
        return 1
    except URLError as error:
        print(f"Could not connect to Datawrapper: {error.reason}", file=sys.stderr)
        return 1
    except (KeyError, json.JSONDecodeError) as error:
        print(f"Datawrapper returned an unexpected response: {error}", file=sys.stderr)
        return 1

    print("\nAll three charts were created as drafts in Datawrapper with the requested text and design settings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
