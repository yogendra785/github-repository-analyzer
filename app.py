
import streamlit as st
import pandas as pd
import plotly.express as px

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


# -------------------------------
# APPLICATION HEADER
# -------------------------------

st.title("🐙 GitHub Repository Analyzer")

st.markdown(
    "Analyze software repositories and understand "
    "their structure, technologies and development activity."
)

st.divider()


# -------------------------------
# REPOSITORY INPUT
# -------------------------------

st.subheader("Analyze a Repository")

repository_url = st.text_input(
    "GitHub Repository URL",
    placeholder="https://github.com/psf/requests"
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
