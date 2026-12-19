#!/usr/bin/env python3
"""Auto-update Open Salaried & Fully Funded PhD Positions README from live PhD Find trackers.

Zero third-party dependencies (Python 3.10+ stdlib only).
Intended to run daily via GitHub Actions (.github/workflows/daily-update.yml).
"""
from __future__ import annotations

from datetime import datetime, timezone
import html as html_lib
from pathlib import Path
import re
import urllib.request

BASE = "https://www.phdfind.com"
UA = "Open-Salaried-PhDs-Feed/1.0 (+https://www.phdfind.com)"

TRACKERS = [
    (
        "europe-salaried-phd-live-salaries",
        "European Salaried PhD Positions (Employment Contracts)",
        "Live gross salary ranges across European universities and research institutes (no tuition fees, full employment benefits).",
        12,
    ),
    (
        "nordic-salaried-phd-positions",
        "Nordic Salaried PhDs (Norway, Sweden, Finland & Denmark)",
        "Tuition-free salaried doctoral contracts with statutory pension, healthcare, and paid leave.",
        10,
    ),
    (
        "germany-switzerland-austria-phd-salaries",
        "DACH Salaried PhDs (Germany TV-L E13, Switzerland ETH/EPFL & Austria 14-Month Pay)",
        "Open salaried positions across German, Swiss, and Austrian universities and institutes.",
        10,
    ),
    (
        "msca-doctoral-networks-open-phds",
        "EU MSCA Doctoral Networks (Open to All Nationalities)",
        "Horizon Europe Marie Sklodowska-Curie Actions salaried PhD contracts with international mobility allowance.",
        10,
    ),
    (
        "uk-international-tuition-covered-open-phds",
        "UK PhDs with International Tuition Waivers / Overseas Coverage",
        "Open UK studentships explicitly covering overseas tuition fees or verified zero-gap waivers.",
        10,
    ),
    (
        "asia-pacific-fully-funded-phds",
        "Asia-Pacific Fully Funded PhDs (Australia, Singapore, Malaysia & New Zealand)",
        "English-taught funded PhDs with tax-free stipends and international tuition fee offsets.",
        10,
    ),
    (
        "rolling-fully-funded-phd-openings",
        "Rolling & Open-Until-Filled Funded PhDs (Apply Year-Round)",
        "Active salaried and fully funded doctoral openings accepting rolling applications.",
        10,
    ),
]


def fetch_html(url: str) -> str:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with opener.open(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", "", raw)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def escape_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def fix_currency_display(badge: str, host: str, funding: str) -> str:
    if badge.startswith("USD ") and ("Australia" in host or "A$" in funding or "AUD" in funding):
        return "AUD " + badge[4:]
    if badge.startswith("USD ") and ("Singapore" in host or "S$" in funding or "SGD" in funding):
        return "SGD " + badge[4:]
    return badge


def parse_tracker(slug: str, limit: int) -> dict:
    url = f"{BASE}/en/guides/{slug}"
    doc = fetch_html(url)

    total_m = re.search(r'<div class="deadline-results">.*?<strong>(\d+)</strong>', doc, re.S)
    total = int(total_m.group(1)) if total_m else 0

    benchmark_rows: list[list[str]] = []
    tbody_m = re.search(r'id="live-country-benchmark".*?<tbody>(.*?)</tbody>', doc, re.S)
    if tbody_m:
        for tr in re.findall(r"<tr>(.*?)</tr>", tbody_m.group(1), re.S):
            cells = [clean_text(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
            if len(cells) >= 4:
                country, open_cnt, with_pay, pay_range = cells[:4]
                if country == "Australia" and pay_range.startswith("USD "):
                    pay_range = "AUD " + pay_range[4:]
                if country == "Singapore" and pay_range.startswith("USD "):
                    pay_range = "SGD " + pay_range[4:]
                benchmark_rows.append([country, open_cnt, with_pay, pay_range])

    records = []
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for li in re.findall(r'<li class="deadline-record">(.*?)</li>', doc, re.S):
        badge_m = re.search(r'<div class="deadline-date">.*?<strong>(.*?)</strong>', li, re.S)
        dl_m = re.search(r'<div class="deadline-date">.*?<span>(.*?)</span>', li, re.S)
        host_m = re.search(r'<p class="deadline-host">(.*?)</p>', li, re.S)
        title_m = re.search(r'<h3><a href="([^"]+)"[^>]*>(.*?)</a></h3>', li, re.S)
        fund_m = re.search(r'<p class="deadline-funding">(.*?)</p>', li, re.S)
        if not title_m:
            continue
        deadline = clean_text(dl_m.group(1)) if dl_m else "Check notice"
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline) and deadline < today_str:
            continue
        host = clean_text(host_m.group(1)) if host_m else ""
        funding = clean_text(fund_m.group(1)) if fund_m else ""
        badge = fix_currency_display(clean_text(badge_m.group(1)) if badge_m else "", host, funding)
        records.append(
            {
                "title": clean_text(title_m.group(2)),
                "url": BASE + title_m.group(1) + "?utm_source=github&utm_medium=open_phds_repo",
                "host": host,
                "pay": badge or "Funded",
                "deadline": deadline,
                "has_report": "#research-report" in li,
            }
        )
        if len(records) >= limit:
            break

    return {
        "slug": slug,
        "url": url + "?utm_source=github&utm_medium=open_phds_repo",
        "total": total,
        "benchmark_rows": benchmark_rows,
        "records": records,
    }


def render_readme() -> str:
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parsed = [(title, desc, parse_tracker(slug, limit)) for slug, title, desc, limit in TRACKERS]

    lines = [
        "# Open Salaried & Fully Funded PhD Positions (Auto-Updated Daily)",
        "",
        f"> **Last updated:** `{now_utc}` · Powered by [PhD Find](https://www.phdfind.com/en/?utm_source=github&utm_medium=open_phds_repo) (1,600+ verified open PhDs · 1,360+ bilingual Deep Research Reports · [Free CV-to-PhD Matching](https://www.phdfind.com/en/register?from=%2Fprofile%3Ftab%3Dmatching&utm_source=github&utm_medium=open_phds_repo))",
        "",
        "A daily-updated, verified directory of **salaried PhD employment contracts** and **fully funded international doctoral openings** across Europe, the UK, and Asia-Pacific.",
        "",
        "Every listing links directly to an evidence-backed **Deep Research Report** (PI & lab profile, verified funding terms, eligibility checks, and official recruitment portal).",
        "",
        "## Live Tracker Index",
        "",
        "| Category | Live Open Count | Full Filterable Tracker |",
        "|---|---:|---|",
    ]

    for title, _desc, data in parsed:
        lines.append(f"| {escape_md(title)} | **{data['total']}** | [Browse all {data['total']} openings]({data['url']}) |")

    lines.extend(
        [
            "",
            "### Free Tools for PhD Applicants",
            "- **Free AI CV-to-PhD Matcher**: Upload your CV PDF to rank matching open vacancies across all countries → [Match My CV Free](https://www.phdfind.com/en/register?from=%2Fprofile%3Ftab%3Dmatching&utm_source=github&utm_medium=open_phds_repo)",
            "- **Next 30 Days Funded PhD Deadline Calendar**: Live countdown of closing European, UK & APAC funded PhDs → [Open 30-Day Deadline Calendar](https://www.phdfind.com/en/guides/phd-deadlines-next-30-days?utm_source=github&utm_medium=open_repo)",
            "- **Exportable Application Tracker (CSV)**: Save shortlisted vacancies and export a structured CSV spreadsheet with deadlines & official URLs.",
            "- **Branded Deep Research Report PDFs**: Download offline supervisor/lab dossiers for any listed project.",
            "",
            "## Winter 2026/27 Post-Tax Stipend vs. Campus-City 1BR Rent Benchmark",
            "",
            "[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25422220.svg)](https://doi.org/10.5281/zenodo.25422220)",
            "",
            "![What European & UK Funded PhDs Actually Leave You With After Tax & Rent (2026/27)](benchmarks/europe-phd-net-stipend-vs-rent-2027-oc.png)",
            "",
            "- **Citeable Zenodo Dataset (CC-BY-4.0)**: [https://zenodo.org/records/25422220](https://zenodo.org/records/25422220) (DOI: `10.5281/zenodo.25422220`, Concept DOI: `10.5281/zenodo.25422219`)",
            "- Raw normalized benchmark dataset (`12x`, Dutch `13.96x` CAO-NU, Austrian `14x` KV & UK waiver notes): [`benchmarks/europe_uk_funded_phd_benchmark_winter_2026_2027.csv`](benchmarks/europe_uk_funded_phd_benchmark_winter_2026_2027.csv)",
            "",
            "## January 2027 Deadline Survival Handbooks (72 Verified Zero-Gap & Salaried PhDs — Clickable PDFs)",
            "",
            "Direct self-serve downloads (each volume contains 24 mutually deduplicated, verified open doctoral positions closing around January 2027, with clickable links to bilingual Deep Research Reports and official portals; UK `Home-only` tuition traps stripped out):",
            "",
            "- **Vol. 1 — AI, Quantum, Chips, Photonics & Robotics**: [Download PDF (`PhDFind-2027-01-Vol1-AI-Chip-Robotics.pdf`)](https://github.com/YiBeiCode/open-salaried-phds/raw/main/handbooks/PhDFind-2027-01-Vol1-AI-Chip-Robotics.pdf)",
            "- **Vol. 2 — Remote Sensing, Energy Storage, Ecology & Urban Social Science**: [Download PDF (`PhDFind-2027-01-Vol2-Eco-Energy-Urban.pdf`)](https://github.com/YiBeiCode/open-salaried-phds/raw/main/handbooks/PhDFind-2027-01-Vol2-Eco-Energy-Urban.pdf)",
            "- **Vol. 3 — UK Verified International Tuition-Covered Red List (Zero £20k Fee Gap)**: [Download PDF (`PhDFind-2027-01-Vol3-UK-Zero-Tuition-Gap.pdf`)](https://github.com/YiBeiCode/open-salaried-phds/raw/main/handbooks/PhDFind-2027-01-Vol3-UK-Zero-Tuition-Gap.pdf)",
            "",
        ]
    )

    # Live European Gross Salary Benchmark Table (from Europe Salaried tracker)
    eu_data = parsed[0][2]
    if eu_data["benchmark_rows"]:
        lines.extend(
            [
                "## Live European PhD Gross Salary Benchmarks (Advertised Open Positions)",
                "",
                "| Country | Open Salaried PhDs | With Disclosed Pay | Advertised Gross Pay Range |",
                "|---|---:|---:|---|",
            ]
        )
        for country, open_cnt, with_pay, pay_range in eu_data["benchmark_rows"][:14]:
            if pay_range == "—":
                continue
            lines.append(
                f"| {escape_md(country)} | {escape_md(open_cnt)} | {escape_md(with_pay)} | {escape_md(pay_range)} |"
            )
        lines.append("")

    for title, desc, data in parsed:
        lines.extend(
            [
                f"## {title}",
                "",
                f"{desc} — **[View all {data['total']} live openings →]({data['url']})**",
                "",
                "| Project | Institution & Country | Pay / Funding | Deadline |",
                "|---|---|---|---|",
            ]
        )
        for rec in data["records"]:
            badge = " 📄" if rec["has_report"] else ""
            lines.append(
                f"| [{escape_md(rec['title'])}]({rec['url']}){badge} | {escape_md(rec['host'])} | {escape_md(rec['pay'])} | `{escape_md(rec['deadline'])}` |"
            )
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "### Data & Methodology",
            "- Vacancies are sourced directly from university HR portals, EURAXESS, AcademicTransfer, Jobbnorge, and doctoral training partnerships via [PhD Find](https://www.phdfind.com/en/about?utm_source=github&utm_medium=open_phds_repo).",
            "- Expired fixed deadlines are automatically excluded on each daily run.",
            "- Star this repository to track daily openings, or check the [30-Day PhD Deadline Calendar](https://www.phdfind.com/en/guides/phd-deadlines-next-30-days?utm_source=github&utm_medium=open_phds_repo).",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    readme_path = repo_root / "README.md"
    content = render_readme()
    readme_path.write_text(content, encoding="utf-8")
    print(f"Updated {readme_path} ({len(content)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
