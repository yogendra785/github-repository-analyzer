
import requests

from collections import Counter
from datetime import datetime, timezone

from src.github_analyzer.github_api import (
    GITHUB_API_BASE,
    get_github_headers,
    GitHubAPIError
)


# -------------------------------------------------
# CONFIGURATION
# -------------------------------------------------

PER_PAGE = 100
MAX_PAGES = 5


# -------------------------------------------------
# API REQUEST HELPER
# -------------------------------------------------

def issues_api_request(endpoint, params=None):
    """Send requests to GitHub Issues and PR endpoints."""

    url = f"{GITHUB_API_BASE}/{endpoint}"

    try:

        response = requests.get(
            url,
            headers=get_github_headers(),
            params=params,
            timeout=30
        )

        if response.status_code == 404:
            raise GitHubAPIError(
                "Issues or Pull Request endpoint not found."
            )

        if response.status_code == 403:
            raise GitHubAPIError(
                "GitHub API rate limit exceeded or access denied."
            )

        if response.status_code == 401:
            raise GitHubAPIError(
                "GitHub authentication failed."
            )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.Timeout:
        raise GitHubAPIError(
            "GitHub Issues API request timed out."
        )

    except requests.exceptions.ConnectionError:
        raise GitHubAPIError(
            "Unable to connect to GitHub."
        )

    except requests.exceptions.HTTPError:
        raise GitHubAPIError(
            "GitHub Issues API request failed."
        )


# -------------------------------------------------
# DATE HELPERS
# -------------------------------------------------

def parse_github_date(date_string):
    """Convert GitHub ISO date into timezone-aware datetime."""

    if not date_string:
        return None

    try:

        result = datetime.fromisoformat(
            date_string.replace("Z", "+00:00")
        )

        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)

        return result.astimezone(timezone.utc)

    except (ValueError, TypeError, AttributeError):
        return None


def calculate_resolution_days(created_at, closed_at):
    """Calculate time taken to close an issue or merge a PR."""

    created = parse_github_date(created_at)
    closed = parse_github_date(closed_at)

    if not created or not closed:
        return None

    duration = (closed - created).total_seconds() / 86400

    if duration < 0:
        return None

    return round(duration, 2)


# -------------------------------------------------
# FETCH ALL PAGINATED RESULTS
# -------------------------------------------------

def fetch_paginated_data(endpoint):
    """
    Fetch up to MAX_PAGES of records.

    Returns the retrieved records and whether the
    configured page limit was reached.
    """

    records = []

    for page in range(1, MAX_PAGES + 1):

        data = issues_api_request(
            endpoint,
            params={
                "state": "all",
                "sort": "created",
                "direction": "desc",
                "per_page": PER_PAGE,
                "page": page
            }
        )

        if not isinstance(data, list):
            raise GitHubAPIError(
                "Unexpected response from GitHub API."
            )

        if not data:
            return records, False

        records.extend(data)

        if len(data) < PER_PAGE:
            return records, False

    return records, True


# -------------------------------------------------
# FETCH ISSUES
# -------------------------------------------------

def get_repository_issues(owner, repo):
    """
    Retrieve issues and explicitly exclude pull requests.

    GitHub's Issues API includes PR objects, so we must
    filter them before calculating issue statistics.
    """

    records, truncated = fetch_paginated_data(
        f"repos/{owner}/{repo}/issues"
    )

    issues = []

    for item in records:

        if "pull_request" in item:
            continue

        labels = [
            label.get("name", "")
            for label in item.get("labels", [])
        ]

        issues.append({
            "number": item.get("number"),
            "title": item.get("title"),
            "state": item.get("state"),
            "author": (
                item.get("user") or {}
            ).get("login", "Unknown"),
            "created_at": item.get("created_at"),
            "closed_at": item.get("closed_at"),
            "comments": item.get("comments", 0),
            "labels": labels,
            "url": item.get("html_url")
        })

    return {
        "issues": issues,
        "is_sample_limited": truncated
    }


# -------------------------------------------------
# FETCH PULL REQUESTS
# -------------------------------------------------

def get_repository_pull_requests(owner, repo):
    """Retrieve pull request information."""

    records, truncated = fetch_paginated_data(
        f"repos/{owner}/{repo}/pulls"
    )

    pull_requests = []

    for item in records:

        merged_at = item.get("merged_at")

        pull_requests.append({
            "number": item.get("number"),
            "title": item.get("title"),
            "state": item.get("state"),
            "merged": merged_at is not None,
            "author": (
                item.get("user") or {}
            ).get("login", "Unknown"),
            "created_at": item.get("created_at"),
            "closed_at": item.get("closed_at"),
            "merged_at": merged_at,
            "comments": item.get("comments", 0),
            "review_comments": item.get("review_comments", 0),
            "labels": [
                label.get("name", "")
                for label in item.get("labels", [])
            ],
            "url": item.get("html_url")
        })

    return {
        "pull_requests": pull_requests,
        "is_sample_limited": truncated
    }


# -------------------------------------------------
# ISSUE METRICS
# -------------------------------------------------

def calculate_issue_metrics(issues):
    """Calculate issue statistics and trends."""

    open_issues = [
        issue for issue in issues
        if issue["state"] == "open"
    ]

    closed_issues = [
        issue for issue in issues
        if issue["state"] == "closed"
    ]

    label_counter = Counter()

    monthly_created = Counter()
    monthly_closed = Counter()

    resolution_times = []

    for issue in issues:

        for label in issue["labels"]:
            label_counter[label] += 1

        created = parse_github_date(issue["created_at"])

        if created:
            monthly_created[
                created.strftime("%Y-%m")
            ] += 1

        if issue["state"] == "closed":

            closed = parse_github_date(issue["closed_at"])

            if closed:
                monthly_closed[
                    closed.strftime("%Y-%m")
                ] += 1

            duration = calculate_resolution_days(
                issue["created_at"],
                issue["closed_at"]
            )

            if duration is not None:
                resolution_times.append(duration)

    average_resolution = (
        round(
            sum(resolution_times) / len(resolution_times),
            2
        )
        if resolution_times else None
    )

    return {
        "total_retrieved": len(issues),
        "open_count": len(open_issues),
        "closed_count": len(closed_issues),
        "label_distribution": dict(label_counter),
        "monthly_created": dict(monthly_created),
        "monthly_closed": dict(monthly_closed),
        "average_resolution_days": average_resolution,
        "most_commented": sorted(
            issues,
            key=lambda item: item["comments"],
            reverse=True
        )[:10]
    }


# -------------------------------------------------
# PULL REQUEST METRICS
# -------------------------------------------------

def calculate_pr_metrics(pull_requests):
    """Calculate pull request statistics and trends."""

    open_prs = [
        pr for pr in pull_requests
        if pr["state"] == "open"
    ]

    closed_prs = [
        pr for pr in pull_requests
        if pr["state"] == "closed"
    ]

    merged_prs = [
        pr for pr in pull_requests
        if pr["merged"]
    ]

    unmerged_closed_prs = [
        pr for pr in closed_prs
        if not pr["merged"]
    ]

    monthly_created = Counter()
    monthly_merged = Counter()

    merge_times = []

    for pr in pull_requests:

        created = parse_github_date(pr["created_at"])

        if created:
            monthly_created[
                created.strftime("%Y-%m")
            ] += 1

        if pr["merged"]:

            merged = parse_github_date(pr["merged_at"])

            if merged:
                monthly_merged[
                    merged.strftime("%Y-%m")
                ] += 1

            duration = calculate_resolution_days(
                pr["created_at"],
                pr["merged_at"]
            )

            if duration is not None:
                merge_times.append(duration)

    closed_count = len(closed_prs)

    merge_rate = (
        round(
            len(merged_prs) / closed_count * 100,
            2
        )
        if closed_count else 0
    )

    average_merge_time = (
        round(
            sum(merge_times) / len(merge_times),
            2
        )
        if merge_times else None
    )

    return {
        "total_retrieved": len(pull_requests),
        "open_count": len(open_prs),
        "closed_count": len(closed_prs),
        "merged_count": len(merged_prs),
        "unmerged_closed_count": len(unmerged_closed_prs),
        "merge_rate": merge_rate,
        "average_merge_days": average_merge_time,
        "monthly_created": dict(monthly_created),
        "monthly_merged": dict(monthly_merged),
        "most_commented": sorted(
            pull_requests,
            key=lambda item: (
                item["comments"] + item["review_comments"]
            ),
            reverse=True
        )[:10]
    }


# -------------------------------------------------
# MAIN ANALYSIS FUNCTION
# -------------------------------------------------

def analyze_issues_and_prs(owner, repo):
    """
    Main Issues and Pull Requests analysis function.

    Collects records, calculates metrics and returns
    structured results for the Streamlit dashboard.
    """

    issue_result = get_repository_issues(owner, repo)

    pr_result = get_repository_pull_requests(owner, repo)

    issues = issue_result["issues"]

    pull_requests = pr_result["pull_requests"]

    issue_metrics = calculate_issue_metrics(issues)

    pr_metrics = calculate_pr_metrics(pull_requests)

    return {
        "issues": {
            **issue_metrics,
            "is_sample_limited": issue_result["is_sample_limited"]
        },
        "pull_requests": {
            **pr_metrics,
            "is_sample_limited": pr_result["is_sample_limited"]
        }
    }
