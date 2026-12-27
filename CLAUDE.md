# CLAUDE.md

crop-genomic-selection: 二倍体作物のgenomic selection（GS）の実施可能性評価とオフライン予測を行う研究用リポジトリ（公開ベンチマークはSoyNAM、検証済み経路はGBLUP・ResNetのLOFO-CV）。
背景・使い方・入出力・検証状況は [README.md](README.md) と [docs/](docs/)（特に [docs/development.md](docs/development.md)、
[docs/status-and-limitations.md](docs/status-and-limitations.md)）が正。ここにはCIと同じ確認コマンドと、コードから自明でない規則のみ置く。

## 変更後に実行する（CIと同一、`.github/workflows/ci.yml`）

Python 3.12（`.python-version`）、uv（CIは0.12.3）。依存は `uv.lock` を正とし `--frozen` で使う。

```bash
uv sync --frozen --extra gblup --extra resnet --dev
uv run --frozen --extra gblup --extra resnet ruff format --check .
uv run --frozen --extra gblup --extra resnet ruff check .
uv run --frozen --extra gblup --extra resnet pytest -q --ignore=tests/test_cpu_smoke.py
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 uv run --frozen --extra gblup --extra resnet pytest -q tests/test_cpu_smoke.py
```

GBLUP-only job（`--extra gblup`のみ。torch・torch-geometric・wandbは入れない）:

```bash
uv sync --frozen --extra gblup --dev
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 uv run --frozen --extra gblup pytest -q \
  tests/test_gblup_only_install.py tests/test_gblup_baseline.py \
  tests/test_adzuki_gs_panel_data.py tests/test_soynam_data.py
```

- torch・torch-geometricは`resnet` extra、wandbは`wandb` extra。GBLUPの評価（`gblup_baseline.py`）と
  bundleの予測（`gs_model_bundle.py predict`）が import する経路へ torch・wandb を持ち込まない
  （`tests/test_gblup_only_install.py` が import を禁止した別プロセスで確認する）。

Docker Compose job（Dockerが使える場合）:

```bash
docker compose config --quiet
docker compose build unit-test cpu-smoke
docker compose run --rm unit-test
docker compose run --rm cpu-smoke
```

- ruff の対象はリポジトリ全体（除外は `pyproject.toml` の `[tool.ruff] extend-exclude`）。新しいモジュールも自動で対象になる。
- CIは実データ・GPU・W&B API keyを使わない。`gblup`・`resnet`（実データ）・`legacy` profile のサービスはCIで実行しない。
- Docker job はイメージ内に `soynam_data.py`・`gblup_baseline.py`・`resnet_baseline.py`・`tests/` があること、
  rpy2 に依存しないことも確認する。これらのファイルを移動・改名しない。

## 名前を変更しない

- リポジトリ名は旧 `genomic-prediction-resnet-hybrid` から改名済みだが、`adzuki_gs_panel_data.py` などのmodule名は
  変更しない。`gs_dataset.py`・`gs_model_bundle.py`・tests・docs が `import` 名として参照している。

## 検証済み経路と legacy 経路

- 旧来のGNN・旧ResNet学習・W&B Sweep は experimental で、`--allow-legacy` が必須（docs/legacy-experimental.md）。
  検証済み経路として扱う・記載するのは docs の移行条件を満たしてから。

## Git / GitHub 操作

- push と merge（force push などの履歴を書き換える操作を含む）は、リポジトリ所有者の明示的な承認がある場合のみ行う。
