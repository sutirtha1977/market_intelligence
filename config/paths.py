# config/paths.py

from pathlib import Path

# ---------------- BASE Directory ----------------
BASE_DIR: Path = Path(__file__).parent.parent

# ---------------- Directories ----------------
DATA_DIR: Path = BASE_DIR / "data"

# ---------------- NSE Holiday Lists ----------------
NSE_HOLIDAYS: Path = DATA_DIR / "nse_holiday_lists.csv"
SYMBOLS_MASTER: Path = DATA_DIR / "symbols_master.xlsx"

# ---------------- NSE Security Bhavdata ----------------
NSE_SEC_BHAVDATA_DIR: Path = DATA_DIR / "nse_sec_bhavdata"

# ---------------- Scanner Directories ----------------
SCANNER_DIR: Path = DATA_DIR / "scanner_results"

# ---------------- Logging ----------------
LOGS_DIR: Path = BASE_DIR / "logs"
LOG_FILE: Path = LOGS_DIR / "app.log"

# ---------------- Helper Function ----------------
def ensure_folder(path: Path) -> None:
    """Ensure the folder exists."""
    path.mkdir(parents=True, exist_ok=True)

# ---------------- Ensure folder exists ----------------
FOLDERS_TO_ENSURE = [
    # Base
    DATA_DIR,

    # NSE
    NSE_SEC_BHAVDATA_DIR,

    # Scanner
    SCANNER_DIR,
]

for folder in FOLDERS_TO_ENSURE:
    ensure_folder(folder)
