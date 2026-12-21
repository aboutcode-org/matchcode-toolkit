#
# Copyright (c) nexB Inc. and others. All rights reserved.
# ScanCode is a trademark of nexB Inc.
# SPDX-License-Identifier: Apache-2.0
# See http://www.apache.org/licenses/LICENSE-2.0 for the license text.
# See https://github.com/aboutcode-org/matchcode-toolkit for support or download.
# See https://aboutcode.org for more information about nexB OSS projects.
#

import importlib

from tree_sitter import Language
from tree_sitter import Parser
from typecode.contenttype import Type


class TreeSitterWheelNotInstalled(Exception):
    pass


TS_LANGUAGE_CONF = {
    "C": {
        "wheel": "tree_sitter_c",
        "identifiers": ["identifier"],
        "comments": ["comment"],
    },
    "C++": {
        "wheel": "tree_sitter_cpp",
        "identifiers": ["identifier"],
        "comments": ["comment"],
    },
    "Go": {
        "wheel": "tree_sitter_go",
        "identifiers": ["identifier"],
        "comments": ["comment"],
    },
    "Java": {
        "wheel": "tree_sitter_java",
        "identifiers": ["identifier"],
        "comments": ["comment", "block_comment", "line_comment"],
    },
    "JavaScript": {
        "wheel": "tree_sitter_javascript",
        "identifiers": ["identifier"],
        "comments": ["comment"],
    },
    "Python": {
        "wheel": "tree_sitter_python",
        "identifiers": ["identifier"],
        "comments": ["comment"],
    },
    "Rust": {
        "wheel": "tree_sitter_rust",
        "identifiers": ["identifier"],
        "comments": ["comment", "block_comment", "line_comment"],
    },
}


def get_parser(location):
    """
    Get the appropriate tree-sitter parser and grammar config for
    file at location.
    """
    file_type = Type(location)
    language = file_type.programming_language

    if not language or language not in TS_LANGUAGE_CONF:
        return

    language_info = TS_LANGUAGE_CONF[language]
    wheel = language_info["wheel"]

    try:
        grammar = importlib.import_module(wheel)
    except ModuleNotFoundError:
        raise TreeSitterWheelNotInstalled(f"{wheel} package is not installed")

    parser = Parser(language=Language(grammar.language()))

    return parser, language_info


def add_to_mutation_index(node, mutation_index):
    if content := node.text.decode("utf-8", errors="replace"):
        end_point = node.end_point
        start_point = node.start_point
        mutation_index[(end_point.row, end_point.column)] = {
            "type": node.type,
            "content": content,
            "start_point": (start_point.row, start_point.column),
            "start_byte": node.start_byte,
            "end_byte": node.end_byte,
        }


def traverse(node, language_info, mutation_index):
    """
    Recursively traverse the parse tree node and create mutation index.

    Mutation index contains the start, end coordinates and where mutations
    is to be applied, along with the type of mutation. Each mutation entry
    is keyed by a tuple containing the end coordinates.
    """
    if node.type in language_info.get("identifiers") or node.type in language_info.get("comments"):
        add_to_mutation_index(node=node, mutation_index=mutation_index)

    for child in node.children:
        traverse(child, language_info, mutation_index)


def apply_mutation(source, start_byte, end_byte, start_row, replacement):
    """Mutate tokens between start and end bytes with replacement bytes."""
    modified_source = source[:start_byte] + replacement + source[end_byte:]
    # Split on "\n" only, as tree-sitter does to count the rows
    modified_lines = modified_source.split(b"\n")

    # Remove empty comment lines.
    start_line = modified_lines[start_row].decode("utf-8", errors="replace")
    if not replacement and not start_line.strip():
        del modified_lines[start_row]

    return b"\n".join(modified_lines)


def get_stem_code(location):
    """
    Return the stemmed code for the code file at the specified `location`.

    Parse the code using tree-sitter, create a mutation index for tokens that
    need to be replaced or removed, and apply these mutations bottom-up to
    generate the stemmed code.
    """
    parser_result = get_parser(location)
    if not parser_result:
        return

    with open(location, "rb") as f:
        source = f.read()
    mutations = {}
    parser, language_info = parser_result
    tree = parser.parse(source)
    traverse(tree.root_node, language_info, mutations)

    # Apply mutations bottom-up
    mutations = dict(sorted(mutations.items(), reverse=True))
    # Ensure the text always ends with a newline character.
    source = source.rstrip(b"\n") + b"\n"

    # tree-sitter positions are byte offsets: mutate the bytes, decode at the end
    for value in mutations.values():
        source = apply_mutation(
            source=source,
            start_byte=value["start_byte"],
            end_byte=value["end_byte"],
            start_row=value["start_point"][0],
            replacement=(b"idf" if value["type"] == "identifier" else b""),
        )
    return source.decode("utf-8", errors="replace")
