import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veilindex.detect import RegexDetector, default_detector


@pytest.fixture(scope="session")
def detector():
    return default_detector()


@pytest.fixture()
def regex():
    return RegexDetector()


@pytest.fixture()
def gate(detector):
    from veilindex.gate import Gate
    return Gate(detector)
