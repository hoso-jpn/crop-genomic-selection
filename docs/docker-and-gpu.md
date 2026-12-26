# Docker / Docker ComposeとGPU実行環境

CPU既定イメージ、Compose serviceの系統、CUDA環境の使い方です。GPU選定根拠と実機検証ログは[gpu-verification.md](gpu-verification.md)にあります。

## Docker / Docker Compose

`Dockerfile`（CPU既定イメージ）は`pyproject.toml`・`uv.lock`に基づき、`uv sync --frozen --extra gblup --extra resnet --dev`でイメージを構築します（W&Bの`wandb` extraは含めません）。GPU用の`Dockerfile.cuda`は`cuda/`配下の別lockを使う独立したイメージです（[GPU実行環境](#gpu実行環境)）。R・`rpy2`・`sommer`および`requirements.txt`には依存しません（`rpy2` optional extraは廃止しました。canonical dataset生成でRを使う場合も、隔離環境のRscriptを外部プロセスとして呼び出すだけです）。ソースコードと`tests/`はイメージへ`COPY`されており、bind mountなしでコンテナ内に存在します。

`docker-compose.yml`のサービスは次の3系統に分かれます。

| 系統 | profile | 起動対象になる条件 |
|---|---|---|
| 検証済み（`unit-test`, `cpu-smoke`） | なし | `docker compose up`／`docker compose run <service>`で常に対象 |
| 実データ（`gblup`, `resnet`） | `real-data` | `--profile real-data`を明示した場合のみ |
| GPU（`gpu-smoke`, `resnet-gpu`, `resnet-cpu-cuda-env`, `gblup-cuda-env`） | `gpu` | `--profile gpu`を明示した場合のみ（CUDAイメージ） |
| legacy/experimental（`preprocess`, `train`, `train-gpu`, `sweep-init`, `sweep-agent`, `gblup-baseline`, `dev`, `create-weights`, `create-graph-data`, `train-gnn`） | `legacy` | `--profile legacy`を明示した場合のみ |

`docker compose up`をprofile指定なしで実行した場合、起動対象は`unit-test`・`cpu-smoke`だけです。`real-data`・`gpu`・`legacy`のサービスは既定では起動しません。

### 単体テスト（unit-test）

外部データ・GPU・`.env`・W&B API keyは不要です。bind mountも使用せず、イメージ内のソースだけで実行します。

```bash
docker compose build unit-test
docker compose run --rm unit-test
```

### CPU smoke test（cpu-smoke）

3 familyのsynthetic dataのみを使い、`gblup_baseline.py`・`resnet_baseline.py`のCLIと4列のOOF出力契約、run成果物6ファイルを検証します。外部データ・GPU・`.env`・W&B API keyは不要です。GBLUP側は、`WANDB_MODE=online`が設定された環境でも既定のままではW&Bを初期化しないことも確認します。

```bash
docker compose build cpu-smoke
docker compose run --rm cpu-smoke
```

### GBLUP・ResNet（実データ、手動実行）

`gblup`・`resnet`サービスは、実データを保有する利用者が手動で起動する経路です。`profiles: ["real-data"]`が付いており、CIでは実行しません。実行前に、[入力データ](input-data.md#入力データ)節と同じ形式のSoyNAMデータを`./data`に配置してください。`data/`はいずれもread-onlyでmountし、結果ディレクトリのみ書き込み可能にしています。

```bash
# GBLUP（--data-dir data --output-dir gblup_results --expected-families 39）
docker compose --profile real-data run --rm gblup

# ResNet
docker compose --profile real-data run --rm resnet
```

`gblup`サービスはW&Bを既定の`disabled`で実行するため、W&B API keyも`WANDB_MODE`の設定も不要です。家系数が39以外のデータを使う場合や、W&Bのmodeを変える場合は、サービス定義の`command`を上書きします。

```bash
docker compose --profile real-data run --rm gblup \
  python gblup_baseline.py \
  --data-dir data \
  --output-dir gblup_results \
  --expected-families 8 \
  --wandb-mode offline
```

実データが無い状態でこれらのサービスを実行した場合の挙動（`FileNotFoundError`等）はCIでの検証対象にしていません。

### legacy / experimental

`preprocess`・`train`・`train-gpu`・`sweep-init`・`sweep-agent`・`gblup-baseline`・`dev`・`create-weights`・`create-graph-data`・`train-gnn`は`profiles: ["legacy"]`で分離されています。これらは検証済みベースライン経路ではなく、`--profile legacy`を明示しない限り起動しません。

さらに、`preprocess.py`・`main.py`・`train_gnn.py`を起動するサービスは、サービス定義に`--allow-legacy`を含めていないため、profileを指定して起動しても終了コード2で停止します（[legacy / experimental経路](legacy-experimental.md#legacy--experimental経路)）。意図的に実行する場合はコマンドを上書きします。

```bash
docker compose --profile legacy run --rm train \
  python3 main.py --allow-legacy
```

実データはリポジトリにもDockerビルドコンテキストにも含めません（`.gitignore`・`.dockerignore`でそれぞれ除外済み）。`data/`はbind mountでのみコンテナへ渡します。

## GPU実行環境

既定のCPU環境（ルートの`pyproject.toml` / `uv.lock`、PyTorch 2.2.1 CPU build）はCIとDockerの既定経路で使用し、変更していません。GPU比較実験用のCUDA環境は`cuda/pyproject.toml`と`cuda/uv.lock`で独立に固定します。

対象GPUは**NVIDIA GeForce RTX 5090（compute capability 12.0 / sm_120）**で、採用した組合せは**PyTorch 2.12.1 + CUDA 13.0 wheel（cu130）**です。sm_120対応はPyTorch 2.7以降であり、CPU側と同じ2.2.1をCUDA wheelへ置き換えるだけでは使えません。この組合せは`cu130`のwheelを使うため、ホストには**NVIDIA driver >= 580.65.06**とNVIDIA Container Toolkitが必要です（cu128系のwheelなら`>= 570.26`）。選定根拠・トレードオフ・実測したホスト構成は[gpu-verification.md](gpu-verification.md)にまとめています。synthetic GPU smokeは2026-09-15にRTX 5090実機で成功しています。実データのGPU本実験は2026-09-18に同じ実機で完走しました（[実測レポート](experiments/issue-6-soynam-1.6.2.md)）。

```bash
# synthetic 3家系でのGPU smoke（GPUが見えない場合はskipではなく失敗する）
docker compose --profile gpu build gpu-smoke
docker compose --profile gpu run --rm gpu-smoke

# 実データのResNet（CUDA）
docker compose --profile gpu run --rm resnet-gpu

# 比較用: 同一イメージ・同一torchでのCPU実行
docker compose --profile gpu run --rm resnet-cpu-cuda-env
docker compose --profile gpu run --rm gblup-cuda-env
```

- `resnet_baseline.py --device cuda`はCUDAが使えない場合に明確に失敗し、CPUへ黙って切り替わりません。実際に使われたdeviceは`metadata.json`の`device_resolved`で確認できます。
- `metadata.json`にはGPU名、compute capability、CUDA/cuDNN、driver（`nvidia-smi`から取得できた場合）、および`GPRH_ENVIRONMENT`に基づく`environment_label`（どの固定環境で実行したか）を記録します。
- ホストにはNVIDIA driverとNVIDIA Container Toolkitが必要です。バージョン対応と手順、**未検証事項**は[gpu-verification.md](gpu-verification.md)にまとめています。

検証の区別:

| 区分 | 状態 |
|---|---|
| CPU unit test・synthetic CPU smoke | CIで実行・成功 |
| CUDA要求時の明確な失敗（GPU不在時） | CPU環境で確認済み |
| CUDA環境の導入とテストスイート（CPU実行） | 確認済み（torch 2.12.1+cu130、112 passed / 1 skipped。wheelが`sm_120`を含むことも確認） |
| synthetic GPU smoke（`tests/test_gpu_smoke.py`） | RTX 5090実機で成功（2026-09-15、手動実行。CPU環境ではskip、CIにGPU runnerなし） |
| 実データのGPU本実験・精度比較 | **実施済み**（2026-09-18・[実測レポート](experiments/issue-6-soynam-1.6.2.md)）。受入判定はIssue #6で継続 |
