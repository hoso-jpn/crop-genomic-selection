# 役割・実装状況・既知の制約

## 役割と対象作物

- **役割**: GSの実施可能性評価（GBLUP・ResNetベースラインによるheld-out評価）と、オフライン予測（現時点ではGBLUPのみのmodel bundle。[offline-model-bundle.md](offline-model-bundle.md)）。
- **対象**: 二倍体作物の加算的dosage（allele count 0/1/2。内部では-1/0/+1へshiftした同値表現）。producer側のGS panel（`diploid_additive_dosage_v1`）も二倍体専用です。倍数体は対象外です。
- **公開ベンチマーク**: SoyNAM（ダイズ）。
- **他作物への転用**: SoyNAMでの結果は、アズキなど他作物の予測性能を示すものではありません。アズキのGS panelはsynthetic fixtureで読み込みを確認しただけで、実データでの予測性能は未検証です。対象作物ごとに検証が必要です。

## 実装状況

| 機能 | 状態 | 実装 |
|---|---|---|
| SoyNAM raw data loader | 検証済み | `soynam_data.py` |
| CRAN canonical dataset builder | unit test・実機build検証済み・本実験で使用（2026-09-18） | `soynam_cran.py`, `scripts/build_soynam_canonical.R` |
| adzuki GSパネルloader | synthetic fixtureで検証（実パネル未検証） | `adzuki_gs_panel_data.py` |
| GBLUP LOFO baseline | 検証済み | `gblup_baseline.py` |
| ResNet LOFO baseline | 検証済み | `resnet_baseline.py` |
| 単体テスト・synthetic CPU smoke（GBLUP・ResNet） | CI実行 | `tests/`, `.github/workflows/ci.yml` |
| Docker / Docker Compose（unit-test・cpu-smoke） | 検証済み | `Dockerfile`, `docker-compose.yml` |
| Docker / Docker Compose（gblup・resnet、実データ） | 手動実行経路（CI未実行） | `docker-compose.yml` |
| CUDA実行環境（GPU smoke・resnet GPU経路） | synthetic GPU smokeをRTX 5090実機で確認（2026-09-15）・実データGPU本実験を完走（2026-09-18） | `Dockerfile.cuda`, `cuda/`, `docs/gpu-verification.md` |
| 旧ResNet学習・W&B Sweep | experimental（`--allow-legacy`必須） | `main.py`, `sweep_config.yaml` |
| 旧前処理 | experimental（`--allow-legacy`必須） | `preprocess.py` |
| GNN | experimental（`--allow-legacy`必須） | `train_gnn.py` |

「検証済み」は、入力整合性・split・前処理・出力契約とCPU上の実行経路を自動テストまたはスモークテストで確認したことを意味します。予測精度の優位性や大規模GPU実験の再現を保証するものではありません。

## 既知の制約

- 保存済みsplitを読み込んで実行を固定する機能は`--split-file`として実装済みで、2026-09-18の本実験ではGBLUP・全ResNet seedが同一の`split-plan.json`を消費しました。
- Docker Composeの`gblup`・`resnet`サービスは実データを用いた手動実行経路であり、CIでは実行していません。
- GPUでの本実験、精度比較、統計的不確実性の評価は2026-09-18に実施しました（Issue #6・[実測レポート](experiments/issue-6-soynam-1.6.2.md)）。CRAN canonical dataset（5,142 sample / 39 family / 4,312 marker）の上で、GBLUPとResNet 3 seedを共通LOFO 39 foldで実行しています。**事前定義した1候補の設定による単一実験であり、ハイパーパラメータ探索や独立な反復実験は行っていません。**
- canonical datasetの表現型は、全familyの全環境を1つの混合モデルで解いた調整値です。held-out familyの観測も分散成分と環境効果の推定に寄与するため、**完全に独立した外部検証や未知環境への予測とは解釈できません**。
- 2026-09-18の本実験では、GBLUPとResNetはmarker QCの条件が異なるため（観測率 `> 0.1` 対 `>= 0.9`、MAF 0.05対0.01）、**モデル構造だけの比較にはなりません**。両モデルを同じmarker QCで比べる`compare_baselines.py plan --marker-qc controlled`は実装済み（Issue #49、syntheticで動作確認のみ）ですが、**実データでの同一QC条件の再測定はまだ行っていません**。どちらのモデルを主に使うかの判断は、その再測定の結果を待ちます。PCA・標準化・kernel・正則化・epoch選択の差は共通QCでも残ります。
- `data/`に残る16 familyのファイルは、出典が未確認のlegacy local datasetです。canonical datasetとは別物として扱い、混在させないでください。
- CUDA実行環境（`Dockerfile.cuda` / `cuda/uv.lock` / `--profile gpu`）は対象GPU（RTX 5090）に合わせて選定済みで、CPU側で導入・テスト・sm_120対応を確認し、2026-09-15に対象GPU実機でイメージbuildとsynthetic GPU smokeが成功しました。実データのGPU実行は2026-09-18に完走しています。CIにGPU runnerは無く、CIの成功はGPU経路の検証にはなりません（[gpu-verification.md](gpu-verification.md)）。
- GPU実行の数値はCPU実行と完全には一致しません（cuDNNのアルゴリズム選択等）。比較時は同一splitと同一尺度を使い、この差を制約として明記してください。
- 既定のCPU環境（torch 2.2.1）とCUDA環境（torch 2.12.1）ではtorchのバージョンが異なります。CPU/GPUを直接比較する場合は、CUDAイメージでCPU実行する`resnet-cpu-cuda-env`・`gblup-cuda-env`を使ってtorchを揃えてください。
- `preprocess.py`、`main.py`、`train_gnn.py`、dummy graph、W&B Sweepはlegacy/experimentalであり、検証済みベースライン経路には含まれません。`--allow-legacy`は誤用防止のための確認であり、上記スクリプトの前処理・評価上の問題を解消するものではありません。
- Ruffの設定は`pyproject.toml`の`[tool.ruff]`に明示しています（`target-version = "py311"`、`line-length = 88`、採用ルールを`select`で列挙）。行長ルール`E501`とzipの`strict`指定（`B905`）は採用していません。前者はformatterのline-lengthで担保し、後者は実行時挙動が変わるため機械的整形とは分けて扱います。
- `adzuki_gs_panel_data.py`はproducer実コード由来のsyntheticパネルで結合確認済みですが、実コホート・大規模パネルと、GSモデルの学習・評価は未検証です。
