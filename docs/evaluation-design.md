# 評価設計

両ベースラインは、入力データの各familyを1家系ずつouter testとして保持するLOFO-CVを使用します（家系数は入力データに依存し、CRAN canonical datasetでは39 familyです）。すべての個体は、held-out familyの予測として1回だけOOF（out-of-fold）出力へ現れます。

## GBLUP

`gblup_baseline.py`はNumPy/SciPyで実装した1-kernel GBLUPです。

- training familyだけでmarker欠損率、MAF、平均imputation値を推定
- training dataからVanRaden relationship matrixを構築
- profile REMLで遺伝分散と残差分散の比を推定
- held-out familyはtest-training relationshipから予測

Rおよび`sommer`は、この検証済みGBLUP経路では使用しません。

## ResNet

`resnet_baseline.py`は、PCAを入力する線形パスと1D CNN residual pathをゲートで統合した`GatedGenomicResNet`を使用します。

- marker filtering、平均imputation、標準化、PCAは学習partitionだけでfit
- outer testとは別のvalidation familyでepochを選択
- 選択後、outer training families全体で前処理とモデルを再fit
- seedをPython、NumPy、PyTorchへ設定

線形パスはAdamWで学習する正則化線形予測器です。relationship matrixやmixed model equationsを使うRR-BLUP / GBLUPと同一ではありません。比較対象のGBLUPは独立した`gblup_baseline.py`です。
