# crop-genomic-selection

[![CI](https://github.com/hoso-jpn/crop-genomic-selection/actions/workflows/ci.yml/badge.svg)](https://github.com/hoso-jpn/crop-genomic-selection/actions/workflows/ci.yml)

二倍体作物のgenomic selection（GS）について、実施可能性の評価とオフライン予測を行う研究用リポジトリです。公開ベンチマークとして、SoyNAM（Soybean Nested Association Mapping）の遺伝型データから収量を予測し、未知の家系への外挿性能を評価しています。再現性検証済みの経路は、family単位のLeave-One-Family-Out cross-validation（LOFO-CV）を行うGBLUPとResNetの2つのベースラインです。

> **名称変更**: 旧名`genomic-prediction-resnet-hybrid`から改名しました（旧URLはredirectされます）。module名（`adzuki_gs_panel_data.py`など）は変更していません。

## できること / できないこと

**できること**

- family構造を持つ二倍体の加算的dosage（allele count 0/1/2）と表現型から、GBLUP・ResNetをLOFO-CVで評価し、held-out familyのOOF予測を出力
- 同一split（`outer_split_hash`）と、metadata・split・前処理・指標・予測を含むrun artifactsによる再現性の追跡
- CRAN SoyNAM 1.6.2からのcanonical dataset（5,142 sample / 39 family / 4,312 marker）の再現可能な生成
- [crop-variant-pipeline](https://github.com/hoso-jpn/crop-variant-pipeline)が出力するGS panelの読み込み
- GBLUPのfit-finalと表現型不要のoffline予測（model bundle）

**できないこと（scope外・未検証）**

- 倍数体（対象は二倍体のみです）
- SoyNAMでの結果は、アズキなど他作物の予測性能を示しません。アズキのGS panelはsynthetic fixtureで読み込みを確認しただけで、実データでの予測性能は未検証です
- GS panel loaderはGSモデルの学習・評価を含みません
- 予測精度の優位性の保証。本実験は事前定義した1候補の設定による単一実験で、ハイパーパラメータ探索や独立な反復実験は行っていません
- 完全に独立した外部検証や未知環境への予測（canonical datasetの表現型は全familyを1つの混合モデルで調整した値です）
- 旧来のGNN、旧ResNet学習、W&B Sweepはexperimentalで、検証済み経路ではありません（`--allow-legacy`必須）

## Quick start

必要要件: Python `3.12.x`、[uv](https://docs.astral.sh/uv/)（CI検証バージョン: `0.12.3`）。

```bash
git clone https://github.com/hoso-jpn/crop-genomic-selection.git
cd crop-genomic-selection

uv python install
uv sync --frozen --extra gblup --extra resnet --dev

# synthetic 3 familyでのGBLUP・ResNet CPU smoke（外部データ・GPU・W&B API key不要）
uv run --frozen --extra gblup --extra resnet pytest -q tests/test_cpu_smoke.py
```

依存はextraに分けています。GBLUPだけを使う場合はtorch・torch-geometric・wandbを入れずに済みます。

| extra | 内容 | 必要な経路 |
| --- | --- | --- |
| `gblup` | scipy | GBLUPのLOFO評価（`gblup_baseline.py`）、model bundleの予測（`gs_model_bundle.py predict`） |
| `resnet` | torch（CPU）、torch-geometric | ResNet、`gs_evaluate.py`（GBLUPとResNetを両方評価）、bundleの`fit-final`（その評価結果を使う）、legacy経路 |
| `wandb` | wandb | `--wandb-mode offline` / `online`を指定する場合のみ（既定の`disabled`では不要） |

```bash
# GBLUPだけの軽量インストール（torch・torch-geometric・wandbなし）
uv sync --frozen --extra gblup --dev
uv run --frozen --extra gblup pytest -q tests/test_gblup_only_install.py
```

Dockerの場合は`docker compose build cpu-smoke && docker compose run --rm cpu-smoke`です。

実データ（SoyNAM）では、canonical datasetを`data/`へ生成してからbaselineを実行します。builderは隔離環境のRscript（[`environments/soynam-linux-64.lock`](environments/soynam-linux-64.lock)から作成）を外部プロセスとして呼び出します。tarballがローカルにある場合は`--source-tarball`を指定するとネットワークを使いません。

```bash
uv run --frozen python soynam_cran.py --output-dir data --cache-dir .cache \
  --rscript /path/to/isolated-soynam-env/bin/Rscript

uv run --frozen --extra gblup python gblup_baseline.py \
  --data-dir data --output-dir gblup_results --expected-families 39

uv run --frozen --extra gblup --extra resnet python resnet_baseline.py \
  --data-dir data --output-dir resnet_results --device cpu --seed 42
```

## 入力と出力

| 種別 | 内容 |
| --- | --- |
| 入力: 表現型 | `data/<family_id>_phenotype_data.tsv.gz`。必須列は`Corrected Strain`（sample ID）と`Yld (kg/ha)` |
| 入力: 遺伝型 | `data/<family_id>_<marker数>_SNP_genotype_Wm82.a1.tsv.gz`。先頭列がmarker ID、残りがsample。A/H/B記号またはCRAN numeric dosage（0/1/2）のどちらか一方 |
| 出力: OOF予測 | `<output-dir>/oof_predictions.csv`（`family_id`, `sample_name`, `observed_yield_kg_ha`, `predicted_yield_kg_ha`） |
| 出力: run artifacts | `<output-dir>/artifacts/<run_id>/`（`metadata.json`, `split.json`, `preprocessing.json`, `preprocessing_arrays.npz`, `metrics.json`, `predictions.csv`） |

loaderの検証規則（family ID照合、founder除外、marker集合・順序の一致など）は[`docs/input-data.md`](docs/input-data.md)にあります。

## ドキュメント

- [入力データとGS panelの読み込み](docs/input-data.md) — 入力形式とloaderの検証規則、欠損率の閾値、`adzuki_gs_panel_data.py`
- [SoyNAM canonical datasetの生成とデータ引用](docs/soynam-canonical-dataset.md) — builderの動作、`use.check=TRUE`を採用しない理由、R環境、manifest
- [GBLUP・ResNet baselineの実行と成果物](docs/running-baselines.md) — CLI引数、W&Bの扱い、run artifacts、OOF出力契約
- [評価設計](docs/evaluation-design.md) — LOFO-CV、GBLUP、ResNet（`GatedGenomicResNet`）
- [Docker / Docker ComposeとGPU実行環境](docs/docker-and-gpu.md) — Compose serviceの系統、実データ・GPU（RTX 5090、CUDA 13.0）の実行
- [legacy / experimental経路](docs/legacy-experimental.md) — `--allow-legacy`と、検証済み扱いへ移行する条件
- [役割・実装状況・既知の制約](docs/status-and-limitations.md) / [テストとCI](docs/development.md)
- 比較実験: `compare_baselines.py`のplan/run/reportで同じLOFO分割を固定し、全seedのOOF・精度・計算資源を照合して集計できます（[手順と未検証範囲](docs/comparison-experiment.md)、[実データ・GPU本実験の実測レポート](docs/experiments/issue-6-soynam-1.6.2.md)）
- その他: [GS panelの読み込み容量上限](docs/panel-loader-scaling.md) / [任意の連続形質を個体別GSパネルへ結び付ける入口とCPU評価](docs/gs-dataset-contract.md) / [共通marker QC・ridge・PCA有無の比較](docs/controlled-comparison.md) / [GBLUPのoffline予測](docs/offline-model-bundle.md) / [データの出典調査](docs/data-provenance.md) / [GPU検証ログ](docs/gpu-verification.md) / [生成物とGit管理](docs/generated-artifacts.md) / [再現性の受入状況](docs/readiness-audit.md)

## 検証状況

- GBLUP・ResNetのLOFO baselineとSoyNAM loaderは検証済みです。「検証済み」は、入力整合性・split・前処理・出力契約とCPU上の実行経路を自動テストまたはスモークテストで確認したことを意味し、予測精度の優位性や大規模GPU実験の再現を保証するものではありません。
- 単体テストとsynthetic CPU smoke、Docker Compose（`unit-test`・`cpu-smoke`）はCIで実行しています。実データの`gblup`・`resnet`サービスは手動実行経路です。
- GPU本実験は2026-09-18にRTX 5090実機で、CRAN canonical dataset上のGBLUPとResNet 3 seedを共通LOFO 39 foldで完走しました。CIにGPU runnerはありません。

## データ引用

canonicalなデータ源はCRANのRパッケージ SoyNAM 1.6.2です。GPL-3はCRANパッケージのライセンスで、同梱される元のSoyBase由来データの再配布条件は**未確認**です。生データ・個体別の派生データはこのリポジトリへ追加しません。URL・SHA-256・引用文献は[`docs/soynam-canonical-dataset.md`](docs/soynam-canonical-dataset.md#データ引用)にあります。

## ライセンス

[MIT License](LICENSE)
