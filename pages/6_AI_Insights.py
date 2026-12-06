
import hashlib

import streamlit as st

from src.ai_engine.insights_generator import (
    generate_repository_insights,
    InsightsGenerationError
)

from src.ai_engine.repository_context import (
    build_repository_context,
    context_to_json
)


st.title("AI Repository Intelligence")

st.markdown(
    """
    Generate an intelligent report about your GitHub repository
    using Gemini AI and the analysis results collected by the
    GitHub Repository Analyzer.
    """
)


# --------------------------------------------------
# 1. Retrieve existing analysis results
# --------------------------------------------------

repository = st.session_state.get("repository_data")
codebase = st.session_state.get("code_analysis")
git_history = st.session_state.get("git_history")
issues_pr = st.session_state.get("issues_pr_analysis")
quality = st.session_state.get("quality_analysis")


if not repository:
    st.warning(
        "No repository has been analyzed yet. "
        "Please return to the main dashboard and analyze "
        "a GitHub repository first."
    )
    st.stop()


repository_name = (
    repository.get("full_name")
    or repository.get("name")
    or "Selected Repository"
)


# --------------------------------------------------
# 2. Display analysis availability
# --------------------------------------------------

st.subheader("Analysis Data Availability")

available_sections = {
    "Repository Metadata": repository,
    "Codebase Analysis": codebase,
    "Git History": git_history,
    "Issues and Pull Requests": issues_pr,
    "Code Quality": quality
}

available_count = sum(
    1 for value in available_sections.values()
    if value
)

for section, data in available_sections.items():

    if data:
        st.success(f"{section}: Available")
    else:
        st.warning(f"{section}: Not analyzed yet")


st.caption(
    f"{available_count} of 5 analysis categories are available."
)


# --------------------------------------------------
# 3. Prepare context fingerprint
# --------------------------------------------------

try:
    context = build_repository_context(
        repository=repository,
        codebase=codebase,
        git_history=git_history,
        issues_pr=issues_pr,
        quality=quality
    )

    context_json = context_to_json(context)

    context_fingerprint = hashlib.sha256(
        context_json.encode("utf-8")
    ).hexdigest()

except Exception as exc:
    st.error(f"Could not prepare repository context: {exc}")
    st.stop()


# --------------------------------------------------
# 4. Generate AI insights
# --------------------------------------------------

st.divider()

st.subheader("Generate AI Insights")

st.write(
    f"Selected repository: **{repository_name}**"
)

st.info(
    "Gemini will interpret the available repository analysis "
    "results and generate a structured technical report. "
    "Only available analysis data will be used."
)


if st.button(
    "Generate AI Repository Insights",
    type="primary",
    use_container_width=True
):

    try:

        with st.spinner(
            "Gemini is analyzing repository information..."
        ):

            result = generate_repository_insights(
                repository=repository,
                codebase=codebase,
                git_history=git_history,
                issues_pr=issues_pr,
                quality=quality
            )

        if result.get("success"):

            st.session_state["ai_insights_result"] = (
                result["insights"]
            )

            st.session_state["ai_insights_fingerprint"] = (
                context_fingerprint
            )

            st.session_state["ai_insights_repository"] = (
                repository_name
            )

            st.success(
                "AI repository analysis completed successfully!"
            )

        else:
            st.error("Gemini could not generate insights.")

    except InsightsGenerationError as exc:

        st.error(f"AI analysis failed: {exc}")

    except Exception as exc:

        st.error(f"Unexpected error: {exc}")


# --------------------------------------------------
# 5. Retrieve and validate generated insights
# --------------------------------------------------

insights = st.session_state.get("ai_insights_result")

saved_fingerprint = st.session_state.get(
    "ai_insights_fingerprint"
)

if not insights:
    st.info(
        "Click the Generate AI Repository Insights button "
        "to begin."
    )
    st.stop()


if saved_fingerprint != context_fingerprint:

    st.warning(
        "Repository analysis data has changed since the last "
        "AI report. Generate insights again to refresh the report."
    )
    st.stop()


# --------------------------------------------------
# 6. Display helper functions
# --------------------------------------------------

def display_object_section(title, data):

    st.subheader(title)

    if not isinstance(data, dict):
        st.write(data)
        return

    if data.get("content"):
        st.write(data["content"])

    for key, value in data.items():

        if key == "content":
            continue

        if isinstance(value, list) and value:

            st.markdown(
                f"**{key.replace('_', ' ').title()}**"
            )

            for item in value:
                st.markdown(f"- {item}")

        elif value and not isinstance(value, (dict, list)):

            st.write(
                f"**{key.replace('_', ' ').title()}:** {value}"
            )


# --------------------------------------------------
# 7. Display executive summary
# --------------------------------------------------

st.divider()

st.header("AI Analysis Report")

st.caption(
    f"Repository: {repository_name} | Generated using Gemini"
)

display_object_section(
    "1. Executive Summary",
    insights["executive_summary"]
)


# --------------------------------------------------
# 8. Architecture overview
# --------------------------------------------------

st.divider()

display_object_section(
    "2. Architecture Overview",
    insights["architecture_overview"]
)


# --------------------------------------------------
# 9. Code quality interpretation
# --------------------------------------------------

st.divider()

display_object_section(
    "3. Code Quality Interpretation",
    insights["code_quality_interpretation"]
)


# --------------------------------------------------
# 10. Development activity
# --------------------------------------------------

st.divider()

display_object_section(
    "4. Development Activity Insights",
    insights["development_activity"]
)


# --------------------------------------------------
# 11. Issues and pull request insights
# --------------------------------------------------

st.divider()

display_object_section(
    "5. Issues and Pull Request Insights",
    insights["issues_and_pr_insights"]
)


# --------------------------------------------------
# 12. Technical risks
# --------------------------------------------------

st.divider()

st.subheader("6. Technical Risk Assessment")

risks = insights.get("technical_risks", [])

if risks:

    for index, risk in enumerate(risks, start=1):

        if not isinstance(risk, dict):
            st.write(risk)
            continue

        title = risk.get("risk", f"Risk {index}")
        severity = risk.get("severity", "Unspecified")

        with st.expander(
            f"{index}. {title} — {severity}"
        ):

            st.write(
                f"**Evidence:** "
                f"{risk.get('evidence', 'Not provided')}"
            )

            st.write(
                f"**Reason:** "
                f"{risk.get('reason', 'Not provided')}"
            )

else:

    st.success(
        "No specific technical risks were identified "
        "from the supplied evidence."
    )


# --------------------------------------------------
# 13. Recommendations
# --------------------------------------------------

st.divider()

st.subheader("7. Improvement Recommendations")

recommendations = insights.get("recommendations", [])

if recommendations:

    for index, recommendation in enumerate(
        recommendations,
        start=1
    ):

        if not isinstance(recommendation, dict):
            st.write(recommendation)
            continue

        title = recommendation.get(
            "title",
            f"Recommendation {index}"
        )

        priority = recommendation.get(
            "priority",
            "Unspecified"
        )

        with st.expander(
            f"{index}. {title} — {priority}"
        ):

            st.write(
                f"**Reason:** "
                f"{recommendation.get('reason', 'Not provided')}"
            )

            st.write(
                f"**Suggested Action:** "
                f"{recommendation.get('suggested_action', 'Not provided')}"
            )

else:

    st.info(
        "No specific improvement recommendations were generated."
    )


# --------------------------------------------------
# 14. Evidence gaps
# --------------------------------------------------

st.divider()

st.subheader("Evidence Gaps and Limitations")

evidence_gaps = insights.get("evidence_gaps", [])

if evidence_gaps:

    for gap in evidence_gaps:
        st.markdown(f"- {gap}")

else:

    st.write(
        "No additional evidence gaps were reported."
    )


# --------------------------------------------------
# 15. Full JSON output
# --------------------------------------------------

st.divider()

with st.expander("View Complete AI Analysis JSON"):

    st.json(insights)


st.caption(
    "AI-generated interpretations are based on the available "
    "repository analysis data. Verify important technical "
    "decisions independently."
)
