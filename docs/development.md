# テストとCI

```bash
uv run --frozen --extra gblup --extra resnet ruff format --check .

uv run --frozen --extra gblup --extra resnet ruff check .

uv run --frozen --extra gblup --extra resnet pytest -q
```

GitHub Actionsでは、管理対象のPythonコード全体のformat/lint（`ruff format --check .` / `ruff check .`。除外は`pyproject.toml`の`extend-exclude`）、単体テストスイート（legacy経路の`--allow-legacy`確認を含む）、3 familyのsynthetic dataを使うGBLUP・ResNetのCPU smoke testを実行します。別ジョブ（`gblup-only`）では`--extra gblup`だけを入れ、torch・torch-geometric・wandbが入っていないことを確認したうえで、GBLUP・パネル読み込みのテストと`tests/test_gblup_only_install.py`（torch・wandbのimportとネットワーク接続を禁止した別プロセスでGBLUPのLOFO CLIを実行）を実行します。bundleの`predict`を同じ条件の別プロセスで実行するテストは`tests/test_gs_model_bundle.py`にあり、fitにResNetの評価が要るため通常ジョブで実行します。加えて、別ジョブでDocker Composeの設定検証、イメージbuild、`unit-test`・`cpu-smoke`サービスの実行、bind mountなしでのソース配置確認、rpy2非依存の確認を行います。実データ・GPU・W&B API keyはCIへ含めません。`gblup`・`resnet`（実データ）と`legacy`profileのサービスはCIで実行しません。
