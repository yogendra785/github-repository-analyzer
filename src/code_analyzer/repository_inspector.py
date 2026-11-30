
import io
import json
import re
import stat
import zipfile
from collections import Counter
from pathlib import PurePosixPath
from urllib.parse import quote

import requests

from src.github_analyzer.github_api import (
    GITHUB_API_BASE,
    get_github_headers,
    GitHubAPIError
)


# -------------------------------------------------
# CONFIGURATION
# -------------------------------------------------

MAX_ARCHIVE_SIZE = 50 * 1024 * 1024
MAX_UNCOMPRESSED_SIZE = 100 * 1024 * 1024
MAX_FILE_SIZE = 1024 * 1024
MAX_FILES = 10000
LARGE_FILE_THRESHOLD = 100 * 1024

IGNORED_DIRECTORIES = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    ".idea",
    ".vscode",
    "dist",
    "build",
    ".next",
    "coverage",
    "site-packages",
    ".tox"
}

LANGUAGE_EXTENSIONS = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".cpp": "C++",
    ".cc": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".dart": "Dart",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".r": "R",
    ".m": "Objective-C",
    ".scala": "Scala",
    ".vue": "Vue",
    ".svelte": "Svelte"
}

DEPENDENCY_FILES = {
    "requirements.txt",
    "pyproject.toml",
    "pipfile",
    "pipfile.lock",
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "cargo.toml",
    "go.mod",
    "composer.json",
    "gemfile",
    "gemfile.lock"
}


# -------------------------------------------------
# DOWNLOAD REPOSITORY ARCHIVE
# -------------------------------------------------

def download_repository_archive(owner, repo, branch):
    """
    Download repository ZIP archive from GitHub.

    The archive is kept in memory.
    It is never extracted onto the filesystem.
    """

    endpoint = (
        f"{GITHUB_API_BASE}/repos/"
        f"{quote(owner, safe='')}/"
        f"{quote(repo, safe='')}/zipball/"
        f"{quote(branch, safe='')}"
    )

    try:
        response = requests.get(
            endpoint,
            headers=get_github_headers(),
            stream=True,
            timeout=(10, 60)
        )

        if response.status_code == 404:
            raise GitHubAPIError(
                "Repository archive not found. "
                "Check repository permissions and branch."
            )

        if response.status_code == 403:
            raise GitHubAPIError(
                "GitHub rate limit exceeded or archive access denied."
            )

        if response.status_code == 401:
            raise GitHubAPIError(
                "GitHub authentication failed."
            )

        response.raise_for_status()

        declared_size = response.headers.get("Content-Length")

        if declared_size:
            if int(declared_size) > MAX_ARCHIVE_SIZE:
                raise GitHubAPIError(
                    "Repository archive exceeds the 50 MB limit."
                )

        archive_data = io.BytesIO()
        downloaded = 0

        for chunk in response.iter_content(chunk_size=8192):

            if not chunk:
                continue

            downloaded += len(chunk)

            if downloaded > MAX_ARCHIVE_SIZE:
                raise GitHubAPIError(
                    "Repository archive exceeds the 50 MB limit."
                )

            archive_data.write(chunk)

        return archive_data.getvalue()

    except requests.exceptions.Timeout:
        raise GitHubAPIError(
            "Repository download timed out."
        )

    except requests.exceptions.ConnectionError:
        raise GitHubAPIError(
            "Unable to connect to GitHub."
        )

    except requests.exceptions.HTTPError as error:
        raise GitHubAPIError(
            f"GitHub archive download failed: {error}"
        )


# -------------------------------------------------
# DEPENDENCY EXTRACTION
# -------------------------------------------------

def extract_dependencies(filename, content):
    """
    Extract direct dependencies from common
    dependency configuration files.
    """

    dependencies = set()

    try:

        if filename == "requirements.txt":

            for line in content.splitlines():

                line = line.strip()

                if not line or line.startswith("#"):
                    continue

                if line.startswith(("-", "--")):
                    continue

                match = re.match(
                    r"^([A-Za-z0-9_.-]+)",
                    line
                )

                if match:
                    dependencies.add(match.group(1))

        elif filename == "package.json":

            data = json.loads(content)

            for section in (
                "dependencies",
                "devDependencies",
                "peerDependencies"
            ):

                dependencies.update(
                    data.get(section, {}).keys()
                )

        elif filename == "pyproject.toml":

            try:
                import tomllib
            except ImportError:
                tomllib = __import__("tomli")

            data = tomllib.loads(content)

            project_dependencies = (
                data.get("project", {}).get("dependencies", [])
            )

            for dependency in project_dependencies:

                match = re.match(
                    r"^([A-Za-z0-9_.-]+)",
                    dependency
                )

                if match:
                    dependencies.add(match.group(1))

            poetry_dependencies = (
                data.get("tool", {})
                .get("poetry", {})
                .get("dependencies", {})
            )

            dependencies.update(
                name for name in poetry_dependencies
                if name.lower() != "python"
            )

    except (ValueError, TypeError, KeyError, ImportError):
        pass

    return dependencies


# -------------------------------------------------
# REPOSITORY INSPECTION
# -------------------------------------------------

def analyze_repository_code(owner, repo, branch):
    """
    Analyze repository structure, source files,
    programming languages, LOC and dependencies.

    Returns structured analysis data.
    """

    archive_data = download_repository_archive(
        owner,
        repo,
        branch
    )

    try:
        archive = zipfile.ZipFile(
            io.BytesIO(archive_data)
        )

    except zipfile.BadZipFile:
        raise GitHubAPIError(
            "Downloaded repository archive is invalid."
        )

    total_files = 0
    source_files = 0
    total_lines = 0
    total_uncompressed_size = 0

    directories = set()

    extension_counts = Counter()
    language_file_counts = Counter()
    language_lines = Counter()

    dependency_files = set()
    dependencies = set()

    large_files = []

    readme_found = False
    documentation_found = False

    processed_files = 0

    try:

        for info in archive.infolist():

            if info.is_dir():
                continue

            # Ignore symbolic links.
            mode = info.external_attr >> 16

            if stat.S_ISLNK(mode):
                continue

            path = PurePosixPath(info.filename)

            if path.is_absolute() or ".." in path.parts:
                continue

            # GitHub archives contain a top-level folder.
            parts = path.parts[1:]

            if not parts:
                continue

            if any(
                part.lower() in IGNORED_DIRECTORIES
                for part in parts
            ):
                continue

            if info.file_size < 0:
                continue

            total_uncompressed_size += info.file_size

            if total_uncompressed_size > MAX_UNCOMPRESSED_SIZE:
                raise GitHubAPIError(
                    "Repository expanded size exceeds the 100 MB limit."
                )

            if processed_files >= MAX_FILES:
                raise GitHubAPIError(
                    "Repository contains too many files. "
                    "Maximum supported files: 10,000."
                )

            processed_files += 1
            total_files += 1

            filename = parts[-1]
            extension = PurePosixPath(filename).suffix.lower()

            if not extension:
                extension = "[no extension]"

            extension_counts[extension] += 1

            # Track directory structure.
            for index in range(1, len(parts)):

                directories.add(
                    "/".join(parts[:index])
                )

            filename_lower = filename.lower()

            if filename_lower.startswith("readme"):
                readme_found = True

            if (
                "docs" in [part.lower() for part in parts[:-1]]
                or filename_lower in {
                    "contributing.md",
                    "documentation.md"
                }
            ):
                documentation_found = True

            # Dependency configuration files.
            if filename_lower in DEPENDENCY_FILES:

                dependency_files.add(
                    "/".join(parts)
                )

            # Only inspect reasonably sized files.
            if info.file_size > MAX_FILE_SIZE:
                continue

            try:

                with archive.open(info) as file:
                    raw_content = file.read(
                        MAX_FILE_SIZE + 1
                    )

                if len(raw_content) > MAX_FILE_SIZE:
                    continue

            except (OSError, RuntimeError, zipfile.BadZipFile):
                continue

            # Binary files should not be treated as source code.
            if b"\x00" in raw_content:
                continue

            try:
                content = raw_content.decode("utf-8")

            except UnicodeDecodeError:
                continue

            if extension not in LANGUAGE_EXTENSIONS:
                # Parse supported dependency formats.
                if filename_lower in {
                    "requirements.txt",
                    "package.json",
                    "pyproject.toml"
                }:

                    dependencies.update(
                        extract_dependencies(
                            filename_lower,
                            content
                        )
                    )

                continue

            language = LANGUAGE_EXTENSIONS[extension]

            source_files += 1

            lines = content.splitlines()

            line_count = len(lines)

            total_lines += line_count

            language_file_counts[language] += 1
            language_lines[language] += line_count

            if info.file_size >= LARGE_FILE_THRESHOLD:

                large_files.append({
                    "file": "/".join(parts),
                    "size_kb": round(
                        info.file_size / 1024, 2
                    ),
                    "lines": line_count
                })

    except zipfile.BadZipFile:
        raise GitHubAPIError(
            "Repository archive could not be read safely."
        )

    finally:
        archive.close()

    # Language distribution by source-file count.
    total_source_files = sum(language_file_counts.values())

    language_distribution = {}

    for language, count in language_file_counts.items():

        language_distribution[language] = round(
            (count / total_source_files) * 100, 2
        )

    # Language distribution by lines of code.
    language_loc_distribution = {}

    for language, count in language_lines.items():

        percentage = (
            (count / total_lines) * 100
            if total_lines else 0
        )

        language_loc_distribution[language] = round(
            percentage, 2
        )

    large_files.sort(
        key=lambda item: item["size_kb"],
        reverse=True
    )

    return {
        "total_files": total_files,
        "total_directories": len(directories),
        "source_files": source_files,
        "total_lines_of_code": total_lines,
        "file_type_distribution": dict(extension_counts),
        "language_file_distribution": language_distribution,
        "language_loc_distribution": language_loc_distribution,
        "language_file_counts": dict(language_file_counts),
        "language_lines": dict(language_lines),
        "large_files": large_files[:20],
        "dependency_files": sorted(dependency_files),
        "dependencies": sorted(dependencies),
        "dependency_count": len(dependencies),
        "readme_present": readme_found,
        "documentation_present": documentation_found,
        "directories": sorted(directories)[:100],
        "archive_size_mb": round(
            len(archive_data) / (1024 * 1024), 2
        )
    }
