import sys

import devteam


def test_the_package_imports_and_carries_its_version():
    assert devteam.__version__ == "0.1.0"


def test_the_interpreter_meets_the_floor():
    assert sys.version_info >= (3, 11)
