
"""
AI Insights Generator.

Connects the repository context builder, prompt builder and
Gemini client to generate structured repository intelligence.
"""

import json
import re

from src.ai_engine.llm_client import (
    generate_text,
    GeminiClientError
)

from src.ai_engine.repository_context import (
    build_repository_context
)

from src.ai_engine.prompt_builder import (
    build_insights_prompt,
    get_system_instruction
)


REQUIRED_SECTIONS = [
    "executive_summary",
    "architecture_overview",
    "code_quality_interpretation",
    "development_activity",
    "issues_and_pr_insights",
    "technical_risks",
    "recommendations",
    "evidence_gaps"
]


class InsightsGenerationError(Exception):
    """Raised when AI insights cannot be generated or validated."""


def extract_json_response(response_text):
    """
    Extract JSON from Gemini's response.

    Handles responses with or without Markdown code fences.
    """

    if not isinstance(response_text, str) or not response_text.strip():
        raise InsightsGenerationError(
            "Gemini returned an empty response."
        )

    cleaned = response_text.strip()

    # Remove Markdown code fences if present.
    cleaned = re.sub(
        r"^```(?:json)?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE
    )

    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        return json.loads(cleaned)

    except json.JSONDecodeError:
        # Try extracting the outermost JSON object.
        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start == -1 or end == -1 or end <= start:
            raise InsightsGenerationError(
                "Gemini did not return a valid JSON object."
            )

        try:
            return json.loads(cleaned[start:end + 1])

        except json.JSONDecodeError as exc:
            raise InsightsGenerationError(
                f"Could not parse Gemini JSON response: {exc}"
            ) from exc


def validate_insights(insights):
    """
    Validate the structure of generated AI insights.

    Returns:
        dict: Validated insights.
    """

    if not isinstance(insights, dict):
        raise InsightsGenerationError(
            "AI response must be a JSON object."
        )

    missing_sections = [
        section
        for section in REQUIRED_SECTIONS
        if section not in insights
    ]

    if missing_sections:
        raise InsightsGenerationError(
            "AI response is missing sections: "
            + ", ".join(missing_sections)
        )

    for section in REQUIRED_SECTIONS:
        if section in ("technical_risks", "recommendations", "evidence_gaps"):
            if not isinstance(insights[section], list):
                raise InsightsGenerationError(
                    f"AI section '{section}' must be a list."
                )

        elif not isinstance(insights[section], dict):
            raise InsightsGenerationError(
                f"AI section '{section}' must be an object."
            )

    return insights


def generate_repository_insights(
    repository=None,
    codebase=None,
    git_history=None,
    issues_pr=None,
    quality=None
):
    """
    Generate AI-powered repository insights using Gemini.

    Args:
        repository: Repository metadata.
        codebase: Codebase analysis results.
        git_history: Git history analysis results.
        issues_pr: Issues and pull request analysis.
        quality: Code quality analysis results.

    Returns:
        dict: Structured AI-generated repository insights.

    Raises:
        InsightsGenerationError: If context creation, generation
        or response validation fails.
    """

    try:
        # 1. Prepare sanitized repository context.
        context = build_repository_context(
            repository=repository,
            codebase=codebase,
            git_history=git_history,
            issues_pr=issues_pr,
            quality=quality
        )

        # 2. Build the AI prompt.
        prompt = build_insights_prompt(context)

        # 3. Call Gemini.
        response_text = generate_text(
            prompt=prompt,
            system_instruction=get_system_instruction(),
            max_output_tokens=4096
        )

        # 4. Parse Gemini's JSON response.
        insights = extract_json_response(response_text)

        # 5. Validate the output structure.
        validated_insights = validate_insights(insights)

        # 6. Return the generated insights.
        return {
            "success": True,
            "insights": validated_insights,
            "model": "Gemini",
            "error": None
        }

    except GeminiClientError as exc:
        raise InsightsGenerationError(
            f"Gemini service error: {exc}"
        ) from exc

    except InsightsGenerationError:
        raise

    except Exception as exc:
        raise InsightsGenerationError(
            f"Unexpected AI analysis error: {exc}"
        ) from exc
