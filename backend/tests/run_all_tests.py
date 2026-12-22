import os
import sys
import subprocess
import time

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable

SUITES = [
    "test_sequence_service.py",
    "test_genbank_service.py",
    "test_restriction_service.py",
    "test_primer_service.py",
    "test_assembly_service.py",
    "test_end_to_end_pipeline.py",
]


def main() -> int:
    failed = []
    t_all = time.perf_counter()
    backend_dir = os.path.dirname(TESTS_DIR)
    env = os.environ.copy()
    env["PYTHONPATH"] = backend_dir + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    for name in SUITES:
        path = os.path.join(TESTS_DIR, name)
        if not os.path.exists(path):
            print(f"[SKIP] {name} (not found)")
            continue
        print(f"\n=== Running {name} ===")
        t0 = time.perf_counter()
        proc = subprocess.run([PYTHON, path], env=env)
        dt = time.perf_counter() - t0
        if proc.returncode != 0:
            print(f"[FAIL] {name} ({dt:.2f}s)")
            failed.append(name)
        else:
            print(f"[PASS] {name} ({dt:.2f}s)")

    total = time.perf_counter() - t_all
    print(f"\n==========================================")
    print(f"Total time: {total:.2f}s | Passed: {len(SUITES) - len(failed)}/{len(SUITES)}")
    if failed:
        print(f"Failed suites: {', '.join(failed)}")
        return 1
    print("ALL TEST SUITES PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
