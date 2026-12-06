
"""
Repository Context Builder

Prepares compact, structured analysis results for the AI engine.
It deliberately excludes source code, credentials, patches and raw
discussion content.
"""

import json
from datetime import date, datetime


MAX_LIST_ITEMS = 25
MAX_STRING_LENGTH = 500
MAX_DICT_ITEMS = 60
MAX_DEPTH = 5

EXCLUDED_KEY_PARTS = (
    "token",
    "secret",
    "password",
    "authorization",
    "api_key",
    "email",
    "source_code",
    "raw_content",
    "code_sample",
    "snippet",
    "patch",
    "diff",
    "body",
)


def _is_excluded_key(key):
    """Return True when a field should not be sent to the AI."""
    normalized = str(key).lower().replace("-", "_")

    return any(
        blocked_part in normalized
        for blocked_part in EXCLUDED_KEY_PARTS
    )


def _compact_value(value, depth=0):
    """
    Recursively make analysis data safe and compact for AI input.
    """

    if depth > MAX_DEPTH:
        return "[Maximum nesting depth reached]"

    if value is None or isinstance(value, (bool, int, float)):
        return value

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, str):
        return value[:MAX_STRING_LENGTH]

    if isinstance(value, dict):
        compacted = {}

        for index, (key, item) in enumerate(value.items()):
            if index >= MAX_DICT_ITEMS:
                compacted["_truncated"] = True
                break

            if _is_excluded_key(key):
                continue

            compacted[str(key)] = _compact_value(
                item,
                depth + 1
            )

        return compacted

    if isinstance(value, (list, tuple, set)):
        items = list(value)
        compacted = [
            _compact_value(item, depth + 1)
            for item in items[:MAX_LIST_ITEMS]
        ]

        if len(items) > MAX_LIST_ITEMS:
            compacted.append(
                f"[{len(items) - MAX_LIST_ITEMS} additional items omitted]"
            )

        return compacted

    # Avoid sending arbitrary objects or unsupported data types.
    return str(value)[:MAX_STRING_LENGTH]


def _normalize_section(section):
    """Ensure each analysis section is represented as a dictionary."""

    if section is None:
        return {}

    if not isinstance(section, dict):
        raise TypeError(
            "Each repository analysis section must be a dictionary "
            "or None."
        )

    return _compact_value(section)


def build_repository_context(
    repository=None,
    codebase=None,
    git_history=None,
    issues_pr=None,
    quality=None
):
    """
    Combine existing analysis results into one compact AI context.

    Args:
        repository: Repository metadata from GitHub API integration.
        codebase: Repository codebase analysis results.
        git_history: Commit, contributor and branch analysis results.
        issues_pr: Issues and pull request analysis results.
        quality: Advanced code quality analysis results.

    Returns:
        dict: Structured and sanitized repository context.
    """

    context = {
        "context_version": "1.0",
        "purpose": (
            "Analyze the supplied GitHub repository evidence and "
            "provide evidence-based development insights."
        ),
        "repository": _normalize_section(repository),
        "codebase_analysis": _normalize_section(codebase),
        "git_history_analysis": _normalize_section(git_history),
        "issues_and_pull_requests": _normalize_section(issues_pr),
        "code_quality_analysis": _normalize_section(quality),
        "important_limitations": [
            "Analysis results may be limited by API pagination.",
            "Some repository information may be unavailable.",
            "Code quality metrics are language and tool dependent.",
            "The supplied context may not represent every file "
            "or activity in the repository.",
            "Do not claim to have inspected source code that was "
            "not included in the supplied context."
        ]
    }

    return context


def context_to_json(context):
    """Convert repository context into readable JSON for the LLM."""

    return json.dumps(
        context,
        indent=2,
        ensure_ascii=False,
        default=str
    )
