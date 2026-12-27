"""Runs every test in a file against one copy of an API, in its own process.

    python run_checks.py <app.py> <tests.py or checks.py>

Prints the names of the failed tests as JSON. An API that cannot even start fails "start".
"""
import importlib.util
import json
import logging
import sys


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(app_path, tests_path):
    logging.disable()
    tests = load(tests_path, "tests_under_run")
    failed = []
    try:
        api = load(app_path, "api_under_test")
        api.create_app()
    except Exception:
        return ["start"]
    for name, test in vars(tests).items():
        if name.startswith(("test_", "check_")):
            try:
                test(api.create_app().test_client())  # a new app each time, so tests cannot affect each other
            except Exception:
                failed.append(name)
    return failed


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:])))
