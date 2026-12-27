# GBLUP・ResNet baselineの実行と成果物

セットアップ、CLI、W&Bの扱い、run artifacts、OOF出力契約をまとめます。

## 必要環境とセットアップ

- Python `3.12.x`
- [uv](https://docs.astral.sh/uv/)（CI検証バージョン: `0.12.3`）
- CPU実行を標準経路とするPyTorch `2.2.1`（GPU実行は`cuda/`の独立した固定環境を使用、[GPU実行環境](docker-and-gpu.md#gpu実行環境)参照）

```bash
git clone https://github.com/hoso-jpn/crop-genomic-selection.git
cd crop-genomic-selection

uv python install
uv sync --frozen --extra gblup --extra resnet --dev
```

`uv.lock`を使用するため、依存関係を更新せず再現する場合は`--frozen`を付けます。GBLUPだけを実行する場合は`--extra resnet`を省けます（torch・torch-geometricは入りません）。W&Bへ記録する（`--wandb-mode offline` / `online`）場合だけ`--extra wandb`を加えます。

## 実行方法

### GBLUP baseline

```bash
uv run --frozen --extra gblup \
  python gblup_baseline.py \
  --data-dir data \
  --output-dir gblup_results \
  --expected-families 39
```

主なCLI引数は`--data-dir`、`--output-dir`、`--expected-families`、`--wandb-mode`です。既定値は`data`、`gblup_results`、`39`（`gblup_baseline.py`の`EXPECTED_FAMILY_COUNT`）、`disabled`で、CRAN canonical datasetをそのまま実行できます。外部サービスの認証情報は不要です。

`--expected-families`は家系数チェックを無効化するためのものではなく、期待する家系数の指定です。読み込んだデータの家系数が一致しない場合は実行前に失敗します（LOFO-CVの都合上、2未満は指定できません）。

出力:

```text
gblup_results/oof_predictions.csv
```

3 familyのsyntheticデータなど、39家系以外のデータで配線を確認する例:

```bash
uv run --frozen --extra gblup \
  python gblup_baseline.py \
  --data-dir /path/to/synthetic_data \
  --output-dir gblup_smoke_results \
  --expected-families 3
```

### ResNet baseline

```bash
uv run --frozen --extra gblup --extra resnet \
  python resnet_baseline.py \
  --data-dir data \
  --output-dir resnet_results \
  --device cpu \
  --seed 42
```

主なCLI引数は`--device`、`--seed`、`--max-epochs`、`--patience`、`--batch-size`、`--pca-components`です。

両baselineとも、`--marker-qc`（`legacy`＝既定、各モデル固有のmarker filter / `controlled`＝両モデル共通のfilter）、`--min-marker-observed-rate`、`--maf-threshold`（既定はGBLUP 0.05、ResNet 0.01）でmarker QCを指定できます。指定値は`metadata.json`の`hyperparameters`（`qc_mode`・`min_observed_rate`・`maf_threshold`）に記録されます。

短時間の配線確認例:

```bash
uv run --frozen --extra gblup --extra resnet \
  python resnet_baseline.py \
  --data-dir data \
  --output-dir resnet_smoke_results \
  --device cpu \
  --max-epochs 1 \
  --patience 1 \
  --pca-components 8
```

1 epochの実行は配線と出力契約の確認用であり、予測精度の評価には使用しません。

## W&B（Weights & Biases）の扱い

GBLUPの外部ロギングは`--wandb-mode`だけで決まります。

| `--wandb-mode` | W&Bの初期化 | 外部送信 | ローカル出力 |
|---|---|---|---|
| `disabled`（既定） | 行わない（`import wandb`もしない） | なし | run成果物のみ |
| `offline` | 行う | なし | run成果物 + ローカルW&B run directory |
| `online` | 行う | あり（API key等の認証情報が必要） | run成果物 + W&Bサービス上のrun |

優先順位は次のとおりです。

- CLIの`--wandb-mode`が唯一の決定要素です。`WANDB_MODE`等の環境変数でmodeを変更することはできません。
- `offline`・`online`を選んだ場合、`wandb.init`の直前にプロセスの`WANDB_MODE`を選択値へ上書きし、同じ値を`wandb.init(mode=...)`にも渡します。周囲の環境変数が`offline`を`online`へ引き上げることはありません。
- 既定は`disabled`です。`WANDB_MODE=online`が設定された環境で引数なしに実行しても、W&Bは初期化されません。`online`にできるのは`--wandb-mode online`を明示した場合だけです。
- CLI引数の検証とデータ読み込み・家系数チェックは、W&Bの初期化より前に行います。引数や入力が不正な実行がW&B上にrunを作ることはありません。

ResNet（`resnet_baseline.py`）はW&Bを使用しません。実行の記録は両ベースラインとも[成果物](#成果物)節のrun artifactsが担います。

legacy/experimentalの`main.py`・`train_gnn.py`も同じ`--wandb-mode`を持ち、既定は`disabled`です。`--allow-legacy`（[legacy / experimental経路](legacy-experimental.md#legacy--experimental経路)）は旧経路の実行許可であり、外部送信の許可ではありません。両者は別々に明示する必要があります。

コードの公開は、研究データやログを外部サービスへ送信する許可を意味しません。`online`は利用者自身が明示的に選ぶ操作です。

## 成果物

GBLUP・ResNetは、実行ごとに再現性の追跡・監査に必要な成果物を`<output-dir>/artifacts/<run_id>/`へ保存します（`gblup_results/artifacts/...`・`resnet_results/artifacts/...`）。ルート直下の共通`artifacts/`は使用せず、`docker-compose.yml`の既存bind mount（`./gblup_results`・`./resnet_results`）だけで書き込み先を確保できます。

```text
gblup_results/
  oof_predictions.csv        # 既存の互換出力（4列、パス・列名は不変）
  artifacts/
    <run_id>/
      metadata.json          # run_id、git commit、依存バージョン、入力ファイル情報など
                             #   GBLUPは hyperparameters.expected_family_count と
                             #   external_logging.mode（W&Bのmode）も記録する
      split.json             # outer（LOFO）split。GBLUPは inner: null
      preprocessing.json     # 欠損率・MAF等の設定値とfold単位の要約統計
      preprocessing_arrays.npz  # fold単位の実数値配列（marker mask、imputation mean等）
      metrics.json           # fold単位・summary単位の指標
      predictions.csv        # oof_predictions.csvと同一内容（run単位で自己完結させるための複製）
```

`resnet_results/artifacts/<run_id>/`も同じ6ファイル構成です。`split.json`の`inner`にはResNet固有のvalidation family選択（`validation_family_selection`）が入り、`preprocessing.json`のfoldエントリには`selection_transform`（epoch選択用）と`final_transform`（best epoch決定後の再fit用）の2種類が別々に記録されます。

各JSONファイルは`schema_version`を持ち、将来のフィールド追加・変更を安全に検出できるようにしています（現在は`1`）。

### split.jsonとouter_split_hash

`split.json`の`outer.outer_split_hash`は、`ordered_samples`（sample ID・family IDの対応、順序を保持）と`folds`（LOFOの各foldでのtrain/test family）だけから計算したSHA-256です。GBLUPとResNetが同じ`data/`を読んだ場合、この値は完全に一致します。異なればsplitが揃っていないことを意味します。ResNetのinner split（validation family選択のseed等）はこのhashの計算に含まれません。

### 前処理値の実体

閾値や件数などのスカラー値は`preprocessing.json`に、fold単位で実際にfitされた配列（marker mask、imputation mean、標準化のmean/scale、PCAのmean/components/explained varianceなど）は`preprocessing_arrays.npz`に保存します。`preprocessing.json`の各fold・各transformエントリの`arrays`オブジェクトが、対応するNPZ内の配列名（`*_ref`）を指します。入力genotype/phenotypeデータそのものは複製しません。

### run_idと上書き防止

`run_id`は`<UTC時刻>-<UUID4先頭8文字>`形式です（例: `20260812T123456Z-a1b2c3d4`）。既に存在する`run_id`のディレクトリへは書き込めません。書き込みは一時ディレクトリで行い、全ファイルの書き込みが成功した後にのみ最終ディレクトリへ切り替えるため、途中で失敗した場合に不完全なrunディレクトリが残ることはありません。既存の`oof_predictions.csv`は、run成果物の確定後にのみ置き換えます。

### git commitの取得

`metadata.json`の`git_commit`はベストエフォートです。Dockerイメージは`.dockerignore`で`.git/`をビルドコンテキストから除外しているため、コンテナ内で実行した場合は取得できず`null`になります。明示的に記録したい場合は、実行前に環境変数`GIT_COMMIT_SHA`を設定してください（`git`コマンドより優先されます）。

### 生成物とGit管理

再現性の証跡は`<output-dir>/artifacts/<run_id>/`のrun artifactsが担います。次の生成物はGitで追跡しません（`.gitignore`で除外）。

| 生成物 | 生成方法 |
|---|---|
| `wandb/`（W&Bのローカルrun directory） | `--wandb-mode offline` / `online`での実行時に生成 |
| `pretrained_models/*.pt`（ダミーCNN重み） | `python create_dummy_pretrained_weights.py`（既定 seed=42） |
| `gblup_results/`・`resnet_results/`・`logs/`・`processed_data_hy/` | 各スクリプトの実行時に生成 |

`.gitignore`は既に追跡されているファイルには遡及しないため、過去に追跡されていた`wandb/`配下のログと`pretrained_models/dummy_cnn_weights.pt`は、Issue #15で明示的に追跡を停止しました（ローカルファイルは削除していません）。対象一覧、秘密情報の確認方法と結果（値は非掲載）、再生成手順は[generated-artifacts.md](generated-artifacts.md)にまとめています。

ダミー重みはランダム初期化した重みであり、事前学習済みモデルの性能証跡ではありません。検証済みベースライン（`gblup_baseline.py` / `resnet_baseline.py`）の実行には不要です。

### 未対応（Issue #6予定）

`split.json`を読み込んで実行を固定する機能（同一splitの強制再利用）やCLIオプションは、本Issue #5では追加していません。Issue #6（GPU本実験・GBLUP/ResNet比較）で対応予定です。

## OOF出力契約

GBLUPとResNetは同じ4列のCSVを出力します。

| 列 | 内容 |
|---|---|
| `family_id` | family ID |
| `sample_name` | sample ID |
| `observed_yield_kg_ha` | 観測収量 |
| `predicted_yield_kg_ha` | held-out familyに対するOOF予測 |

モデル比較では同一sample・同一splitのOOF予測を使用し、fold単位のPearson相関、macro family相関、pooled OOF相関、RMSEなどを目的に応じて明示します。この4列は`<output-dir>/oof_predictions.csv`と、[成果物](#成果物)節で説明する`<output-dir>/artifacts/<run_id>/predictions.csv`の両方で同一です。
