
import requests

from datetime import datetime, timezone
from collections import Counter

from src.github_analyzer.github_api import (
    GITHUB_API_BASE,
    get_github_headers,
    GitHubAPIError
)


# -------------------------------------------------
# CONFIGURATION
# -------------------------------------------------

PER_PAGE = 100

# Safety limits to prevent excessive API requests.
MAX_COMMIT_PAGES = 10
MAX_CONTRIBUTOR_PAGES = 5
MAX_BRANCH_PAGES = 5


# -------------------------------------------------
# API REQUEST HELPER
# -------------------------------------------------

def history_api_request(endpoint, params=None):
    """Make authenticated requests to GitHub history endpoints."""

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
                "Git history endpoint not found."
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

        return response

    except requests.exceptions.Timeout:
        raise GitHubAPIError(
            "GitHub history request timed out."
        )

    except requests.exceptions.ConnectionError:
        raise GitHubAPIError(
            "Unable to connect to GitHub."
        )

    except requests.exceptions.HTTPError:
        raise GitHubAPIError(
            "GitHub history API request failed."
        )


# -------------------------------------------------
# COMMIT HISTORY
# -------------------------------------------------

def get_commit_history(owner, repo, branch):
    """
    Retrieve up to 1,000 commits from the selected branch.

    The returned count is exact only when pagination is
    fully completed. If the safety limit is reached, the
    count represents the retrieved sample.
    """

    commits = []

    for page in range(1, MAX_COMMIT_PAGES + 1):

        response = history_api_request(
            f"repos/{owner}/{repo}/commits",
            params={
                "sha": branch,
                "per_page": PER_PAGE,
                "page": page
            }
        )

        page_data = response.json()

        if not page_data:
            break

        for item in page_data:

            commit = item.get("commit", {})

            author_data = commit.get("author") or {}

            github_author = item.get("author") or {}

            author_name = (
                github_author.get("login")
                or author_data.get("name")
                or "Unknown"
            )

            author_date = author_data.get("date")

            commits.append({
                "sha": item.get("sha", "")[:7],
                "message": (
                    commit.get("message", "").splitlines()[0]
                ),
                "author": author_name,
                "date": author_date
            })

        if len(page_data) < PER_PAGE:
            break

    truncated = len(commits) == PER_PAGE * MAX_COMMIT_PAGES

    return {
        "commits": commits,
        "retrieved_count": len(commits),
        "is_sample_limited": truncated
    }


# -------------------------------------------------
# CONTRIBUTOR ANALYSIS
# -------------------------------------------------

def get_contributors(owner, repo):
    """Retrieve contributor statistics."""

    contributors = []

    for page in range(1, MAX_CONTRIBUTOR_PAGES + 1):

        response = history_api_request(
            f"repos/{owner}/{repo}/contributors",
            params={
                "per_page": PER_PAGE,
                "page": page
            }
        )

        page_data = response.json()

        if not page_data:
            break

        for item in page_data:

            if item.get("type") == "Bot":
                contributor_type = "Bot"
            else:
                contributor_type = "User"

            contributors.append({
                "username": item.get("login", "Unknown"),
                "contributions": item.get("contributions", 0),
                "profile_url": item.get("html_url", ""),
                "type": contributor_type
            })

        if len(page_data) < PER_PAGE:
            break

    return contributors


# -------------------------------------------------
# BRANCH ANALYSIS
# -------------------------------------------------

def get_branches(owner, repo):
    """Retrieve repository branches."""

    branches = []

    for page in range(1, MAX_BRANCH_PAGES + 1):

        response = history_api_request(
            f"repos/{owner}/{repo}/branches",
            params={
                "per_page": PER_PAGE,
                "page": page
            }
        )

        page_data = response.json()

        if not page_data:
            break

        for item in page_data:

            branches.append({
                "name": item.get("name"),
                "protected": item.get("protected", False),
                "commit_sha": (
                    item.get("commit", {}).get("sha", "")[:7]
                )
            })

        if len(page_data) < PER_PAGE:
            break

    return branches


# -------------------------------------------------
# WEEKLY COMMIT ACTIVITY
# -------------------------------------------------

def get_weekly_commit_activity(owner, repo):
    """
    Retrieve GitHub's weekly commit activity statistics.

    GitHub can temporarily return HTTP 202 while calculating
    repository statistics. We handle that as pending data.
    """

    response = history_api_request(
        f"repos/{owner}/{repo}/stats/commit_activity"
    )

    if response.status_code == 202:

        return {
            "available": False,
            "pending": True,
            "activity": [],
            "message": (
                "GitHub is calculating commit statistics. "
                "Try again later."
            )
        }

    activity = response.json()

    if not isinstance(activity, list):

        return {
            "available": False,
            "pending": False,
            "activity": [],
            "message": "Weekly activity data is unavailable."
        }

    weekly_data = []

    for week in activity:

        week_timestamp = week.get("week", 0)

        date = datetime.fromtimestamp(
            week_timestamp,
            tz=timezone.utc
        )

        weekly_data.append({
            "week": date.strftime("%Y-%m-%d"),
            "total": week.get("total", 0),
            "days": week.get("days", [])
        })

    return {
        "available": True,
        "pending": False,
        "activity": weekly_data,
        "message": "Weekly activity retrieved successfully."
    }


# -------------------------------------------------
# COMMIT METRICS
# -------------------------------------------------

def calculate_commit_metrics(commits):
    """Calculate commit statistics from retrieved commits."""

    if not commits:

        return {
            "total_retrieved": 0,
            "commits_last_30_days": 0,
            "commits_last_7_days": 0,
            "active_authors": 0,
            "daily_activity": {},
            "monthly_activity": {},
            "author_commit_counts": {}
        }

    now = datetime.now(timezone.utc)

    daily_activity = Counter()
    monthly_activity = Counter()
    author_commit_counts = Counter()

    commits_last_30_days = 0
    commits_last_7_days = 0

    for commit in commits:

        author = commit["author"]

        author_commit_counts[author] += 1

        if not commit["date"]:
            continue

        try:

            commit_date = datetime.fromisoformat(
                commit["date"].replace("Z", "+00:00")
            )

            if commit_date.tzinfo is None:
                commit_date = commit_date.replace(
                    tzinfo=timezone.utc
                )

            commit_date = commit_date.astimezone(timezone.utc)

        except (ValueError, TypeError):
            continue

        day = commit_date.strftime("%Y-%m-%d")
        month = commit_date.strftime("%Y-%m")

        daily_activity[day] += 1
        monthly_activity[month] += 1

        age_days = (now - commit_date).total_seconds() / 86400

        if 0 <= age_days <= 30:
            commits_last_30_days += 1

        if 0 <= age_days <= 7:
            commits_last_7_days += 1

    return {
        "total_retrieved": len(commits),
        "commits_last_30_days": commits_last_30_days,
        "commits_last_7_days": commits_last_7_days,
        "active_authors": len(author_commit_counts),
        "daily_activity": dict(daily_activity),
        "monthly_activity": dict(monthly_activity),
        "author_commit_counts": dict(author_commit_counts)
    }


# -------------------------------------------------
# MAIN ANALYSIS FUNCTION
# -------------------------------------------------

def analyze_git_history(owner, repo, branch):
    """
    Main Git history analysis function.

    Collects commits, contributors, branches and
    weekly commit activity.
    """

    commit_result = get_commit_history(
        owner,
        repo,
        branch
    )

    commits = commit_result["commits"]

    contributors = get_contributors(
        owner,
        repo
    )

    branches = get_branches(
        owner,
        repo
    )

    weekly_activity = get_weekly_commit_activity(
        owner,
        repo
    )

    metrics = calculate_commit_metrics(commits)

    contributors.sort(
        key=lambda item: item["contributions"],
        reverse=True
    )

    return {
        "commit_count": commit_result["retrieved_count"],
        "commit_count_is_sample": commit_result["is_sample_limited"],
        "commits_last_7_days": metrics["commits_last_7_days"],
        "commits_last_30_days": metrics["commits_last_30_days"],
        "active_authors_in_sample": metrics["active_authors"],
        "contributors": contributors,
        "branches": branches,
        "recent_commits": commits[:20],
        "daily_activity": metrics["daily_activity"],
        "monthly_activity": metrics["monthly_activity"],
        "author_commit_counts": metrics["author_commit_counts"],
        "weekly_activity": weekly_activity["activity"],
        "weekly_activity_available": weekly_activity["available"],
        "weekly_activity_pending": weekly_activity["pending"],
        "weekly_activity_message": weekly_activity["message"]
    }
