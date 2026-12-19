from ai_interviewer.repository.tree_sitter_parser import (
    parse_tree_sitter_source,
    parse_tree_sitter_source_with_result,
)


def test_javascript_extracts_class_method_and_function():
    source = """
class Portfolio {
    calculateReturns(prices) {
        return prices.map(x => x);
    }
}

function calculateRisk(returns) {
    return returns.length;
}
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/portfolio.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert "Portfolio" in symbols
    assert "Portfolio.calculateReturns" in symbols
    assert "calculateRisk" in symbols

    assert symbols["Portfolio"].symbol_type == "class"
    assert symbols["Portfolio.calculateReturns"].symbol_type == "method"
    assert symbols["calculateRisk"].symbol_type == "function"


def test_java_extracts_class_and_method():
    source = """
class Portfolio {
    public double calculateReturns(double[] prices) {
        return prices.length;
    }
}
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/Portfolio.java",
        language="java",
    )

    symbols = {record.symbol: record for record in records}

    assert "Portfolio" in symbols
    assert "Portfolio.calculateReturns" in symbols
    assert symbols["Portfolio.calculateReturns"].symbol_type == "method"


def test_cpp_extracts_class_and_method():
    source = """
class Portfolio {
public:
    double calculateReturns(double prices) {
        return prices;
    }
};
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/portfolio.cpp",
        language="cpp",
    )

    symbols = {record.symbol: record for record in records}

    assert "Portfolio" in symbols
    assert "Portfolio.calculateReturns" in symbols
    assert symbols["Portfolio.calculateReturns"].symbol_type == "method"


def test_javascript_test_file_is_classified_as_test_evidence():
    source = """
function testCalculateReturns() {
    return true;
}
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="tests/portfolio.test.js",
        language="javascript",
    )

    assert records
    assert all(record.evidence_type == "test" for record in records)


def test_records_preserve_language_path_and_line_numbers():
    source = """function calculateRisk(returns) {
    return returns.length;
}
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/risk.js",
        language="javascript",
    )

    record = next(
        record for record in records
        if record.symbol == "calculateRisk"
    )

    assert record.repo == "sample"
    assert record.path == "src/risk.js"
    assert record.language == "javascript"
    assert record.start_line == 1
    assert record.end_line == 3
    assert "calculateRisk" in record.excerpt
    assert record.extraction_method == "tree_sitter"


def test_unsupported_language_is_rejected():
    try:
        parse_tree_sitter_source(
            source="some code",
            repo_name="sample",
            relative_path="src/file.rb",
            language="ruby",
        )
    except ValueError as exc:
        assert "Unsupported language" in str(exc)
    else:
        raise AssertionError("Expected unsupported language to be rejected")

def test_javascript_extracts_call_edges_with_module_and_method_scopes():
    source = """
class Portfolio {
    calculateReturns(prices) {
        return normalize(prices);
    }
}

startJob();
"""

    result = parse_tree_sitter_source_with_result(
        source=source,
        repo_name="sample",
        relative_path="src/portfolio.js",
        language="javascript",
    )

    edges = result["call_edges"]
    assert {edge["caller"] for edge in edges} == {
        "Portfolio.calculateReturns",
        "<module>",
    }
    assert {edge["callee"] for edge in edges} == {
        "normalize",
        "startJob",
    }
    assert all(edge["resolution"] == "unresolved" for edge in edges)


def test_javascript_extracts_named_arrow_function():
    source = """
const calculateRisk = (returns) => {
    return returns.length;
};
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/risk.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert "calculateRisk" in symbols
    assert symbols["calculateRisk"].symbol_type == "function"


def test_javascript_extracts_object_property_arrow_functions():
    source = """
const store = {
    getItem: (key) => data[key],
    setItem: (key, value) => { data[key] = value; }
};
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/storage.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert "getItem" in symbols
    assert "setItem" in symbols
    assert symbols["getItem"].symbol_type == "function"
    assert symbols["setItem"].symbol_type == "function"


def test_javascript_extracts_test_callback_arrow_functions():
    source = """
test("rects overlap", () => {
    assert.equal(rectsOverlap(a, b), true);
});
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="test/collide.test.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert "rects overlap" in symbols
    assert symbols["rects overlap"].symbol_type == "test"
    assert symbols["rects overlap"].evidence_type == "test"

def test_javascript_extracts_exported_configuration_constants():
    source = """
export const WIDTH = 360;
export const LIVES = 3;
export const SAFE_SECONDS = 1.5;
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="src/config.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert "WIDTH" in symbols
    assert "LIVES" in symbols
    assert "SAFE_SECONDS" in symbols

    for name in ("WIDTH", "LIVES", "SAFE_SECONDS"):
        assert symbols[name].evidence_type == "configuration"
        assert symbols[name].symbol_type == "module"
        assert symbols[name].language == "javascript"

def test_javascript_extracts_named_imports():
    source = """
import { readdirSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { join } from "node:path";
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="scripts/check.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert "node:fs.readdirSync" in symbols
    assert "node:child_process.spawnSync" in symbols
    assert "node:path.join" in symbols

    for record in records:
        assert record.evidence_type == "source"
        assert record.symbol_type == "module"
        assert record.metadata["kind"] == "import"
        assert record.language == "javascript"


def test_javascript_import_evidence_preserves_line_numbers():
    source = """import { readdirSync } from "node:fs";
import { join } from "node:path";
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="scripts/check.js",
        language="javascript",
    )

    symbols = {record.symbol: record for record in records}

    assert symbols["node:fs.readdirSync"].start_line == 1
    assert symbols["node:path.join"].start_line == 2
    assert "node:fs" in symbols["node:fs.readdirSync"].excerpt

def test_javascript_extracts_top_level_control_flow_as_module_evidence():
    source = """
const FOLDERS = ["src", "test"];

for (const folder of FOLDERS) {
    console.log(folder);
}
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="scripts/check.js",
        language="javascript",
    )

    execution_records = [
        record for record in records
        if record.metadata.get("kind") == "execution"
    ]

    assert len(execution_records) == 1

    record = execution_records[0]
    assert record.symbol_type == "module"
    assert record.evidence_type == "source"
    assert record.metadata["node_type"] == "for_in_statement"
    assert record.start_line == 4


def test_javascript_extracts_top_level_process_exit():
    source = """
const bad = 0;
process.exit(bad === 0 ? 0 : 1);
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="scripts/check.js",
        language="javascript",
    )

    execution_records = [
        record for record in records
        if record.metadata.get("kind") == "execution"
    ]

    assert len(execution_records) == 1
    assert "process.exit" in execution_records[0].excerpt
    assert execution_records[0].symbol_type == "module"


def test_javascript_does_not_extract_function_body_as_module_execution():
    source = """
function checkFiles() {
    for (const folder of FOLDERS) {
        console.log(folder);
    }
}
"""

    records = parse_tree_sitter_source(
        source=source,
        repo_name="sample",
        relative_path="scripts/check.js",
        language="javascript",
    )

    execution_records = [
        record for record in records
        if record.metadata.get("kind") == "execution"
    ]

    assert execution_records == []
