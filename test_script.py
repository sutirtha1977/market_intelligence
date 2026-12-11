
import json
import time
from pathlib import Path
from datetime import datetime

from curl_cffi import requests


# ============================================================
# CONFIGURATION
# ============================================================

BASE_URL = "https://www.nseindia.com"

MARKET_PAGE = (
    "https://www.nseindia.com/market-data/"
    "52-week-high-equity-market"
)

OUTPUT_DIR = Path("nse_output")

TIMEOUT = 30
MAX_RETRIES = 3


# ============================================================
# API ENDPOINTS
# ============================================================

ENDPOINTS = {

    "high": [
        (
            "https://www.nseindia.com/api/"
            "live-analysis-data-52weekhighstock"
        ),
        (
            "https://www1.nseindia.com/products/"
            "dynaContent/equities/equities/json/"
            "online52NewHigh.json"
        ),
    ],

    "low": [
        (
            "https://www.nseindia.com/api/"
            "live-analysis-data-52weeklowstock"
        ),
        (
            "https://www1.nseindia.com/products/"
            "dynaContent/equities/equities/json/"
            "online52NewLow.json"
        ),
    ],
}


# ============================================================
# HEADERS
# ============================================================

HEADERS = {
    "Accept": (
        "application/json, text/plain, */*"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
}


# ============================================================
# INITIALIZE NSE SESSION
# ============================================================

def initialize_session():

    print("\nInitializing NSE session...")

    session = requests.Session(
        impersonate="chrome"
    )

    session.headers.update(HEADERS)

    # --------------------------------------------------------
    # Homepage
    # --------------------------------------------------------

    response = session.get(
        BASE_URL,
        timeout=TIMEOUT
    )

    print(
        "Homepage status:",
        response.status_code
    )

    response.raise_for_status()

    # --------------------------------------------------------
    # Market data page
    # --------------------------------------------------------

    response = session.get(
        MARKET_PAGE,
        headers={
            "Referer": BASE_URL + "/"
        },
        timeout=TIMEOUT
    )

    print(
        "Market page status:",
        response.status_code
    )

    response.raise_for_status()

    # --------------------------------------------------------
    # Initialize legacy www1 host as well
    # --------------------------------------------------------

    try:

        legacy_response = session.get(
            "https://www1.nseindia.com/",
            timeout=TIMEOUT
        )

        print(
            "Legacy host status:",
            legacy_response.status_code
        )

    except Exception as e:

        print(
            "Legacy host initialization warning:",
            str(e)
        )

    print("NSE session initialized successfully.")

    return session


# ============================================================
# FETCH DATA WITH FALLBACK
# ============================================================

def fetch_data(session, level):

    endpoints = ENDPOINTS[level]

    errors = []

    for endpoint in endpoints:

        print(
            f"\nTrying {level.upper()} endpoint:"
        )

        print(endpoint)

        for attempt in range(1, MAX_RETRIES + 1):

            try:

                response = session.get(
                    endpoint,
                    headers={
                        "Referer": MARKET_PAGE,
                        "Accept": (
                            "application/json, "
                            "text/plain, */*"
                        ),
                        "X-Requested-With": "XMLHttpRequest",
                    },
                    timeout=TIMEOUT
                )

                print(
                    f"HTTP status: {response.status_code}"
                )

                # ------------------------------------------------
                # Endpoint not available: try fallback
                # ------------------------------------------------

                if response.status_code in (404, 410):

                    errors.append(
                        f"{endpoint}: HTTP {response.status_code}"
                    )

                    break

                # ------------------------------------------------
                # Retry temporary server/rate-limit errors
                # ------------------------------------------------

                if response.status_code == 429 or response.status_code >= 500:

                    errors.append(
                        f"{endpoint}: HTTP {response.status_code}"
                    )

                    if attempt < MAX_RETRIES:

                        wait = attempt * 3

                        print(
                            f"Retrying in {wait} seconds..."
                        )

                        time.sleep(wait)

                        continue

                    break

                response.raise_for_status()

                # ------------------------------------------------
                # Validate JSON
                # ------------------------------------------------

                try:

                    payload = response.json()

                except ValueError:

                    raise ValueError(
                        "NSE returned invalid JSON. "
                        f"Response: {response.text[:500]}"
                    )

                if payload is None:

                    raise ValueError(
                        "NSE returned an empty JSON response."
                    )

                print(
                    f"{level.upper()} data fetched successfully."
                )

                print(
                    "Source:",
                    endpoint
                )

                return payload, endpoint

            except Exception as e:

                errors.append(
                    f"{endpoint}: {str(e)}"
                )

                print(
                    f"Attempt {attempt} failed: {e}"
                )

                break

    raise RuntimeError(
        f"\nUnable to fetch 52-week {level.upper()}.\n"
        + "\n".join(errors)
    )


# ============================================================
# EXTRACT ROWS FOR DIAGNOSTICS
# ============================================================

def extract_rows(payload):

    if isinstance(payload, list):

        return payload

    if isinstance(payload, dict):

        for key in (
            "data",
            "records",
            "rows",
            "Data",
        ):

            value = payload.get(key)

            if isinstance(value, list):

                return value

        # Search nested response groups
        for value in payload.values():

            if isinstance(value, dict):

                rows = extract_rows(value)

                if rows:
                    return rows

    return []


# ============================================================
# PRINT RESPONSE SUMMARY
# ============================================================

def print_summary(level, payload):

    print("\n" + "=" * 60)

    print(f"52 WEEK {level.upper()} SUMMARY")

    print("=" * 60)

    rows = extract_rows(payload)

    print("Records:", len(rows))

    if isinstance(payload, dict):

        print(
            "Response keys:",
            list(payload.keys())
        )

    if rows:

        print("\nFirst record:")

        print(
            json.dumps(
                rows[0],
                indent=4,
                ensure_ascii=False
            )
        )

    else:

        print("\nRaw response preview:")

        print(
            json.dumps(
                payload,
                indent=2,
                ensure_ascii=False
            )[:3000]
        )


# ============================================================
# SAVE JSON
# ============================================================

def save_results(results):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    output_file = (
        OUTPUT_DIR /
        f"nse_52_week_high_low_{timestamp}.json"
    )

    with open(
        output_file,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            results,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(
        "\nJSON saved:",
        output_file.resolve()
    )


# ============================================================
# MAIN
# ============================================================

def get_52_week_data():

    session = initialize_session()

    results = {}

    errors = {}

    for level in ("high", "low"):

        print(
            "\nFetching 52-week "
            f"{level.upper()}..."
        )

        try:

            payload, source = fetch_data(
                session,
                level
            )

            results[level] = {
                "source": source,
                "data": payload,
            }

            print_summary(
                level,
                payload
            )

        except Exception as e:

            errors[level] = str(e)

            print(
                f"\nFAILED: 52-week {level.upper()}"
            )

            print(e)

        time.sleep(2)

    # --------------------------------------------------------
    # Save successful responses
    # --------------------------------------------------------

    if results:

        save_results(results)

    # --------------------------------------------------------
    # Final status
    # --------------------------------------------------------

    print("\n" + "=" * 60)

    print("FINAL STATUS")

    print("=" * 60)

    for level in ("high", "low"):

        if level in results:

            print(
                f"{level.upper()}: SUCCESS"
            )

        else:

            print(
                f"{level.upper()}: FAILED"
            )

    if errors:

        print("\nErrors:")

        for level, error in errors.items():

            print(
                f"{level.upper()}: {error}"
            )

    return results


# ============================================================
# EXECUTION
# ============================================================

if __name__ == "__main__":

    data = get_52_week_data()
