"""
Project: Seer
Component: evolver.py
Purpose: Wraps orchestrator. Runs all tasks with up to N retries.
         On failure, constructs feedback and retries the Seer.
         Keeps best result per task.
"""

import json
import datetime
import os
from orchestrator import run_single_task

# =============================================================================
# CONFIGURATION
# =============================================================================

MAX_ATTEMPTS = 3

TASKS = [
    "Write a function called sort_list that sorts a list of integers in ascending order without using Python's built-in sort() or sorted(). The function must accept a list of integers and return a new sorted list.",
    "Write a function called primes_up_to that returns all prime numbers up to n. n is an integer >= 0. The function must return a list of primes in ascending order. The method must be more efficient than checking every odd number with trial division up to sqrt(n).",
    "Write a function called max_subarray_sum that finds the maximum sum of any contiguous subarray in a list of integers. The list may contain negative numbers. Return 0 for an empty list. The function must run in O(n) time.",
]


# =============================================================================
# EVOLVER LOOP
# =============================================================================

def run_evolver():
    """Run all tasks with retry logic."""
    all_results = []
    timestamp = datetime.datetime.now().isoformat()

    print("=" * 70)
    print("PROJECT SEER - EVOLVER RUN")
    print(f"Timestamp: {timestamp}")
    print(f"Tasks: {len(TASKS)}")
    print(f"Max attempts per task: {MAX_ATTEMPTS}")
    print("=" * 70)

    for task_idx, task in enumerate(TASKS, 1):
        print(f"\n{'=' * 70}")
        print(f"TASK {task_idx}/{len(TASKS)}: {task[:80]}...")
        print(f"{'=' * 70}")

        task_attempts = []
        best_result = None
        failure_feedback = None

        for attempt in range(1, MAX_ATTEMPTS + 1):
            print(f"\n  --- Attempt {attempt}/{MAX_ATTEMPTS} ---")

            result = run_single_task(task, attempt=attempt, failure_feedback=failure_feedback)
            task_attempts.append(result)

            # Print stage results
            if result["seer_hypothesis"]:
                name = result["seer_hypothesis"].get("algorithm_name", "UNKNOWN")
                print(f"  Seer: {name}")
            if result["sage_verification"]:
                print(f"  Sage: {result['sage_verification']['verdict']}")
                for issue in result["sage_verification"].get("issues", []):
                    print(f"    Issue: {issue}")
            if result["scribe_code"]:
                print(f"  Scribe: Generated ({len(result['scribe_code'])} chars)")
            if result["execution_test"]:
                if result["execution_test"]["smoke_test_passed"]:
                    print(f"  Tests: PASSED")
                else:
                    err = result["execution_test"].get("error", "unknown")
                    print(f"  Tests: FAILED - {str(err)[:100]}")
            if result["error"]:
                print(f"  Error: {result['error'][:150]}")

            # Track best result
            if result["pipeline_success"]:
                best_result = result
                print(f"\n  *** SUCCESS on attempt {attempt}! ***")
                break
            else:
                if best_result is None:
                    best_result = result

                # Build feedback
                failure_reasons = []
                if result["sage_verification"] and result["sage_verification"]["verdict"] == "FAIL":
                    failure_reasons.append(
                        f"Sage rejection: {result['sage_verification']['reasoning']}"
                    )
                if result["execution_test"] and not result["execution_test"]["smoke_test_passed"]:
                    failure_reasons.append(
                        f"Test failure: {result['execution_test'].get('error', '')}"
                    )
                if result["error"] and "Timeout" in result["error"]:
                    failure_reasons.append(
                        "Generation timed out. Produce simpler, shorter output."
                    )
                if result["error"] and "JSON" in result["error"]:
                    failure_reasons.append(
                        "Output was not valid JSON. Follow the JSON format exactly."
                    )
                if result["error"] and "Unicode" in result["error"]:
                    failure_reasons.append(
                        "Use ONLY ASCII characters. No Unicode math symbols. Use <=, >=, !=, etc."
                    )

                if not failure_reasons:
                    failure_reasons.append(f"Unknown: {result.get('error', 'No details')}")

                failure_feedback = {
                    "previous_hypothesis": result.get("seer_hypothesis", {}),
                    "failure_reasons": "\n".join(failure_reasons)
                }

                print(f"  Retry feedback: {failure_reasons[0][:120]}")

        task_record = {
            "task_id": task_idx,
            "task": task,
            "attempts": task_attempts,
            "best_result": best_result,
            "success": best_result is not None and best_result["pipeline_success"],
            "total_attempts": len(task_attempts)
        }
        all_results.append(task_record)

        if task_record["success"]:
            print(f"\n  FINAL: SUCCESS after {len(task_attempts)} attempt(s)")
        else:
            print(f"\n  FINAL: FAILED after {MAX_ATTEMPTS} attempts")

    # Save results
    output = {
        "timestamp": timestamp,
        "total_tasks": len(TASKS),
        "max_attempts": MAX_ATTEMPTS,
        "tasks": all_results
    }

    output_file = "evolver_results.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=True)

    # Summary
    successes = sum(1 for t in all_results if t["success"])
    total_attempts = sum(t["total_attempts"] for t in all_results)

    print(f"\n{'=' * 70}")
    print("EVOLVER RUN COMPLETE")
    print(f"Results: {output_file}")
    print(f"\nSummary:")
    print(f"  Tasks: {len(TASKS)}")
    print(f"  Successes: {successes}/{len(TASKS)}")
    print(f"  Total attempts: {total_attempts}")
    if total_attempts > 0:
        print(f"  Efficiency: {successes}/{total_attempts} = {successes/total_attempts:.2f}")
    print(f"{'=' * 70}")

    return all_results


if __name__ == "__main__":
    run_evolver()