"""
Project: Seer
Component: orchestrator.py
Purpose: Seer -> Sage -> Scribe -> Execute pipeline.
         Uses Ollama (gpt-oss:20b-cloud) for all LLM calls.
         Handles Unicode sanitization, timeouts, retries.
"""

import json
import os
import requests
import datetime
import subprocess
import sys
import traceback
import re

# =============================================================================
# CONFIGURATION
# =============================================================================

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "gpt-oss:20b-cloud"
SEER_TIMEOUT = 300
SCRIBE_TIMEOUT = 300
OUTPUT_DIR = "scribe_output"

# =============================================================================
# UNICODE SANITIZER
# =============================================================================

def sanitize_text(text: str) -> str:
    """Replace Unicode math symbols with ASCII equivalents."""
    replacements = {
        '\u2200': 'for all',
        '\u2203': 'there exists',
        '\u2264': '<=',
        '\u2265': '>=',
        '\u2260': '!=',
        '\u2192': '->',
        '\u2190': '<-',
        '\u2208': 'in',
        '\u2209': 'not in',
        '\u2227': 'and',
        '\u2228': 'or',
        '\u00ac': 'not',
        '\u03c0': 'pi',
        '\u221e': 'infinity',
        '\u230a': 'floor',
        '\u230b': 'ceil',
        '\u221a': 'sqrt',
        '\u00b7': '.',
        '\u2013': '-',
        '\u2014': '--',
        '\u2018': "'",
        '\u2019': "'",
        '\u201c': '"',
        '\u201d': '"',
    }
    for symbol, replacement in replacements.items():
        text = text.replace(symbol, replacement)
    # Remove any remaining non-ASCII characters from code strings
    text = re.sub(r'[^\x00-\x7F]+', ' ', text)
    return text


# =============================================================================
# SEER PROMPTS
# =============================================================================

SEER_SYSTEM = """You are the Seer, the creative hypothesis engine of an automated research system. Generate novel, precise, and testable algorithmic hypotheses.

RULES:
- Actually solve the task. No trivial solutions.
- Pseudocode must be step-by-step and implementable.
- Make a formal, falsifiable claim using ONLY ASCII characters. No Unicode math symbols. Use <=, >=, !=, for all, there exists, -> instead of mathematical notation.
- Output ONLY valid JSON. No markdown fences, no commentary outside the JSON.
- Every field must be populated. No empty strings."""
SEER_TASK_TEMPLATE = """TASK: {task}

Produce JSON:
{{
  "task": "{task}",
  "algorithm_name": "descriptive name",
  "pseudocode": "numbered steps, implementable, ASCII only",
  "claimed_property": "formal correctness statement in ASCII",
  "time_complexity": "Big-O with justification",
  "space_complexity": "Big-O with justification",
  "edge_cases_handled": "list specific edge cases",
  "rationale": "why correct and why good approach"
}}

Output JSON now."""

SEER_RETRY_TEMPLATE = """Your previous hypothesis was rejected.

TASK: {task}

PREVIOUS HYPOTHESIS:
{previous_hypothesis}

FAILURE REASONS:
{failure_reasons}

Generate a CORRECTED hypothesis fixing ALL failures. Use only ASCII characters. Output valid JSON only."""

# =============================================================================
# SCRIBE PROMPT
# =============================================================================

SCRIBE_PROMPT = """You are the Scribe. Translate this verified hypothesis into working Python code.

RULES:
- Output ONLY the Python function. No imports beyond standard library.
- Exactly implement the pseudocode.
- Include docstring with the claimed property (use ONLY ASCII characters).
- Handle all listed edge cases.
- Output code inside a single markdown fence. No text outside.
- All strings must use only ASCII characters.

HYPOTHESIS:
{algorithm_name}
{claimed_property}

PSEUDOCODE:
{pseudocode}

EDGE CASES: {edge_cases}

TIME: {time_complexity}
SPACE: {space_complexity}

Output Python function now."""

# =============================================================================
# SAGE VERIFICATION
# =============================================================================

def sage_verify(hypothesis: dict) -> dict:
    """Deterministic verification of Seer hypothesis."""
    result = {"verdict": "PASS", "counterexample": None, "issues": [], "reasoning": ""}
    issues = []

    required_fields = [
        "algorithm_name", "pseudocode", "claimed_property",
        "time_complexity", "space_complexity", "edge_cases_handled", "rationale"
    ]
    for field in required_fields:
        if field not in hypothesis or not hypothesis[field]:
            issues.append(f"Missing or empty field: {field}")

    pseudocode = hypothesis.get("pseudocode", "").lower()
    trivial_markers = [
        "output the same string", "return input unchanged", "identity function",
        "do nothing", "return the input", "no operation", "pass",
        "return input", "output input"
    ]
    for marker in trivial_markers:
        if marker in pseudocode:
            issues.append(f"Trivial solution: '{marker}'")
            break

    claimed = hypothesis.get("claimed_property", "")
    for marker in ["should work", "probably", "most cases", "generally", "might"]:
        if marker in claimed.lower():
            issues.append(f"Vague claim: '{marker}'")

    edge_cases = hypothesis.get("edge_cases_handled", "")
    if isinstance(edge_cases, list):
        edge_cases = " ".join(edge_cases)
    edge_cases = edge_cases.lower()
    task = hypothesis.get("task", "").lower()

    if "sort" in task:
        for case in ["empty", "single", "duplicate", "negative"]:
            if case not in edge_cases:
                issues.append(f"Missing edge case: {case}")
    if "prime" in task:
        for boundary in ["0", "1", "2"]:
            if boundary not in edge_cases:
                issues.append(f"Missing boundary: n={boundary}")
    if "subarray" in task or "maximum subarray" in task:
        if "all negative" not in edge_cases and "negative" not in edge_cases:
            issues.append("Missing edge case: all negative")
        if "empty" not in edge_cases:
            issues.append("Missing edge case: empty array")

    if issues:
        result["verdict"] = "FAIL"
        result["issues"] = issues
        result["counterexample"] = issues[0]
        result["reasoning"] = "; ".join(issues)
    else:
        result["reasoning"] = "Hypothesis verified. Ready for Scribe."

    return result


# =============================================================================
# SCRIBE CODE GENERATION
# =============================================================================

def scribe_generate_code(hypothesis: dict) -> str:
    """Generate code via Ollama Scribe."""
    edge_cases = hypothesis.get("edge_cases_handled", "")
    if isinstance(edge_cases, list):
        edge_cases = ", ".join(edge_cases)

    prompt = SCRIBE_PROMPT.format(
        algorithm_name=hypothesis.get("algorithm_name", ""),
        claimed_property=hypothesis.get("claimed_property", ""),
        pseudocode=hypothesis.get("pseudocode", ""),
        edge_cases=edge_cases,
        time_complexity=hypothesis.get("time_complexity", ""),
        space_complexity=hypothesis.get("space_complexity", "")
    )

    response = requests.post(
        OLLAMA_URL,
        json={"model": MODEL_NAME, "prompt": prompt, "stream": False},
        timeout=SCRIBE_TIMEOUT
    )

    raw = response.json()["response"]
    code = raw.strip()

    if "```" in code:
        parts = code.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("python"):
                code = part[6:].strip()
                break
            elif part and not part.startswith("python") and not part.startswith("json"):
                code = part.strip()

    # Sanitize any Unicode that leaked through
    code = sanitize_text(code)
    return code


# =============================================================================
# EXECUTION SANDBOX
# =============================================================================

def execute_and_test(code: str, task: str) -> dict:
    """Run generated code with smoke tests."""
    test_result = {"executable": False, "smoke_test_passed": False, "error": None, "output": None}

    # Sanitize code before writing
    code = sanitize_text(code)

    task_lower = task.lower()
    test_code = code + "\n\n"

    if "sort" in task_lower:
        test_code += """
assert sort_list([]) == [], "Failed: empty"
assert sort_list([1]) == [1], "Failed: single"
assert sort_list([3,1,2]) == [1,2,3], "Failed: basic"
assert sort_list([5,5,5]) == [5,5,5], "Failed: duplicates"
assert sort_list([-1,-3,0,2]) == [-3,-1,0,2], "Failed: negatives"
assert sort_list([1,2,3]) == [1,2,3], "Failed: presorted"
assert sort_list([3,2,1]) == [1,2,3], "Failed: reverse"
print("ALL SORT TESTS PASSED")
"""
    elif "prime" in task_lower:
        test_code += """
assert primes_up_to(0) == [], "Failed: n=0"
assert primes_up_to(1) == [], "Failed: n=1"
assert primes_up_to(2) == [2], "Failed: n=2"
assert primes_up_to(10) == [2,3,5,7], "Failed: n=10"
r = primes_up_to(100)
assert r == sorted(r), "Failed: not sorted"
assert len(set(r)) == len(r), "Failed: duplicates"
for p in r:
    if p > 1:
        for d in range(2, int(p**0.5)+1):
            assert p % d != 0, f"Failed: {p} not prime"
print("ALL PRIME TESTS PASSED")
"""
    elif "subarray" in task_lower or "maximum subarray" in task_lower:
        test_code += """
assert max_subarray_sum([-1,-2,-3]) == -1, "Failed: all neg"
assert max_subarray_sum([1,2,3]) == 6, "Failed: all pos"
assert max_subarray_sum([-2,1,-3,4,-1,2,1,-5,4]) == 6, "Failed: mixed"
assert max_subarray_sum([5]) == 5, "Failed: single"
assert max_subarray_sum([]) == 0, "Failed: empty"
print("ALL SUBARRAY TESTS PASSED")
"""
    else:
        test_code += "print('NO TESTS')\n"

    try:
        result = subprocess.run(
            [sys.executable, "-c", test_code],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            test_result["executable"] = True
            test_result["smoke_test_passed"] = True
            test_result["output"] = result.stdout.strip()
        else:
            test_result["executable"] = True
            test_result["error"] = result.stderr.strip()
    except subprocess.TimeoutExpired:
        test_result["error"] = "Timeout (10s)"
    except Exception as e:
        test_result["error"] = str(e)

    return test_result


# =============================================================================
# API CALLS
# =============================================================================

def call_ollama(prompt: str, timeout: int = 300) -> str:
    """Raw Ollama call."""
    response = requests.post(
        OLLAMA_URL,
        json={"model": MODEL_NAME, "prompt": prompt, "stream": False},
        timeout=timeout
    )
    return response.json()["response"]


def parse_json_response(raw: str) -> dict:
    """Extract and sanitize JSON from model response."""
    clean = raw.strip()
    if clean.startswith("```"):
        lines = clean.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        clean = "\n".join(lines)
    # Sanitize any Unicode in JSON values
    clean = sanitize_text(clean)
    return json.loads(clean)


def call_seer(task: str) -> dict:
    """Generate initial hypothesis."""
    prompt = SEER_SYSTEM + "\n\n" + SEER_TASK_TEMPLATE.format(task=task)
    raw = call_ollama(prompt, SEER_TIMEOUT)
    return parse_json_response(raw)


def call_seer_retry(task: str, previous: dict, reasons: str) -> dict:
    """Generate corrected hypothesis."""
    prompt = SEER_RETRY_TEMPLATE.format(
        task=task,
        previous_hypothesis=json.dumps(previous, indent=2),
        failure_reasons=reasons
    )
    raw = call_ollama(prompt, SEER_TIMEOUT)
    return parse_json_response(raw)


# =============================================================================
# SINGLE TASK PIPELINE
# =============================================================================

def run_single_task(task: str, attempt: int = 1, failure_feedback: dict = None) -> dict:
    """Run Seer -> Sage -> Scribe -> Execute for one task."""
    result = {
        "task": task, "attempt": attempt,
        "timestamp": datetime.datetime.now().isoformat(),
        "seer_hypothesis": None, "sage_verification": None,
        "scribe_code": None, "execution_test": None,
        "pipeline_success": False, "error": None
    }

    try:
        # STAGE 1: SEER
        if failure_feedback:
            hypothesis = call_seer_retry(
                task,
                failure_feedback["previous_hypothesis"],
                failure_feedback["failure_reasons"]
            )
        else:
            hypothesis = call_seer(task)

        result["seer_hypothesis"] = hypothesis

        # STAGE 2: SAGE
        verification = sage_verify(hypothesis)
        result["sage_verification"] = verification

        if verification["verdict"] == "FAIL":
            result["error"] = f"Sage: {verification['reasoning']}"
            return result

        # STAGE 3: SCRIBE
        code = scribe_generate_code(hypothesis)
        result["scribe_code"] = code

        algo_name = hypothesis.get("algorithm_name", "output").replace(" ", "_")
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        code_path = os.path.join(OUTPUT_DIR, f"{algo_name}_attempt{attempt}.py")
        with open(code_path, "w", encoding="utf-8") as f:
            f.write(code)

        # STAGE 4: EXECUTION
        exec_result = execute_and_test(code, task)
        result["execution_test"] = exec_result

        if exec_result["smoke_test_passed"]:
            result["pipeline_success"] = True
        else:
            result["error"] = f"Tests: {exec_result['error']}"

    except json.JSONDecodeError as e:
        result["error"] = f"JSON: {e}"
    except requests.Timeout:
        result["error"] = "Timeout"
    except Exception as e:
        result["error"] = str(e)

    return result


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    task = "Write a function called sort_list that sorts a list of integers in ascending order."
    r = run_single_task(task)
    print(json.dumps(r, indent=2, ensure_ascii=True))