# 入力データとGS panelの読み込み

baselineが読む入力形式とloaderの検証規則、欠損率の閾値、crop-variant-pipelineのGS panel loaderをまとめます。

## 入力データ

既定の入力先は`data/`です。各familyについて、次のgzip圧縮TSVを1組配置します。

```text
<family_id>_phenotype_data.tsv.gz
<family_id>_<marker数>_SNP_genotype_Wm82.a1.tsv.gz
```

genotypeファイル名のmarker数部分（raw SoyBase配布物では`4312`）はfamily IDの一部とは扱いません。CRAN canonical datasetでは`NAM02_4312_SNP_genotype_Wm82.a1.tsv.gz`のようにzero-paddingした`NAMnn`をfamily IDとします。

phenotype/genotypeファイルはファイル名から抽出したfamily IDで対応付けます。同じfamily IDへ複数のphenotypeファイル、または複数のgenotypeファイルが対応する場合はエラーとし、phenotype側とgenotype側のfamily ID集合が一致しない場合もエラーとします。

表現型ファイルの必須列は次のとおりです。

| 列 | 内容 |
|---|---|
| `Corrected Strain` | sample ID |
| `Yld (kg/ha)` | 収量（kg/ha） |

遺伝型ファイルは、先頭列をmarker ID、残りの列をsample IDとして読み込みます。入力表現は2種類あり、**どちらか一方だけ**を使います。

| 入力表現 | 入力 | 数値表現 | 由来 |
|---|---|---:|---|
| A/H/B記号 | `A`, `A/A` | -1 | SoyBase配布のraw TSV |
| A/H/B記号 | `H`, `A/B` | 0 | 同上 |
| A/H/B記号 | `B`, `B/B` | 1 | 同上 |
| CRAN numeric dosage | `0` | -1 | CRAN SoyNAM `gen.qa` |
| CRAN numeric dosage | `1` | 0 | 同上 |
| CRAN numeric dosage | `2` | 1 | 同上 |
| 共通 | `-`, `NA`, empty | missing (`NaN`) | — |

numeric dosageは**親系統を基準とした0/1/2のdosage**であり（NAMパッケージの記述: 0 = founder homozygous, 1 = heterozygous, 2 = reference homozygous）、どの塩基に対応するかは配布物に記載がありません。したがって`A`/`H`/`B`という生物学的ラベルへ読み替えず、別の入力表現として扱います。内部の加法スケール（-1/0/+1）は共通です。

未知の記号が含まれる場合はエラーとします。1つのfamily内で2つの表現が混在する場合、およびdataset内のfamily間で表現が異なる場合もエラーとします。

loaderは読み込み時に次を検証します。

- sample ID（phenotypeの`Corrected Strain`列、genotypeの先頭行の列名）とmarker ID（genotypeの先頭列）は、前後の空白を除去したうえで、欠損・空文字・重複を許容しません。違反した場合はfamily ID、対象ファイル名、対象IDを含むエラーになります。genotypeファイルはpandasによる重複ヘッダーの自動リネームを避けるため、先頭行を直接読み取って検証してから本体を読み込みます。
- founder parent（family IDを`_NAM`で分割した前半部分）はphenotype/genotype双方のsample集合比較から除外します。片側のファイルにだけfounder parentの列・行が存在していても、RIL sample照合には影響しません。
- founder parent除外後のRIL sample集合は、phenotypeとgenotypeで完全に一致する必要があります。一致しない場合、`phenotype_only`・`genotype_only`としてどちらか一方にしか存在しないsample IDを列挙したエラーになります（共通部分だけを採用する暗黙の整列は行いません）。
- 全familyのmarker集合と順序は、最初に読み込んだfamilyを基準に一致している必要があります。marker集合そのものが異なる場合と、集合は同じだが順序だけが異なる場合を区別してエラーにします。
- phenotype値の欠損・空文字は、sample ID照合が成功した後に判定します。該当するsampleは学習対象から除外されますが、それ以外の値は数値へ変換できない場合エラーになります。欠損個体を除外した結果、familyのRIL sampleが0件になった場合もエラーになります。

出力される配列のsample順序は、phenotypeファイル内の出現順を維持します。

## 入力の欠損率と除外条件

両baselineの `--max-sample-missing-rate` で個体の欠損率上限、`--min-marker-observed-rate` で学習fold内のmarker観測率閾値を指定できます。既定値は従来の入力と計算を維持します。`--marker-qc controlled`を付けると、両baselineが同じ共通filter（`controlled_qc.marker_mask`: 観測率 `>=` 閾値、MAF `>=` `--maf-threshold`、分散 `> 1e-6`）を使います（既定の`legacy`は各モデル固有のfilter。[比較実験](comparison-experiment.md#共通marker-qcでの比較issue-49)）。欠損率・採用maskは既存のrun artifactsへ保存します。閾値境界の違い、および親Issue #1の受入項目55件（進捗5・対応内容42・完了条件8）の判定と残る制約は[再現性の受入状況](readiness-audit.md)を参照してください。

## adzuki GSパネルの読み込み

[`hoso-jpn/crop-variant-pipeline`](https://github.com/hoso-jpn/crop-variant-pipeline)（旧`adzuki-snp-pipeline`）が出力するGenomic Selection (GS) パネルを読み込むローダーです（`adzuki_gs_panel_data.py`）。データ契約は producer 側の[`docs/gs_panel_data_contract.md`](https://github.com/hoso-jpn/crop-variant-pipeline/blob/main/docs/gs_panel_data_contract.md)で確定しています。

```python
from adzuki_gs_panel_data import load_gs_panel

panel = load_gs_panel("path/to/gs_panel")  # cohortが1つならcohort_idは省略可
panel.genotypes  # sample行 × variant列（float64、欠損はNaN）
panel.sample_ids, panel.variant_keys  # メタデータは配列として分離
panel.sample_metadata, panel.variant_metadata  # producerのTSVをそのまま保持
```

読み込む4ファイル（`<cohort_id>.gs_panel.genotype_matrix.tsv.gz`・`sample_metadata.tsv`・`variant_metadata.tsv`・`manifest.json`）のうち、genotype matrixはファイル上がvariant行 × sample列で、`soynam_data.py`の`_load_genotype_frame`と同じく読み込み後に転置します。dosageは`0/0`→-1、ヘテロ→0、`1/1`→+1、欠損→`nan`で、既存の`GENOTYPE_ENCODING`と同一のadditive scaleです。

次の場合は明示的に失敗します（暗黙の補正・整列はしません）。

- `manifest.json`の`schema_version`、`genotype_encoding.schema`、`matrix_orientation`、`missing_token`、`ploidy`、dosage対応表が想定と異なる（manifestはv1/v2/v3に対応し、encodingは共通のdiploid限定v1。`parameters.sample_ploidy`も2であることを検証）
- manifestが記録するchecksumと実ファイルが一致しない（`verify_file_checksums=False`で明示的に無効化可能）
- dosageが`-1` / `0` / `1` / `nan`以外、行のセル数がsample数と不一致、sample ID・variant keyの重複
- sample/variant metadataの行順・件数・`*_index`列がmatrixと不一致
- sample列が0件（variantが0件の「空パネル」はproducer側の正常な結果として受け入れ、sample一覧を保持します）

manifest v3は、producerのDP/GQ genotype quality mask（`params.gs_genotype_quality_mask`）を有効にしたパネルだけに書かれます。v3では、マスクされたcallもmatrix上は`nan`で、両モデルとも他の欠測と同じく扱います（観測率QC・平均補完の対象）。そのうえで、マスク由来の欠測をほかの欠測と区別して数えます。

- v3は`genotype_quality_mask` blockが必須です。`enabled`・`matrix_nan_includes_quality_masked_calls`がtrueであること、policyが`gs_genotype_quality_policy_v1`で`min_dp`/`min_gq`の少なくとも一方を持つこと、`policy_hash`がpolicyのcanonical hashと一致すること、マスク済みVCFがchecksumsに記録されていることを検証します。v1/v2にこのblockがある場合は拒否します
- v3のsample/variant metadataは末尾の`quality_masked_genotype_count`列が必須です。`missing_genotype_count`がmatrixの`nan`数と一致すること、マスク数が`nan`数を超えないこと、sample側とvariant側の合計が一致することを確認します。v1/v2にこの列がある場合は拒否します
- 結果は`panel.missingness`（`total_cells`・`missing_cells`・`quality_masked_cells`・`other_missing_cells`・`quality_mask_policy_hash`、sample別/variant別のマスク数）に入り、`gs_evaluate.py run`の`metadata.json`には`panel_missingness`として記録されます
- マスクの閾値はproducer側でも未校正です。このローダーはpolicyを記録・検証するだけで、閾値の妥当性は判断しません

このローダーは**GSモデルの学習・評価を含みません**（Issue #10のスコープはローダーのみ）。表現型は含まれないため、必要な場合は`sample_ids`で結合してください。metadataは全列を文字列として保持し、`001`・`NA`などのIDを変換しません。数値列を使う場合は利用側で明示的に変換してください。

producerの実コード（`3158ca5`）から生成したsyntheticパネル（空/非空、phased/missing、manifest v2）と、`dcac7a4`のDP/GQ maskで生成したsyntheticパネル（manifest v3）で結合確認済みです。再生成手順と範囲は[v2 fixtureの説明](../tests/fixtures/gs_panel_producer_v2/README.md)・[v3 fixtureの説明](../tests/fixtures/gs_panel_producer_v3/README.md)を参照してください。**実コホート・大規模パネルは未検証**です。全行をメモリに展開するため、大規模な全ゲノムmatrixの読み込みには相応のRAMが必要です。
