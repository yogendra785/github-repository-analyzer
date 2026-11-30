
import ast
import io
import re
import stat
import zipfile

from collections import defaultdict
from pathlib import PurePosixPath

from radon.complexity import cc_visit, cc_rank
from radon.metrics import mi_visit

from src.code_analyzer.repository_inspector import (
    download_repository_archive,
    IGNORED_DIRECTORIES,
    MAX_ARCHIVE_SIZE,
    MAX_UNCOMPRESSED_SIZE,
    MAX_FILE_SIZE,
    MAX_FILES,
    LANGUAGE_EXTENSIONS
)


# -------------------------------------------------
# CONFIGURATION
# -------------------------------------------------

LONG_FUNCTION_THRESHOLD = 50
TOO_MANY_ARGUMENTS_THRESHOLD = 5
HIGH_COMPLEXITY_THRESHOLD = 10

DUPLICATE_BLOCK_SIZE = 8
MAX_DUPLICATE_WINDOWS = 20000

COMMENT_PREFIXES = (
    "#",
    "//",
    "/*",
    "*",
    "<!--"
)


# -------------------------------------------------
# PYTHON AST ANALYSIS
# -------------------------------------------------

def analyze_python_structure(content):
    """
    Analyze Python functions, classes and selected
    potentially problematic coding patterns.
    """

    try:
        tree = ast.parse(content)

    except (SyntaxError, ValueError, TypeError):
        return {
            "parse_success": False,
            "functions": [],
            "classes": [],
            "code_smells": [],
            "long_functions": [],
            "complex_functions": [],
            "function_count": 0,
            "class_count": 0
        }

    functions = []
    classes = []
    code_smells = []
    long_functions = []

    for node in ast.walk(tree):

        # ---------------------------------
        # FUNCTION ANALYSIS
        # ---------------------------------

        if isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef)
        ):

            end_line = getattr(
                node,
                "end_lineno",
                node.lineno
            )

            function_length = (
                end_line - node.lineno + 1
            )

            positional_arguments = (
                len(node.args.posonlyargs)
                + len(node.args.args)
                + len(node.args.kwonlyargs)
            )

            argument_names = [
                arg.arg
                for arg in (
                    node.args.posonlyargs
                    + node.args.args
                )
            ]

            if argument_names and argument_names[0] in (
                "self",
                "cls"
            ):
                positional_arguments -= 1

            function_info = {
                "name": node.name,
                "start_line": node.lineno,
                "end_line": end_line,
                "length": function_length,
                "arguments": positional_arguments,
                "is_async": isinstance(
                    node,
                    ast.AsyncFunctionDef
                )
            }

            functions.append(function_info)

            if function_length > LONG_FUNCTION_THRESHOLD:

                long_functions.append(function_info)

                code_smells.append({
                    "type": "Long Function",
                    "location": node.name,
                    "line": node.lineno,
                    "description": (
                        f"Function contains {function_length} "
                        "lines. Consider reviewing its responsibilities."
                    )
                })

            if (
                positional_arguments
                > TOO_MANY_ARGUMENTS_THRESHOLD
            ):

                code_smells.append({
                    "type": "Too Many Arguments",
                    "location": node.name,
                    "line": node.lineno,
                    "description": (
                        f"Function has {positional_arguments} "
                        "arguments."
                    )
                })

        # ---------------------------------
        # CLASS ANALYSIS
        # ---------------------------------

        elif isinstance(node, ast.ClassDef):

            end_line = getattr(
                node,
                "end_lineno",
                node.lineno
            )

            class_methods = [
                item for item in node.body
                if isinstance(
                    item,
                    (
                        ast.FunctionDef,
                        ast.AsyncFunctionDef
                    )
                )
            ]

            classes.append({
                "name": node.name,
                "start_line": node.lineno,
                "end_line": end_line,
                "length": end_line - node.lineno + 1,
                "method_count": len(class_methods)
            })

        # ---------------------------------
        # DANGEROUS DYNAMIC EXECUTION
        # ---------------------------------

        elif isinstance(node, ast.Call):

            if (
                isinstance(node.func, ast.Name)
                and node.func.id in ("eval", "exec")
            ):

                code_smells.append({
                    "type": "Dynamic Execution",
                    "location": node.func.id,
                    "line": node.lineno,
                    "description": (
                        f"Use of {node.func.id}() requires "
                        "careful security review."
                    )
                })

        # ---------------------------------
        # BARE EXCEPTIONS
        # ---------------------------------

        elif isinstance(node, ast.ExceptHandler):

            if node.type is None:

                code_smells.append({
                    "type": "Bare Exception",
                    "location": "Exception handler",
                    "line": node.lineno,
                    "description": (
                        "Bare except clause can hide unexpected errors."
                    )
                })

    return {
        "parse_success": True,
        "functions": functions,
        "classes": classes,
        "code_smells": code_smells,
        "long_functions": long_functions,
        "function_count": len(functions),
        "class_count": len(classes)
    }


# -------------------------------------------------
# CYCLOMATIC COMPLEXITY
# -------------------------------------------------

def analyze_cyclomatic_complexity(content):
    """
    Calculate cyclomatic complexity using Radon.

    Returns individual function/class block metrics.
    """

    try:

        blocks = cc_visit(content)

        results = []

        for block in blocks:

            complexity = block.complexity

            results.append({
                "name": block.name,
                "complexity": complexity,
                "rank": cc_rank(complexity),
                "start_line": block.lineno,
                "end_line": block.endline
            })

        return results

    except (SyntaxError, ValueError, TypeError):
        return []


# -------------------------------------------------
# MAINTAINABILITY INDEX
# -------------------------------------------------

def analyze_maintainability(content):
    """
    Calculate Radon's maintainability index.

    Scores are on Radon's 0-100 scale.
    """

    try:

        score = mi_visit(
            content,
            multi=True
        )

        if score is None:
            return None

        return round(float(score), 2)

    except (SyntaxError, ValueError, TypeError):
        return None


# -------------------------------------------------
# DUPLICATE CODE DETECTION
# -------------------------------------------------

def normalize_source_line(line):
    """Normalize a source line for duplication comparison."""

    stripped = line.strip()

    if not stripped:
        return None

    if stripped.startswith(COMMENT_PREFIXES):
        return None

    return re.sub(
        r"\s+",
        " ",
        stripped
    )


def detect_duplicate_blocks(source_files):
    """
    Identify exact repeated sequences of normalized,
    non-empty, non-comment lines.

    This is a heuristic, not a full semantic clone detector.
    """

    occurrences = defaultdict(list)

    total_windows = 0

    for filename, content in source_files.items():

        lines = content.splitlines()

        normalized = [
            normalize_source_line(line)
            for line in lines
        ]

        valid_positions = [
            (index, line)
            for index, line in enumerate(normalized)
            if line is not None
        ]

        for start in range(
            len(valid_positions) - DUPLICATE_BLOCK_SIZE + 1
        ):

            if total_windows >= MAX_DUPLICATE_WINDOWS:
                break

            block = valid_positions[
                start:start + DUPLICATE_BLOCK_SIZE
            ]

            block_lines = [
                item[1] for item in block
            ]

            # Require consecutive original source lines.
            original_positions = [
                item[0] for item in block
            ]

            if any(
                original_positions[i + 1]
                != original_positions[i] + 1
                for i in range(len(original_positions) - 1)
            ):
                continue

            signature = tuple(block_lines)

            occurrences[signature].append({
                "file": filename,
                "start_line": original_positions[0] + 1,
                "end_line": original_positions[-1] + 1
            })

            total_windows += 1

        if total_windows >= MAX_DUPLICATE_WINDOWS:
            break

    duplicates = []

    for signature, locations in occurrences.items():

        unique_files = {
            item["file"] for item in locations
        }

        if len(unique_files) < 2:
            continue

        duplicates.append({
            "lines": DUPLICATE_BLOCK_SIZE,
            "occurrences": len(locations),
            "locations": locations[:10],
            "sample": list(signature[:3])
        })

    duplicates.sort(
        key=lambda item: item["occurrences"],
        reverse=True
    )

    return {
        "duplicate_groups": duplicates[:50],
        "duplicate_group_count": len(duplicates),
        "windows_processed": total_windows
    }


# -------------------------------------------------
# MAIN CODE QUALITY ANALYSIS
# -------------------------------------------------

def analyze_code_quality(owner, repo, branch):
    """
    Analyze code quality of a GitHub repository.

    Radon metrics are calculated only for Python files.
    AST metrics are also Python-specific.
    Duplicate block detection is heuristic and applies
    to supported source files.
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

        raise ValueError(
            "Repository archive is invalid."
        )

    python_metrics = []
    python_structures = []
    python_parse_errors = 0

    source_files = {}

    total_uncompressed_size = 0
    processed_files = 0
    skipped_large_files = 0
    skipped_binary_files = 0

    try:

        for info in archive.infolist():

            if info.is_dir():
                continue

            mode = info.external_attr >> 16

            if stat.S_ISLNK(mode):
                continue

            path = PurePosixPath(info.filename)

            if path.is_absolute() or ".." in path.parts:
                continue

            parts = path.parts[1:]

            if not parts:
                continue

            if any(
                part.lower() in IGNORED_DIRECTORIES
                for part in parts
            ):
                continue

            total_uncompressed_size += info.file_size

            if total_uncompressed_size > MAX_UNCOMPRESSED_SIZE:

                raise ValueError(
                    "Repository expanded size exceeds the 100 MB limit."
                )

            if processed_files >= MAX_FILES:

                raise ValueError(
                    "Repository contains too many files."
                )

            processed_files += 1

            filename = parts[-1]
            extension = PurePosixPath(filename).suffix.lower()

            if extension not in LANGUAGE_EXTENSIONS:
                continue

            if info.file_size > MAX_FILE_SIZE:

                skipped_large_files += 1
                continue

            try:

                with archive.open(info) as file:

                    raw_content = file.read(
                        MAX_FILE_SIZE + 1
                    )

                if len(raw_content) > MAX_FILE_SIZE:
                    skipped_large_files += 1
                    continue

            except (
                OSError,
                RuntimeError,
                zipfile.BadZipFile
            ):
                continue

            if b"\x00" in raw_content:

                skipped_binary_files += 1
                continue

            try:

                content = raw_content.decode("utf-8")

            except UnicodeDecodeError:

                skipped_binary_files += 1
                continue

            relative_path = "/".join(parts)

            source_files[relative_path] = content

            # Python-specific analysis.
            if extension != ".py":
                continue

            structure = analyze_python_structure(content)

            if not structure["parse_success"]:
                python_parse_errors += 1
                continue

            complexity_results = (
                analyze_cyclomatic_complexity(content)
            )

            maintainability = (
                analyze_maintainability(content)
            )

            for block in complexity_results:

                block["file"] = relative_path

            for function in structure["functions"]:

                function["file"] = relative_path

            for item in structure["classes"]:

                item["file"] = relative_path

            for smell in structure["code_smells"]:

                smell["file"] = relative_path

            python_metrics.append({
                "file": relative_path,
                "maintainability_index": maintainability,
                "complexity": complexity_results,
                "structure": structure
            })

            python_structures.append(structure)

    finally:

        archive.close()

    # ---------------------------------
    # AGGREGATE PYTHON METRICS
    # ---------------------------------

    all_complexity = []

    all_functions = []
    all_classes = []
    all_smells = []
    all_long_functions = []

    maintainability_scores = []

    for item in python_metrics:

        all_complexity.extend(item["complexity"])

        structure = item["structure"]

        all_functions.extend(structure["functions"])
        all_classes.extend(structure["classes"])
        all_smells.extend(structure["code_smells"])
        all_long_functions.extend(
            structure["long_functions"]
        )

        score = item["maintainability_index"]

        if score is not None:
            maintainability_scores.append(score)

    high_complexity = [
        item for item in all_complexity
        if item["complexity"] >= HIGH_COMPLEXITY_THRESHOLD
    ]

    average_complexity = (
        round(
            sum(
                item["complexity"]
                for item in all_complexity
            ) / len(all_complexity),
            2
        )
        if all_complexity else None
    )

    average_maintainability = (
        round(
            sum(maintainability_scores)
            / len(maintainability_scores),
            2
        )
        if maintainability_scores else None
    )

    # ---------------------------------
    # DUPLICATION ANALYSIS
    # ---------------------------------

    duplication = detect_duplicate_blocks(
        source_files
    )

    return {
        "python_files_analyzed": len(python_metrics),
        "source_files_analyzed": len(source_files),
        "python_files_with_parse_errors": python_parse_errors,
        "total_functions": len(all_functions),
        "total_classes": len(all_classes),
        "average_cyclomatic_complexity": average_complexity,
        "average_maintainability_index": average_maintainability,
        "high_complexity_blocks": high_complexity,
        "complexity_details": all_complexity,
        "maintainability_details": python_metrics,
        "long_functions": all_long_functions,
        "code_smells": all_smells,
        "duplicate_analysis": duplication,
        "skipped_large_files": skipped_large_files,
        "skipped_binary_files": skipped_binary_files,
        "limitations": [
            "Cyclomatic complexity is calculated for Python files only.",
            "Maintainability index is calculated for Python files only.",
            "AST-based function and class analysis is Python-specific.",
            "Duplicate detection uses exact normalized line sequences.",
            "Duplicate candidates require manual review.",
            "Files above the configured size limit are skipped."
        ]
    }
