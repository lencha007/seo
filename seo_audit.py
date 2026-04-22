#!/usr/bin/env python3
"""
DataForSEO On-Page SEO Audit for belenka.com
Usage: python3 seo_audit.py [--target belenka.com] [--pages 100]
"""

import base64
import json
import sys
import time
import argparse
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

LOGIN = "chytilova@belenka.com"
PASSWORD = "df7091ba58c4794c"
BASE_URL = "https://api.dataforseo.com/v3"

CREDENTIALS = base64.b64encode(f"{LOGIN}:{PASSWORD}".encode()).decode()
HEADERS = {
    "Authorization": f"Basic {CREDENTIALS}",
    "Content-Type": "application/json",
}


def api_request(method: str, path: str, payload=None) -> dict:
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode() if payload else None
    req = Request(url, data=data, headers=HEADERS, method=method)
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except HTTPError as e:
        body = e.read().decode()
        raise RuntimeError(f"HTTP {e.code} from {path}: {body[:400]}")
    except URLError as e:
        raise RuntimeError(f"Network error reaching {path}: {e.reason}")


def create_audit_task(target: str, max_crawl_pages: int) -> str:
    print(f"[*] Creating on-page audit task for: {target}")
    payload = [
        {
            "target": target,
            "max_crawl_pages": max_crawl_pages,
            "load_resources": True,
            "enable_javascript": False,
            "enable_browser_rendering": False,
            "check_spell": False,
            "calculate_keyword_density": True,
            "checks_threshold": {
                "title_length": {"critical": 70, "warning": 60},
                "description_length": {"critical": 160, "warning": 130},
            },
        }
    ]
    result = api_request("POST", "/on_page/task_post", payload)
    task = result["tasks"][0]
    if task["status_code"] not in (20100, 20101):
        raise RuntimeError(f"Task creation failed: {task['status_message']}")
    task_id = task["id"]
    print(f"[+] Task created: {task_id}")
    return task_id


def wait_for_task(task_id: str, poll_interval: int = 15, timeout: int = 600) -> None:
    print(f"[*] Waiting for crawl to finish (polling every {poll_interval}s)...")
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = api_request("GET", "/on_page/tasks_ready")
        ready_ids = [t["id"] for t in (result.get("tasks") or [{}])[0].get("result") or []]
        if task_id in ready_ids:
            print("[+] Crawl complete.")
            return
        remaining = int(deadline - time.time())
        print(f"    Not ready yet — {remaining}s remaining...")
        time.sleep(poll_interval)
    raise RuntimeError("Timed out waiting for audit task to complete.")


def get_summary(task_id: str) -> dict:
    result = api_request("GET", f"/on_page/summary/{task_id}")
    return (result.get("tasks") or [{}])[0].get("result") or [{}]


def get_pages(task_id: str, limit: int = 100) -> list:
    payload = [{"id": task_id, "limit": limit, "offset": 0}]
    result = api_request("POST", "/on_page/pages", payload)
    return ((result.get("tasks") or [{}])[0].get("result") or [{}])[0].get("items") or []


def get_resources(task_id: str, limit: int = 100) -> list:
    payload = [{"id": task_id, "limit": limit, "offset": 0}]
    result = api_request("POST", "/on_page/resources", payload)
    return ((result.get("tasks") or [{}])[0].get("result") or [{}])[0].get("items") or []


def get_duplicate_content(task_id: str) -> list:
    payload = [{"id": task_id, "limit": 50, "offset": 0}]
    try:
        result = api_request("POST", "/on_page/duplicate_content", payload)
        return ((result.get("tasks") or [{}])[0].get("result") or [{}])[0].get("items") or []
    except RuntimeError:
        return []


def get_links(task_id: str) -> list:
    payload = [{"id": task_id, "limit": 100, "offset": 0}]
    try:
        result = api_request("POST", "/on_page/links", payload)
        return ((result.get("tasks") or [{}])[0].get("result") or [{}])[0].get("items") or []
    except RuntimeError:
        return []


def severity_icon(level: str) -> str:
    return {"critical": "CRITICAL", "warning": "WARNING", "info": "INFO"}.get(level, level.upper())


def print_section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f"  {title}")
    print(f"{'=' * 70}")


def render_report(target: str, summary: list, pages: list, resources: list, duplicates: list) -> None:
    print_section(f"SEO AUDIT REPORT — {target.upper()}")
    print(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # ---- SUMMARY ----
    if summary:
        s = summary[0]
        crawl = s.get("crawl_progress", "n/a")
        crawl_status = s.get("crawl_status", {})
        checks = s.get("checks", {})
        domain_info = s.get("domain_info", {})

        print_section("1. CRAWL OVERVIEW")
        print(f"  Pages crawled    : {crawl_status.get('pages_crawled', 'n/a')}")
        print(f"  Pages in queue   : {crawl_status.get('pages_in_queue', 'n/a')}")
        print(f"  Crawl progress   : {crawl}")
        print(f"  Internal links   : {domain_info.get('total_pages', 'n/a')}")
        print(f"  Page speed (avg) : {domain_info.get('page_timing', {}).get('avg_time_to_interactive', 'n/a')} ms")

        print_section("2. ON-PAGE CHECKS SUMMARY")
        issue_groups = {
            "Critical Issues": [],
            "Warnings": [],
            "Notices": [],
        }
        for check_name, check_data in (checks or {}).items():
            if not isinstance(check_data, dict):
                continue
            count = check_data.get("count", 0)
            if count == 0:
                continue
            level = check_data.get("level", "info")
            label = f"  [{severity_icon(level)}] {check_name.replace('_', ' ').title()}: {count} page(s)"
            if level == "critical":
                issue_groups["Critical Issues"].append(label)
            elif level == "warning":
                issue_groups["Warnings"].append(label)
            else:
                issue_groups["Notices"].append(label)

        for group, items in issue_groups.items():
            if items:
                print(f"\n  -- {group} --")
                for item in items:
                    print(item)

    # ---- PER-PAGE ISSUES ----
    if pages:
        print_section("3. PER-PAGE SEO ISSUES (top 50)")
        pages_with_issues = [p for p in pages if p.get("checks")]
        if not pages_with_issues:
            print("  No per-page issues found.")
        for page in pages_with_issues[:50]:
            url = page.get("url", "unknown")
            status = page.get("status_code", "?")
            checks = page.get("checks", {})
            critical = [k for k, v in checks.items() if isinstance(v, bool) and v and "critical" in k.lower()]
            all_issues = [k.replace("_", " ") for k, v in checks.items() if v is True]
            if not all_issues:
                continue
            print(f"\n  URL: {url}  (HTTP {status})")
            for issue in all_issues[:10]:
                print(f"    - {issue}")

    # ---- HTTP ERRORS ----
    error_pages = [p for p in pages if p.get("status_code", 200) >= 400]
    if error_pages:
        print_section("4. HTTP ERROR PAGES")
        for p in error_pages[:30]:
            print(f"  [{p.get('status_code')}] {p.get('url')}")

    # ---- RESOURCE ISSUES ----
    broken_resources = [r for r in resources if r.get("status_code", 200) >= 400]
    if broken_resources:
        print_section("5. BROKEN RESOURCES")
        for r in broken_resources[:30]:
            print(f"  [{r.get('status_code')}] {r.get('url')}  (type: {r.get('resource_type', '?')})")

    # ---- DUPLICATE CONTENT ----
    if duplicates:
        print_section("6. DUPLICATE CONTENT")
        for d in duplicates[:20]:
            print(f"  {d.get('url')}  <->  {d.get('duplicate_url')}")
            print(f"    Similarity: {d.get('similarity', 'n/a')}")

    print_section("AUDIT COMPLETE")


def save_json(target: str, summary: list, pages: list, resources: list, duplicates: list) -> str:
    filename = f"audit_{target.replace('.', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(filename, "w") as f:
        json.dump({"summary": summary, "pages": pages, "resources": resources, "duplicates": duplicates}, f, indent=2)
    return filename


def main():
    parser = argparse.ArgumentParser(description="DataForSEO on-page SEO audit")
    parser.add_argument("--target", default="belenka.com", help="Domain to audit")
    parser.add_argument("--pages", type=int, default=100, help="Max pages to crawl")
    parser.add_argument("--json", action="store_true", help="Save raw results to JSON")
    parser.add_argument("--poll", type=int, default=15, help="Poll interval in seconds")
    args = parser.parse_args()

    target = args.target.replace("https://", "").replace("http://", "").rstrip("/")

    try:
        task_id = create_audit_task(target, args.pages)
        wait_for_task(task_id, poll_interval=args.poll)

        print("[*] Fetching results...")
        summary = get_summary(task_id)
        pages = get_pages(task_id, limit=200)
        resources = get_resources(task_id, limit=200)
        duplicates = get_duplicate_content(task_id)

        render_report(target, summary, pages, resources, duplicates)

        if args.json:
            fname = save_json(target, summary, pages, resources, duplicates)
            print(f"\n[+] Raw data saved to: {fname}")

    except RuntimeError as e:
        print(f"\n[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n[!] Interrupted by user.")
        sys.exit(0)


if __name__ == "__main__":
    main()
