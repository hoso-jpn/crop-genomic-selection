"""GBLUP evaluation and offline prediction need neither torch nor W&B (#48).

Each check runs in a fresh interpreter in which importing ``torch``,
``torch_geometric`` or ``wandb`` fails and every socket connection is refused,
so it holds both in the full environment and in a ``--extra gblup``-only
install, without network access.
"""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pandas as pd
from test_cpu_smoke import _write_synthetic_family

REPO_ROOT = Path(__file__).resolve().parent.parent
BLOCKED_MODULES = ("torch", "torch_geometric", "wandb")

PRELUDE = textwrap.dedent(
    f"""
    import importlib.abc
    import runpy
    import socket
    import sys

    BLOCKED = {BLOCKED_MODULES!r}


    class _Blocker(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name.split(".")[0] in BLOCKED:
                raise ModuleNotFoundError(f"blocked: {{name}}", name=name)
            return None


    sys.meta_path.insert(0, _Blocker())


    def _no_network(*args, **kwargs):
        raise OSError("network access is disabled in this test")


    socket.socket.connect = _no_network
    socket.socket.connect_ex = _no_network
    socket.create_connection = _no_network
    """
)


def _run_isolated(code: str, *args: str) -> subprocess.CompletedProcess:
    environment = os.environ.copy()
    environment.update({"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
    for key in [key for key in environment if key.startswith("WANDB_")]:
        del environment[key]
    return subprocess.run(
        [sys.executable, "-c", PRELUDE + textwrap.dedent(code), *args],
        cwd=REPO_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_gblup_and_prediction_modules_import_without_torch_or_wandb():
    result = _run_isolated(
        """
        import adzuki_gs_panel_data
        import gblup_baseline
        import gs_dataset
        import gs_model_bundle

        loaded = sorted(
            name for name in sys.modules if name.split(".")[0] in BLOCKED
        )
        assert loaded == [], loaded
        assert callable(gs_model_bundle.predict)
        assert callable(gs_model_bundle.load_bundle)
        print("ok")
        """
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "ok"


def test_gblup_lofo_cli_runs_without_torch_wandb_or_network(tmp_path):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    data_dir.mkdir()
    families = {_write_synthetic_family(data_dir, index) for index in range(1, 4)}
    result = _run_isolated(
        """
        sys.argv = ["gblup_baseline.py", *sys.argv[1:]]
        runpy.run_path("gblup_baseline.py", run_name="__main__")
        """,
        "--data-dir",
        str(data_dir),
        "--output-dir",
        str(output_dir),
        "--expected-families",
        "3",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    output = pd.read_csv(output_dir / "oof_predictions.csv")
    assert len(output) == 18
    assert set(output.family_id) == families
    assert output.notna().all().all()
    run_dirs = sorted((output_dir / "artifacts").iterdir())
    assert len(run_dirs) == 1
    metadata = json.loads((run_dirs[0] / "metadata.json").read_text())
    assert metadata["model_name"] == "gblup"


def test_wandb_mode_without_the_extra_names_the_extra():
    result = _run_isolated(
        """
        import external_logging

        try:
            external_logging.create_run_logger("offline", project="probe")
        except RuntimeError as error:
            print(error)
        else:
            raise AssertionError("offline W&B mode started without wandb")
        """
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "--extra wandb" in result.stdout
