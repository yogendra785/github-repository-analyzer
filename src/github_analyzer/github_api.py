
import os
import re
import requests

from dotenv import load_dotenv
from urllib.parse import urlparse

load_dotenv()

GITHUB_API_BASE = "https://api.github.com"

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")


class GitHubAPIError(Exception):
    """Custom exception for GitHub API errors."""
    pass


def parse_repository_url(repository_url):
    """
    Extract owner and repository name from a GitHub URL.
    Supports HTTPS and SSH GitHub repository URLs.
    """

    repository_url = repository_url.strip()

    if repository_url.endswith(".git"):
        repository_url = repository_url[:-4]

    if repository_url.startswith("git@github.com:"):
        path = repository_url.replace("git@github.com:", "", 1)
    else:
        parsed_url = urlparse(repository_url)

        if parsed_url.scheme not in ("http", "https"):
            raise ValueError("Please provide a valid GitHub URL.")

        if parsed_url.netloc.lower() not in (
            "github.com",
            "www.github.com"
        ):
            raise ValueError("Only GitHub repository URLs are supported.")

        path = parsed_url.path.strip("/")

    parts = path.split("/")

    if len(parts) != 2:
        raise ValueError(
            "Invalid repository URL. Expected format: "
            "https://github.com/owner/repository"
        )

    owner, repo = parts

    if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        raise ValueError("Invalid GitHub owner name.")

    if not re.fullmatch(r"[A-Za-z0-9._-]+", repo):
        raise ValueError("Invalid GitHub repository name.")

    return owner, repo


def get_github_headers():
    """Prepare GitHub API request headers."""

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    return headers


def make_github_request(endpoint):
    """Send a request to the GitHub API."""

    url = f"{GITHUB_API_BASE}/{endpoint}"

    try:
        response = requests.get(
            url,
            headers=get_github_headers(),
            timeout=20
        )

        if response.status_code == 404:
            raise GitHubAPIError(
                "Repository not found or it is private."
            )

        if response.status_code == 403:
            remaining = response.headers.get(
                "X-RateLimit-Remaining"
            )

            if remaining == "0":
                raise GitHubAPIError(
                    "GitHub API rate limit exceeded. "
                    "Please try again later or configure a token."
                )

            raise GitHubAPIError(
                "GitHub API access denied. "
                "Check your token permissions if using one."
            )

        if response.status_code == 401:
            raise GitHubAPIError(
                "GitHub authentication failed. "
                "Check your access token."
            )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.Timeout:
        raise GitHubAPIError(
            "GitHub API request timed out."
        )

    except requests.exceptions.ConnectionError:
        raise GitHubAPIError(
            "Unable to connect to GitHub. Check your internet connection."
        )

    except requests.exceptions.HTTPError:
        raise GitHubAPIError(
            f"GitHub API returned an error: {response.status_code}"
        )


def get_repository_details(owner, repo):
    """Fetch repository metadata."""

    endpoint = f"repos/{owner}/{repo}"

    return make_github_request(endpoint)


def get_repository_languages(owner, repo):
    """Fetch programming language distribution."""

    endpoint = f"repos/{owner}/{repo}/languages"

    return make_github_request(endpoint)


def analyze_repository(repository_url):
    """
    Main function that collects repository information.
    Returns structured repository data.
    """

    owner, repo = parse_repository_url(repository_url)

    repository = get_repository_details(owner, repo)

    languages = get_repository_languages(owner, repo)

    total_bytes = sum(languages.values())

    language_distribution = {}

    if total_bytes > 0:
        for language, size in languages.items():
            language_distribution[language] = round(
                (size / total_bytes) * 100, 2
            )

    license_info = repository.get("license")

    result = {
        "name": repository["name"],
        "full_name": repository["full_name"],
        "owner": repository["owner"]["login"],
        "description": repository.get("description"),
        "html_url": repository["html_url"],
        "stars": repository["stargazers_count"],
        "forks": repository["forks_count"],
        "open_issues_and_prs": repository["open_issues_count"],
        "size_kb": repository["size"],
        "default_branch": repository["default_branch"],
        "created_at": repository["created_at"],
        "updated_at": repository["updated_at"],
        "pushed_at": repository["pushed_at"],
        "license": (
            license_info["name"] if license_info else "Not specified"
        ),
        "visibility": repository["visibility"],
        "languages": language_distribution,
        "total_language_bytes": total_bytes
    }

    return result
