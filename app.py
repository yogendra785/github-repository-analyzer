
import streamlit as st
import pandas as pd
import plotly.express as px
from pathlib import Path
import textwrap

from src.code_analyzer.code_quality import (
    analyze_code_quality
)

from src.github_analyzer.issues_pull_requests import (
    analyze_issues_and_prs
)

from src.git_analyzer.github_history import (
    analyze_git_history
)

from src.code_analyzer.repository_inspector import (
    analyze_repository_code
)

from src.github_analyzer.github_api import (
    analyze_repository,
    GitHubAPIError
)


st.set_page_config(
    page_title="GitHub Repository Analyzer",
    page_icon="🐙",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# LOAD CUSTOM APPLICATION STYLES
# ==========================================

def load_custom_css():

    css_path = Path(__file__).parent / "assets" / "style.css"

    if css_path.exists():

        with open(css_path, "r", encoding="utf-8") as css_file:

            st.markdown(
                f"<style>{css_file.read()}</style>",
                unsafe_allow_html=True
            )


load_custom_css()

# -------------------------------
# APPLICATION HEADER
# -------------------------------

hero_html = """
<div class="hero-banner">
    <div class="hero-eyebrow">
        DEVELOPER TOOLKIT · REPOSITORY ANALYTICS
    </div>

    <div class="hero-title">
        GitHub Repository Analyzer
    </div>

    <p class="hero-description">
        Understand your repository beyond the code.
        Explore architecture, programming languages,
        development activity, code quality and technical
        insights through one intelligent dashboard.
    </p>

    <div class="hero-tag">
        ⚡ Powered by GitHub API & Gemini AI
    </div>
</div>
"""

st.html(hero_html)

# -------------------------------
# -------------------------------
# REPOSITORY INPUT
# -------------------------------

st.markdown(
    """
    <div class="section-heading">
        Analyze a Repository
    </div>

    <div class="section-description">
        Enter a public GitHub repository URL to begin
        exploring its technical characteristics.
    </div>
    """,
    unsafe_allow_html=True
)

with st.container(border=True):

    st.markdown("**GitHub Repository URL**")

    input_col, button_col = st.columns([4, 1])

    with input_col:

        repository_url = st.text_input(
            "Repository URL",
            placeholder="https://github.com/psf/requests",
            label_visibility="collapsed"
        )

        st.markdown(
            '<div class="search-help">'
            'Example: https://github.com/owner/repository'
            '</div>',
            unsafe_allow_html=True
        )

    with button_col:

        st.markdown(
            '<div class="search-button-spacer"></div>',
            unsafe_allow_html=True
        )

        analyze_button = st.button(
            "Analyze Repository",
            type="primary",
            use_container_width=True
        )


# -------------------------------
# REPOSITORY ANALYSIS
# -------------------------------

if analyze_button:

    if not repository_url.strip():

        st.warning("Please enter a GitHub repository URL.")

    else:

        with st.spinner("Fetching repository information..."):

            try:

                repository_data = analyze_repository(repository_url)

                st.session_state["repository_data"] = repository_data
                st.session_state.pop("code_analysis", None)
                st.session_state.pop("git_history", None)
                st.session_state.pop("issues_pr_analysis", None)
                st.session_state.pop("quality_analysis", None)

                st.success("Repository analyzed successfully!")

            except (GitHubAPIError, ValueError) as error:

                st.error(str(error))

            except Exception:

                st.error(
                    "An unexpected error occurred. "
                    "Please check the application logs."
                )


# -------------------------------
# DISPLAY RESULTS
# -------------------------------

if "repository_data" in st.session_state:

    data = st.session_state["repository_data"]

    st.divider()

    st.subheader("Repository Overview")

    st.markdown(
        f"### [{data['full_name']}]({data['html_url']})"
    )

    st.write(
        data["description"] or "No repository description available."
    )

    # Repository metrics

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("⭐ Stars", f"{data['stars']:,}")
    col2.metric("🍴 Forks", f"{data['forks']:,}")
    col3.metric(
        "📌 Open Issues & PRs",
        f"{data['open_issues_and_prs']:,}"
    )
    col4.metric(
        "💾 Repository Size",
        f"{data['size_kb'] / 1024:.2f} MB"
    )

    st.divider()

    # Repository information

    st.subheader("Repository Information")

    info_col1, info_col2 = st.columns(2)

    with info_col1:

        st.write("**Owner:**", data["owner"])
        st.write("**Default Branch:**", data["default_branch"])
        st.write("**License:**", data["license"])

    with info_col2:

        st.write("**Visibility:**", data["visibility"])
        st.write("**Created:**", data["created_at"][:10])
        st.write("**Last Updated:**", data["updated_at"][:10])

    st.divider()

    # Programming languages

    st.subheader("Programming Language Distribution")

    languages = data["languages"]

    if languages:

        language_df = pd.DataFrame(
            list(languages.items()),
            columns=["Language", "Percentage"]
        )

        language_df = language_df.sort_values(
            by="Percentage",
            ascending=False
        )

        chart_col1, chart_col2 = st.columns(2)

        with chart_col1:

            fig = px.pie(
                language_df,
                names="Language",
                values="Percentage",
                hole=0.55,
                title="Language Distribution"
            )

            fig.update_traces(
                textinfo="label+percent"
            )

            fig.update_layout(
                height=400
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        with chart_col2:

            fig = px.bar(
                language_df,
                x="Language",
                y="Percentage",
                title="Language Contribution (%)",
                text="Percentage"
            )

            fig.update_layout(
                height=400,
                yaxis_title="Percentage (%)"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        st.dataframe(
            language_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No programming language data is available.")

    st.divider()

    # Additional information

    with st.expander("View Additional Repository Data"):

        st.json(data)


    
# ==========================================
# CODEBASE ANALYSIS
# ==========================================

if "repository_data" in st.session_state:

    st.divider()

    st.header("💻 Repository Codebase Analysis")

    st.write(
        "Inspect the actual source code, file structure, "
        "programming languages and dependencies."
    )

    if st.button(
        "Analyze Codebase",
        type="primary",
        use_container_width=True
    ):

        repository = st.session_state["repository_data"]

        with st.spinner(
            "Downloading and inspecting repository source code..."
        ):

            try:

                code_analysis = analyze_repository_code(
                    owner=repository["owner"],
                    repo=repository["name"],
                    branch=repository["default_branch"]
                )

                st.session_state["code_analysis"] = code_analysis

                st.success("Codebase analysis completed!")

            except Exception as error:

                st.error(f"Code analysis failed: {error}")


# ==========================================
# DISPLAY CODEBASE RESULTS
# ==========================================

if "code_analysis" in st.session_state:

    analysis = st.session_state["code_analysis"]

    st.subheader("Codebase Statistics")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Files",
        f"{analysis['total_files']:,}"
    )

    col2.metric(
        "Directories",
        f"{analysis['total_directories']:,}"
    )

    col3.metric(
        "Source Files",
        f"{analysis['source_files']:,}"
    )

    col4.metric(
        "Total Lines",
        f"{analysis['total_lines_of_code']:,}"
    )

    st.divider()

    # LANGUAGE ANALYSIS

    st.subheader("Programming Language Analysis")

    language_data = analysis["language_file_distribution"]

    if language_data:

        language_df = pd.DataFrame(
            list(language_data.items()),
            columns=["Language", "File Percentage"]
        )

        language_df = language_df.sort_values(
            "File Percentage",
            ascending=False
        )

        col1, col2 = st.columns(2)

        with col1:

            fig = px.pie(
                language_df,
                names="Language",
                values="File Percentage",
                hole=0.5,
                title="Language Distribution by Files"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        with col2:

            loc_data = analysis["language_loc_distribution"]

            loc_df = pd.DataFrame(
                list(loc_data.items()),
                columns=["Language", "LOC Percentage"]
            )

            fig = px.bar(
                loc_df.sort_values(
                    "LOC Percentage",
                    ascending=False
                ),
                x="Language",
                y="LOC Percentage",
                text="LOC Percentage",
                title="Language Distribution by Lines"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

    else:

        st.info("No recognized source code files found.")

    st.divider()

    # FILE TYPE ANALYSIS

    st.subheader("File Type Distribution")

    extension_data = analysis["file_type_distribution"]

    if extension_data:

        extension_df = pd.DataFrame(
            list(extension_data.items()),
            columns=["Extension", "Files"]
        )

        extension_df = extension_df.sort_values(
            "Files",
            ascending=False
        )

        fig = px.bar(
            extension_df.head(15),
            x="Extension",
            y="Files",
            title="Top 15 File Types"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            extension_df,
            use_container_width=True,
            hide_index=True
        )

    st.divider()

    # LARGE FILE DETECTION

    st.subheader("Large Source Files")

    large_files = analysis["large_files"]

    if large_files:

        large_files_df = pd.DataFrame(large_files)

        st.dataframe(
            large_files_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No unusually large source files detected.")

    st.divider()

    # DEPENDENCY ANALYSIS

    st.subheader("Dependency Analysis")

    dependency_col1, dependency_col2 = st.columns(2)

    with dependency_col1:

        st.metric(
            "Detected Dependencies",
            analysis["dependency_count"]
        )

    with dependency_col2:

        st.metric(
            "Dependency Files",
            len(analysis["dependency_files"])
        )

    with st.expander("View Detected Dependencies"):

        if analysis["dependencies"]:

            for dependency in analysis["dependencies"]:
                st.write(f"• {dependency}")

        else:

            st.info(
                "No dependencies extracted from supported formats."
            )

    with st.expander("View Dependency Configuration Files"):

        for filename in analysis["dependency_files"]:
            st.write(f"📄 {filename}")

    st.divider()

    # DOCUMENTATION ANALYSIS

    st.subheader("Documentation Analysis")

    doc_col1, doc_col2 = st.columns(2)

    with doc_col1:

        if analysis["readme_present"]:

            st.success("README file detected")

        else:

            st.warning("README file not found")

    with doc_col2:

        if analysis["documentation_present"]:

            st.success("Documentation detected")

        else:

            st.warning("Documentation directory not detected")

    st.divider()

    # DIRECTORY STRUCTURE

    st.subheader("Repository Directory Structure")

    with st.expander("Explore Directories"):

        for directory in analysis["directories"]:

            st.code(directory)

    st.caption(
        f"Archive downloaded: {analysis['archive_size_mb']} MB"
    )

    # RAW RESULTS

    with st.expander("View Complete Code Analysis JSON"):

        st.json(analysis)




# ==========================================
# GIT HISTORY ANALYSIS
# ==========================================

if "repository_data" in st.session_state:

    st.divider()

    st.header("📈 Git History & Development Analysis")

    st.write(
        "Understand repository development activity, "
        "contributor participation and branch structure."
    )

    if st.button(
        "Analyze Git History",
        type="primary",
        use_container_width=True
    ):

        repository = st.session_state["repository_data"]

        with st.spinner(
            "Collecting commits, contributors and branches..."
        ):

            try:

                history = analyze_git_history(
                    owner=repository["owner"],
                    repo=repository["name"],
                    branch=repository["default_branch"]
                )

                st.session_state["git_history"] = history

                st.success("Git history analysis completed!")

            except Exception as error:

                st.error(
                    f"Git history analysis failed: {error}"
                )


# ==========================================
# DISPLAY GIT HISTORY RESULTS
# ==========================================

if "git_history" in st.session_state:

    history = st.session_state["git_history"]

    st.subheader("Development Activity Overview")

    # COMMIT METRICS

    col1, col2, col3, col4 = st.columns(4)

    commit_label = (
        "Commits Retrieved (Sample)"
        if history["commit_count_is_sample"]
        else "Commits Retrieved"
    )

    col1.metric(
        commit_label,
        f"{history['commit_count']:,}"
    )

    col2.metric(
        "Last 7 Days",
        history["commits_last_7_days"]
    )

    col3.metric(
        "Last 30 Days",
        history["commits_last_30_days"]
    )

    col4.metric(
        "Branches",
        len(history["branches"])
    )

    if history["commit_count_is_sample"]:

        st.warning(
            "The commit history reached the 1,000-commit "
            "retrieval limit. Commit totals and recent activity "
            "are based on the retrieved sample, not the full "
            "repository history."
        )

    st.caption(
        "Recent commit metrics use the retrieved commit sample. "
        "Contributor contribution counts and weekly GitHub "
        "activity statistics are separate GitHub calculations."
    )

    st.divider()

    # WEEKLY COMMIT ACTIVITY

    st.subheader("Weekly Commit Activity")

    if history["weekly_activity_available"]:

        weekly_data = history["weekly_activity"]

        if weekly_data:

            weekly_df = pd.DataFrame(weekly_data)

            weekly_df["week"] = pd.to_datetime(
                weekly_df["week"]
            )

            fig = px.line(
                weekly_df,
                x="week",
                y="total",
                markers=True,
                title="Weekly Commit Frequency",
                labels={
                    "week": "Week",
                    "total": "Commits"
                }
            )

            fig.update_layout(height=420)

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.metric(
                "Total Commits in Activity Period",
                f"{weekly_df['total'].sum():,}"
            )

        else:

            st.info("No weekly activity data available.")

    else:

        st.info(history["weekly_activity_message"])

    st.divider()

    # MONTHLY COMMIT ACTIVITY

    st.subheader("Monthly Development Activity")

    monthly_data = history["monthly_activity"]

    if monthly_data:

        monthly_df = pd.DataFrame(
            list(monthly_data.items()),
            columns=["Month", "Commits"]
        )

        monthly_df = monthly_df.sort_values("Month")

        fig = px.bar(
            monthly_df,
            x="Month",
            y="Commits",
            title="Monthly Commits (Retrieved Sample)",
            text="Commits"
        )

        fig.update_layout(height=400)

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    else:

        st.info("No monthly commit data available.")

    st.divider()

    # CONTRIBUTOR ANALYSIS

    st.subheader("Contributor Analysis")

    contributors = history["contributors"]

    if contributors:

        contributor_df = pd.DataFrame(contributors)

        total_contributions = contributor_df[
            "contributions"
        ].sum()

        contributor_df["Contribution Share (%)"] = (
            contributor_df["contributions"]
            / total_contributions * 100
        ).round(2) if total_contributions else 0

        contributor_col1, contributor_col2 = st.columns(2)

        with contributor_col1:

            st.metric(
                "Identified Contributors",
                len(contributors)
            )

        with contributor_col2:

            st.metric(
                "Total GitHub Contributions",
                f"{total_contributions:,}"
            )

        fig = px.bar(
            contributor_df.head(10).sort_values(
                "contributions"
            ),
            x="contributions",
            y="username",
            orientation="h",
            title="Top 10 Contributors",
            text="contributions"
        )

        fig.update_layout(height=450)

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            contributor_df[
                [
                    "username",
                    "contributions",
                    "Contribution Share (%)",
                    "type"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No contributor information available.")

    st.divider()

    # BRANCH ANALYSIS

    st.subheader("Branch Analysis")

    branches = history["branches"]

    if branches:

        branch_df = pd.DataFrame(branches)

        st.metric(
            "Total Branches",
            len(branches)
        )

        st.dataframe(
            branch_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No branch information available.")

    st.divider()

    # RECENT COMMITS

    st.subheader("Recent Commit History")

    recent_commits = history["recent_commits"]

    if recent_commits:

        commits_df = pd.DataFrame(recent_commits)

        commits_df = commits_df.rename(
            columns={
                "sha": "Commit ID",
                "message": "Commit Message",
                "author": "Author",
                "date": "Date"
            }
        )

        st.dataframe(
            commits_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No commit history available.")

    # RAW HISTORY DATA

    with st.expander("View Complete Git History JSON"):

        st.json(history)



# ==========================================
# ISSUES AND PULL REQUEST ANALYSIS
# ==========================================

if "repository_data" in st.session_state:

    st.divider()

    st.header("🔀 Issues & Pull Request Intelligence")

    st.write(
        "Analyze project collaboration, issue resolution, "
        "pull request activity and development discussions."
    )

    if st.button(
        "Analyze Issues & Pull Requests",
        type="primary",
        use_container_width=True
    ):

        repository = st.session_state["repository_data"]

        with st.spinner(
            "Collecting issues and pull request information..."
        ):

            try:

                results = analyze_issues_and_prs(
                    owner=repository["owner"],
                    repo=repository["name"]
                )

                st.session_state["issues_pr_analysis"] = results

                st.success(
                    "Issues and Pull Request analysis completed!"
                )

            except Exception as error:

                st.error(
                    f"Issues and PR analysis failed: {error}"
                )


# ==========================================
# DISPLAY ISSUE AND PR RESULTS
# ==========================================

if "issues_pr_analysis" in st.session_state:

    results = st.session_state["issues_pr_analysis"]

    issues = results["issues"]
    prs = results["pull_requests"]

    # --------------------------------------
    # ISSUE OVERVIEW
    # --------------------------------------

    st.subheader("Issue Overview")

    issue_col1, issue_col2, issue_col3 = st.columns(3)

    issue_col1.metric(
        "Issues Retrieved",
        issues["total_retrieved"]
    )

    issue_col2.metric(
        "Open Issues",
        issues["open_count"]
    )

    issue_col3.metric(
        "Closed Issues",
        issues["closed_count"]
    )

    if issues["is_sample_limited"]:

        st.warning(
            "Issue results reached the 500-record retrieval limit. "
            "Issue statistics and trends represent the retrieved sample."
        )

    st.caption(
        "Pull requests are excluded from issue statistics. "
        "Results are based on the latest retrieved records."
    )

    if issues["average_resolution_days"] is not None:

        st.metric(
            "Average Issue Resolution Time",
            f"{issues['average_resolution_days']} days"
        )

    else:

        st.info(
            "Insufficient closed issue data to calculate resolution time."
        )

    st.divider()

    # --------------------------------------
    # ISSUE LABEL ANALYSIS
    # --------------------------------------

    st.subheader("Issue Categorization")

    label_data = issues["label_distribution"]

    if label_data:

        label_df = pd.DataFrame(
            list(label_data.items()),
            columns=["Label", "Issue Count"]
        )

        label_df = label_df.sort_values(
            "Issue Count",
            ascending=False
        )

        fig = px.bar(
            label_df.head(15).sort_values("Issue Count"),
            x="Issue Count",
            y="Label",
            orientation="h",
            title="Top 15 Issue Labels",
            text="Issue Count"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    else:

        st.info("No issue labels were found in the retrieved sample.")

    st.divider()

    # --------------------------------------
    # ISSUE CREATION AND CLOSURE TRENDS
    # --------------------------------------

    st.subheader("Issue Activity Trends")

    issue_created = issues["monthly_created"]
    issue_closed = issues["monthly_closed"]

    issue_months = sorted(
        set(issue_created) | set(issue_closed)
    )

    if issue_months:

        issue_trend_df = pd.DataFrame({
            "Month": issue_months,
            "Created": [
                issue_created.get(month, 0)
                for month in issue_months
            ],
            "Closed": [
                issue_closed.get(month, 0)
                for month in issue_months
            ]
        })

        fig = px.bar(
            issue_trend_df,
            x="Month",
            y=["Created", "Closed"],
            barmode="group",
            title="Monthly Issues Created vs Closed"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    else:

        st.info("Issue trend data is unavailable.")

    st.divider()

    # --------------------------------------
    # PULL REQUEST OVERVIEW
    # --------------------------------------

    st.subheader("Pull Request Overview")

    pr_col1, pr_col2, pr_col3, pr_col4 = st.columns(4)

    pr_col1.metric(
        "PRs Retrieved",
        prs["total_retrieved"]
    )

    pr_col2.metric(
        "Open PRs",
        prs["open_count"]
    )

    pr_col3.metric(
        "Merged PRs",
        prs["merged_count"]
    )

    pr_col4.metric(
        "Closed Unmerged PRs",
        prs["unmerged_closed_count"]
    )

    if prs["is_sample_limited"]:

        st.warning(
            "Pull request results reached the 500-record retrieval limit. "
            "Statistics represent the retrieved sample."
        )

    st.metric(
        "PR Merge Rate",
        f"{prs['merge_rate']}%",
        help=(
            "Merged PRs divided by all closed PRs "
            "in the retrieved sample."
        )
    )

    if prs["average_merge_days"] is not None:

        st.metric(
            "Average Time to Merge",
            f"{prs['average_merge_days']} days"
        )

    else:

        st.info(
            "Insufficient merged PR data to calculate average merge time."
        )

    st.divider()

    # --------------------------------------
    # PR ACTIVITY TRENDS
    # --------------------------------------

    st.subheader("Pull Request Activity")

    pr_created = prs["monthly_created"]
    pr_merged = prs["monthly_merged"]

    pr_months = sorted(
        set(pr_created) | set(pr_merged)
    )

    if pr_months:

        pr_trend_df = pd.DataFrame({
            "Month": pr_months,
            "Created": [
                pr_created.get(month, 0)
                for month in pr_months
            ],
            "Merged": [
                pr_merged.get(month, 0)
                for month in pr_months
            ]
        })

        fig = px.bar(
            pr_trend_df,
            x="Month",
            y=["Created", "Merged"],
            barmode="group",
            title="Monthly PR Creation vs Merging"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    else:

        st.info("No pull request trend data available.")

    st.divider()

    # --------------------------------------
    # MOST ACTIVE ISSUE DISCUSSIONS
    # --------------------------------------

    st.subheader("Most Active Issue Discussions")

    active_issues = issues["most_commented"]

    if active_issues:

        active_issue_df = pd.DataFrame([
            {
                "Issue": f"#{item['number']}",
                "Title": item["title"],
                "Author": item["author"],
                "Comments": item["comments"],
                "URL": item["url"]
            }
            for item in active_issues
        ])

        st.dataframe(
            active_issue_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "URL": st.column_config.LinkColumn(
                    "Open Issue",
                    display_text="View"
                )
            }
        )

    else:

        st.info("No issue discussions available.")

    st.divider()

    # --------------------------------------
    # MOST ACTIVE PULL REQUEST DISCUSSIONS
    # --------------------------------------

    st.subheader("Most Active Pull Request Discussions")

    active_prs = prs["most_commented"]

    if active_prs:

        active_pr_df = pd.DataFrame([
            {
                "PR": f"#{item['number']}",
                "Title": item["title"],
                "Author": item["author"],
                "Comments": item["comments"],
                "Review Comments": item["review_comments"],
                "URL": item["url"]
            }
            for item in active_prs
        ])

        st.dataframe(
            active_pr_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "URL": st.column_config.LinkColumn(
                    "Open Pull Request",
                    display_text="View"
                )
            }
        )

    else:

        st.info("No pull request discussions available.")

    # --------------------------------------
    # RAW ANALYSIS DATA
    # --------------------------------------

    with st.expander("View Complete Issues & PR JSON"):

        st.json(results)



# ==========================================
# ADVANCED CODE QUALITY ANALYSIS
# ==========================================

if "repository_data" in st.session_state:

    st.divider()

    st.header("🧠 Advanced Code Quality Analysis")

    st.write(
        "Examine code complexity, maintainability, "
        "potential code smells and duplication."
    )

    if st.button(
        "Analyze Code Quality",
        type="primary",
        use_container_width=True
    ):

        repository = st.session_state["repository_data"]

        with st.spinner(
            "Analyzing source code quality..."
        ):

            try:

                quality = analyze_code_quality(
                    owner=repository["owner"],
                    repo=repository["name"],
                    branch=repository["default_branch"]
                )

                st.session_state["quality_analysis"] = quality

                st.success(
                    "Code quality analysis completed!"
                )

            except Exception as error:

                st.error(
                    f"Code quality analysis failed: {error}"
                )


# ==========================================
# DISPLAY QUALITY RESULTS
# ==========================================

if "quality_analysis" in st.session_state:

    quality = st.session_state["quality_analysis"]

    st.subheader("Code Quality Overview")

    # --------------------------------------
    # SUMMARY METRICS
    # --------------------------------------

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Python Files Analyzed",
        quality["python_files_analyzed"]
    )

    col2.metric(
        "Total Functions",
        quality["total_functions"]
    )

    col3.metric(
        "Total Classes",
        quality["total_classes"]
    )

    col4.metric(
        "Source Files Analyzed",
        quality["source_files_analyzed"]
    )

    st.divider()

    # --------------------------------------
    # COMPLEXITY ANALYSIS
    # --------------------------------------

    st.subheader("Cyclomatic Complexity Analysis")

    complexity = quality[
        "average_cyclomatic_complexity"
    ]

    if complexity is not None:

        st.metric(
            "Average Cyclomatic Complexity",
            complexity
        )

        st.caption(
            "Calculated across Radon-analyzed Python "
            "functions, methods and classes."
        )

    else:

        st.info(
            "No valid Python complexity measurements available."
        )

    high_complexity = quality["high_complexity_blocks"]

    st.write(
        f"**High-complexity blocks detected:** "
        f"{len(high_complexity)}"
    )

    if high_complexity:

        complexity_df = pd.DataFrame(high_complexity)

        complexity_df = complexity_df.sort_values(
            "complexity",
            ascending=False
        )

        fig = px.bar(
            complexity_df.head(15),
            x="complexity",
            y="name",
            color="rank",
            orientation="h",
            hover_data=["file", "start_line", "end_line"],
            title="Top 15 High-Complexity Blocks"
        )

        fig.update_layout(height=500)

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            complexity_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.success(
            "No blocks reached the configured complexity threshold."
        )

    st.divider()

    # --------------------------------------
    # MAINTAINABILITY ANALYSIS
    # --------------------------------------

    st.subheader("Maintainability Analysis")

    maintainability = quality[
        "average_maintainability_index"
    ]

    if maintainability is not None:

        st.metric(
            "Average Maintainability Index",
            maintainability,
            help="Radon's maintainability index on a 0–100 scale."
        )

        maintainability_data = []

        for item in quality["maintainability_details"]:

            score = item["maintainability_index"]

            if score is not None:

                maintainability_data.append({
                    "File": item["file"],
                    "Maintainability Index": score
                })

        if maintainability_data:

            maintainability_df = pd.DataFrame(
                maintainability_data
            )

            fig = px.bar(
                maintainability_df.sort_values(
                    "Maintainability Index",
                    ascending=True
                ).head(20),
                x="Maintainability Index",
                y="File",
                orientation="h",
                title="Maintainability Index by Python File",
                range_x=[0, 100]
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.dataframe(
                maintainability_df.sort_values(
                    "Maintainability Index"
                ),
                use_container_width=True,
                hide_index=True
            )

    else:

        st.info(
            "Maintainability metrics are unavailable."
        )

    st.divider()

    # --------------------------------------
    # FUNCTION AND CLASS ANALYSIS
    # --------------------------------------

    st.subheader("Function & Class Analysis")

    function_col1, function_col2 = st.columns(2)

    with function_col1:

        st.metric(
            "Long Functions",
            len(quality["long_functions"])
        )

    with function_col2:

        st.metric(
            "Potential Code Smells",
            len(quality["code_smells"])
        )

    if quality["long_functions"]:

        st.write("**Long Functions**")

        long_function_df = pd.DataFrame(
            quality["long_functions"]
        )

        st.dataframe(
            long_function_df[
                [
                    "file",
                    "name",
                    "length",
                    "start_line",
                    "end_line"
                ]
            ],
            use_container_width=True,
            hide_index=True
        )

    else:

        st.success("No functions exceeded the configured length threshold.")

    st.divider()

    # --------------------------------------
    # CODE SMELL DETECTION
    # --------------------------------------

    st.subheader("Potential Code Smells")

    code_smells = quality["code_smells"]

    if code_smells:

        smell_df = pd.DataFrame(code_smells)

        smell_counts = (
            smell_df["type"]
            .value_counts()
            .reset_index()
        )

        smell_counts.columns = [
            "Code Smell",
            "Count"
        ]

        fig = px.bar(
            smell_counts,
            x="Code Smell",
            y="Count",
            title="Detected Code Smell Categories"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            smell_df,
            use_container_width=True,
            hide_index=True
        )

        st.warning(
            "These are static analysis warnings, not confirmed "
            "bugs or security vulnerabilities. Review each finding."
        )

    else:

        st.success("No configured code smells were detected.")

    st.divider()

    # --------------------------------------
    # DUPLICATION ANALYSIS
    # --------------------------------------

    st.subheader("Code Duplication Analysis")

    duplication = quality["duplicate_analysis"]

    duplicate_col1, duplicate_col2 = st.columns(2)

    duplicate_col1.metric(
        "Duplicate Groups",
        duplication["duplicate_group_count"]
    )

    duplicate_col2.metric(
        "Windows Processed",
        duplication["windows_processed"]
    )

    duplicate_groups = duplication["duplicate_groups"]

    if duplicate_groups:

        for index, group in enumerate(
            duplicate_groups,
            start=1
        ):

            with st.expander(
                f"Duplicate Group {index} — "
                f"{group['occurrences']} occurrences"
            ):

                st.write(
                    f"Repeated block: {group['lines']} lines"
                )

                st.write("**Locations:**")

                for location in group["locations"]:

                    st.code(
                        f"{location['file']} "
                        f"(Lines {location['start_line']}"
                        f"-{location['end_line']})"
                    )

                st.write("**Code sample:**")

                st.code(
                    "\n".join(group["sample"])
                )

    else:

        st.info(
            "No repeated code blocks were identified "
            "by the configured heuristic."
        )

    st.caption(
        "Duplicate detection compares exact normalized "
        "line sequences and does not establish semantic duplication."
    )

    st.divider()

    # --------------------------------------
    # ANALYSIS LIMITATIONS
    # --------------------------------------

    st.subheader("Analysis Coverage & Limitations")

    coverage_col1, coverage_col2 = st.columns(2)

    with coverage_col1:

        st.metric(
            "Large Files Skipped",
            quality["skipped_large_files"]
        )

        st.metric(
            "Binary Files Skipped",
            quality["skipped_binary_files"]
        )

    with coverage_col2:

        st.metric(
            "Python Files with Parse Errors",
            quality["python_files_with_parse_errors"]
        )

    for limitation in quality["limitations"]:

        st.caption(f"• {limitation}")

    # --------------------------------------
    # RAW RESULTS
    # --------------------------------------

    with st.expander("View Complete Code Quality JSON"):

        st.json(quality)




