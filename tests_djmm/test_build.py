"""The clean submission builder must ship every module the agent loads."""

import importlib.util

from conftest import ROOT, load_agent_module


def test_build_list_covers_every_loaded_module():
    spec = importlib.util.spec_from_file_location(
        "djmm_build_submission", ROOT / "tools" / "build_submission.py"
    )
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    shipped = set(build.runtime_files((ROOT / "agent.py").read_text(encoding="utf-8")))
    loaded = {f"{name}.py" for name in load_agent_module()._MODULES}
    assert loaded <= shipped, f"missing from the build: {loaded - shipped}"
    assert {"agent.py", "metadata.json", "requirements.txt"} <= shipped