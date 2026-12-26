# テストとCI

```bash
uv run --frozen --extra gblup ruff format --check .

uv run --frozen --extra gblup ruff check .

uv run --frozen --extra gblup pytest -q
```

GitHub Actionsでは、管理対象のPythonコード全体のformat/lint（`ruff format --check .` / `ruff check .`。除外は`pyproject.toml`の`extend-exclude`）、単体テストスイート（legacy経路の`--allow-legacy`確認を含む）、3 familyのsynthetic dataを使うGBLUP・ResNetのCPU smoke testを実行します。加えて、別ジョブでDocker Composeの設定検証、イメージbuild、`unit-test`・`cpu-smoke`サービスの実行、bind mountなしでのソース配置確認、rpy2非依存の確認を行います。実データ・GPU・W&B API keyはCIへ含めません。`gblup`・`resnet`（実データ）と`legacy`profileのサービスはCIで実行しません。
