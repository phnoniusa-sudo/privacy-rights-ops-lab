import copy
import os

import pytest

os.environ["PROL_NO_CORE"] = "1"  # public tests never depend on the private core

from privacy_rights_ops_lab.common import load_scenario  # noqa: E402


@pytest.fixture
def good():
    return copy.deepcopy(load_scenario("lumen_remediated"))


@pytest.fixture
def base():
    return copy.deepcopy(load_scenario("lumen_baseline"))


def req(sc, rid):
    return next(r for r in sc["requests"] if r["id"] == rid)
