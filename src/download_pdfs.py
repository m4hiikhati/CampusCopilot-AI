
import requests
from pathlib import Path
import time

PDF_DIR = Path(__file__).resolve().parents[1] / "data" / "pdfs"
PDF_DIR.mkdir(parents=True, exist_ok=True)

BASE = (
    "https://kjsit-files.somaiya.edu.in/"
    "About/Institute%2BHandbook/Handbook%2B2022/"
)

FILES = {
    "academic_process.pdf":
        "03%2BAcademic%2BProcesses.pdf",

    "examination_policy.pdf":
        "06%2BExamination%2B%2BPolicy.pdf",

    "library_policy.pdf":
        "07%2BHandbook%2BLibrary%2BManual%2BApril%2B2022.pdf",

    "placement_policy.pdf":
        "08%2BHandbook%2BTraining%2Band%2BPlacement.pdf",

    "student_welfare.pdf":
        "09%2BStudent%2BWelfare%2Bpolicies.pdf"
}

successful = 0

for filename, link in FILES.items():

    try:
        response = requests.get(
            BASE + link,
            timeout=60
        )

        response.raise_for_status()

        if not response.content.startswith(b"%PDF-"):
            raise ValueError("Response is not a valid PDF download")

        path = PDF_DIR / filename
        path.write_bytes(response.content)

        successful += 1

        print(f"[SUCCESS] {filename}")
        print(f"Size: {len(response.content) / 1024:.2f} KB")

    except Exception as error:
        print(f"[FAILED] {filename}: {error}")

    time.sleep(3)

print(f"\nDownloaded: {successful}/{len(FILES)}")
print("Location:", PDF_DIR)

