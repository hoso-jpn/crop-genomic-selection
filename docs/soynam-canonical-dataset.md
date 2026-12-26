# SoyNAM canonical datasetの生成とデータ引用

CRAN SoyNAM 1.6.2から入力形式を再現可能に生成する手順と、データ源・引用の扱いです。出典調査の経緯と基準hashは[data-provenance.md](data-provenance.md)にあります。

## CRAN canonical datasetの生成

`soynam_cran.py`は、CRAN SoyNAM 1.6.2から[入力データ](input-data.md#入力データ)の形式を再現可能に生成します。生成物はGit管理外です。

```bash
# tarballをローカルに持っている場合（ネットワークを使いません）
uv run --frozen python soynam_cran.py \
  --output-dir data \
  --source-tarball /path/to/SoyNAM_1.6.2.tar.gz \
  --rscript /path/to/isolated-soynam-env/bin/Rscript

# tarballが無い場合だけ、固定URLから取得します
uv run --frozen python soynam_cran.py --output-dir data --cache-dir .cache
```

builderの動作:

1. tarballのSHA-256を検証し、不一致ならR実行前に失敗します。
2. `scripts/build_soynam_canonical.R`を実行し、tarball内の`soynam.RData` / `soybase.RData`を直接読み込みます（SoyNAM・NAMパッケージはインストールも実行もしません）。
3. 表現型を**方式D-FALSE**で調整します。

   ```r
   lmer(Y ~ (1 | environ) + (1 | strain))   # REML、全40 family・全18 environment
   adjusted = rowMeans(ranef()$G) + mean(Y, na.rm = TRUE)
   ```

   除外するのは欠測yieldの354行だけです。familyは`data.line$family`列から取得し、strain ID文字列からは推測しません。
4. genotypeはquality-assuredな`gen.qa`をそのまま使い、strain IDでinner joinします。
5. family別のgzip TSVを決定的に生成し（gzip headerのmtime固定・filename非埋め込み）、`soynam-cran-1.6.2-manifest.json`を書き出します。
6. 出力をloaderで再読込し、件数・順序・checksumを検証してから出力ディレクトリを確定します。失敗時は部分生成物を残しません。

生成されるdatasetは**5,142 sample / 39 family / 4,312 marker**です。family 46はQA genotype（`gen.qa`）に含まれないため39 familyになります。

### `use.check=TRUE`を採用しない理由

公式`BLUP()`の既定は`use.check=TRUE`ですが、canonical datasetでは採用しません。raw `data.line$spot`は全lineで単一のset code`2A`に退化しており（`data.check`側は160 set、QA版の`set`列は156 set）、その結果:

- set 2Aのcheckが存在しない6環境の**10,355観測が、意図の説明なく除外されます**。
- 残る観測も、各lineの本来のsetではなく「その環境のset 2A」のcheck値を受け取るため、ドキュメントが説明するset単位のmicro-environment補正になっていません。

パッケージ内にこの除外を仕様として説明する記述はありません。`use.check=FALSE`は欠測yield以外を除外せず、environment random effectによる多環境調整を維持します。

### R環境の再現

`environments/soynam-linux-64.lock`はLinux x86_64向けの明示lockです。

```bash
conda create \
  --prefix /path/to/isolated-soynam-env \
  --file environments/soynam-linux-64.lock
```

このlockには監査時の完全な環境（R 4.5.3、lme4 2.0-6、Matrix 1.7-5、コンパイラ一式）が含まれます。**production builder自体はNAM・SoyNAMパッケージのインストールを必要としません**。既定のCPU／GPUイメージにRは追加していません。

### manifestの意味

`soynam-cran-1.6.2-manifest.json`は、source URL・版・tarball SHA-256・CRAN公開日・GPL-3・元データ条件が未確認であること・trait・モデル式・REML・`use_check: false`とその理由・R/lme4/Matrix/BLAS・環境数・元の表現型行数・欠測除外数・sample/family/marker数・genotype符号・欠測率・sample ID一覧とmarker ID一覧のSHA-256・結合後phenotypeのSHA-256・各出力ファイルのSHA-256・builderソースのSHA-256・生成日時を記録します。生成日時を除く内容から`content_hash`を計算するため、**同じ入力から再生成すれば`content_hash`と各gzipはバイト単位で一致します**。

`compare_baselines.py plan`は、data directoryにこのmanifestがあればfilenameとSHA-256を`experiment.json`へ記録し、`run`・`report`時に同一であることを検証します。syntheticデータのようにmanifestが無い場合も従来どおり動作します。

## データ引用

本解析の**canonicalなデータ源はCRANのRパッケージ SoyNAM 1.6.2**です（Issue #6）。

| 項目 | 値 |
|---|---|
| URL | `https://cran.r-project.org/src/contrib/SoyNAM_1.6.2.tar.gz` |
| SHA-256 | `0bd87f7b101456006a42a11679809349f7545b95dee0b43d954aa5b642995aaa` |
| CRAN公開日 | 2022-01-04 |
| パッケージlicense | GPL-3 |

**GPL-3はCRANパッケージのライセンスです。** パッケージが同梱する元のSoyBase由来データの再配布条件は**未確認**であり、GPL-3を根拠にそれが確定したとは扱いません。パッケージのドキュメントによれば、データは2015-11-16にSoyBaseのSoyNAMページから取得されたものです。引用は同パッケージが挙げる文献（Song et al. 2017、Diers et al. 2018、Xavier et al. 2016/2017 ほか）と配布元の案内に従ってください。

- [SoyNAM project - SoyBase](https://www.soybase.org/projects/SoyNAM/)

**生データ・個体別の派生データはこのリポジトリへ追加しません。** 生成物は`data/`（`.gitignore`済み）へ出力します。
