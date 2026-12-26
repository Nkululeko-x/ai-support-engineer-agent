"""Read a pip-audit JSON report and fail when a person needs to act.

Known vulnerabilities that were reviewed are listed below. They still fail the
check once a fixed version is available.
"""

import json
import sys

# Reviewed on 26 December 2026: no fixed version, and the app does not use the
# affected parts. Review an entry again if the app starts to use them.
REVIEWED = {
    "chromadb": {
        # ChromaDB's web server. The app opens a local database instead.
        "CVE-2026-45829", "CVE-2026-45830", "CVE-2026-45831", "CVE-2026-45833",
    },
    "orjson": {
        # Used only by ChromaDB's web client and server, and a PyTorch profiler.
        "CVE-2026-111182", "CVE-2026-111186", "CVE-2026-111189", "CVE-2026-120506",
    },
    "pillow": {
        # ImageMath calculations. The app does not process images.
        "CVE-2026-137940",
    },
}


def find_problems(report):
    """Return one line for each vulnerability that needs attention."""

    problems = set()

    for package in report["dependencies"]:
        name = package["name"]

        if "skip_reason" in package:
            problems.add(f"{name} was not checked: {package['skip_reason']}")

        for item in package.get("vulns", []):
            ids = {item["id"], *item["aliases"]}
            fixes = ", ".join(item["fix_versions"])

            if fixes:
                problems.add(f"{name}: {item['id']} is fixed in {fixes}")
            elif not ids & REVIEWED.get(name, set()):
                problems.add(f"{name}: {item['id']} is new and has no fix yet")

    return sorted(problems)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as file:
        report = json.load(file)

    problems = find_problems(report)
    print(f"Checked {len(report['dependencies'])} packages.")
    print("\n".join(problems) or "Nothing new needs attention.")
    sys.exit(bool(problems) or not report["dependencies"])
