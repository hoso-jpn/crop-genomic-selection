"""Tests for the crop-variant-pipeline GS panel loader.

Every fixture here is synthetic and written by the test itself, in the
exact file layout documented by the producer's data contract
(`hoso-jpn/crop-variant-pipeline`, `docs/gs_panel_data_contract.md`). No
real cohort data is used or distributed.
"""

import gzip
import hashlib
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import pytest

import adzuki_gs_panel_data as gs_panel
from soynam_data import GENOTYPE_ENCODING

COHORT = "cohort"
SAMPLES = ["S1", "S2", "S3"]
VARIANTS = ["Chr1:100:A:T", "Chr1:200:G:C"]
DOSAGE_ROWS = [["-1", "0", "1"], ["nan", "1", "-1"]]


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _write_panel(
    panel_dir: Path,
    *,
    cohort_id: str = COHORT,
    samples: list[str] | None = None,
    variants: list[str] | None = None,
    rows: list[list[str]] | None = None,
    manifest_overrides: dict | None = None,
    sample_metadata_rows: list[dict] | None = None,
    variant_metadata_rows: list[dict] | None = None,
) -> Path:
    """Write one synthetic GS panel in the producer's on-disk layout."""
    samples = SAMPLES if samples is None else samples
    variants = VARIANTS if variants is None else variants
    rows = DOSAGE_ROWS if rows is None else rows
    panel_dir.mkdir(parents=True, exist_ok=True)

    matrix_path = panel_dir / f"{cohort_id}{gs_panel.MATRIX_SUFFIX}"
    with gzip.open(matrix_path, mode="wt", newline="") as handle:
        handle.write("\t".join(["variant_key", *samples]) + "\n")
        for variant_key, dosages in zip(variants, rows):
            handle.write("\t".join([variant_key, *dosages]) + "\n")

    if sample_metadata_rows is None:
        sample_metadata_rows = [
            {
                "cohort_id": cohort_id,
                "sample_index": index,
                "sample_id": sample_id,
                "missing_genotype_count": 0,
                "missing_genotype_rate": 0.0 if variants else "NA",
                "non_standard_genotype_count": 0,
            }
            for index, sample_id in enumerate(samples)
        ]
    if variant_metadata_rows is None:
        variant_metadata_rows = [
            {
                "cohort_id": cohort_id,
                "variant_index": index,
                "variant_key": variant_key,
                "chrom": variant_key.split(":")[0],
                "pos": int(variant_key.split(":")[1]),
                "ref": variant_key.split(":")[2],
                "alt": variant_key.split(":")[3],
                "qual": 100.0,
                "missing_genotype_count": 0,
                "missing_genotype_rate": 0.0,
            }
            for index, variant_key in enumerate(variants)
        ]

    sample_path = panel_dir / f"{cohort_id}{gs_panel.SAMPLE_METADATA_SUFFIX}"
    variant_path = panel_dir / f"{cohort_id}{gs_panel.VARIANT_METADATA_SUFFIX}"
    _write_tsv(sample_path, sample_metadata_rows, SAMPLE_METADATA_COLUMNS)
    _write_tsv(variant_path, variant_metadata_rows, VARIANT_METADATA_COLUMNS)

    manifest = {
        "schema_version": 1,
        "run_id": "20260814T074225Z-c22d6e72",
        "generated_at": "2026-08-14T07:42:25Z",
        "cohort_id": cohort_id,
        "pipeline_version": "0.2.0-dev",
        "git_commit": None,
        "parameters": {"sample_ploidy": 2},
        "genotype_encoding": {
            "schema": "diploid_additive_dosage_v1",
            "dosage_by_genotype": {"0/0": -1, "0/1_or_1/0": 0, "1/1": 1},
            "phasing": "ignored for dosage; 0|1 encodes identically to 0/1",
            "missing_token": "nan",
            "matrix_orientation": "variant_rows_by_sample_columns",
            "ploidy": "diploid_only",
        },
        "panel_status": "empty" if not variants else "populated",
        "checksums": {
            matrix_path.name: _sha256(matrix_path),
            sample_path.name: _sha256(sample_path),
            variant_path.name: _sha256(variant_path),
        },
    }
    if manifest_overrides:
        manifest = _deep_update(manifest, manifest_overrides)
    manifest_path = panel_dir / f"{cohort_id}{gs_panel.MANIFEST_SUFFIX}"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return panel_dir


SAMPLE_METADATA_COLUMNS = [
    "cohort_id",
    "sample_index",
    "sample_id",
    "missing_genotype_count",
    "missing_genotype_rate",
    "non_standard_genotype_count",
]
VARIANT_METADATA_COLUMNS = [
    "cohort_id",
    "variant_index",
    "variant_key",
    "chrom",
    "pos",
    "ref",
    "alt",
    "qual",
    "missing_genotype_count",
    "missing_genotype_rate",
]


def _write_tsv(path: Path, rows: list[dict], columns: list[str]) -> None:
    """Write a metadata TSV, header included even with zero rows.

    The producer always writes the header (an empty panel still lists its
    columns), so the fixture must too.
    """
    header = list(rows[0]) if rows else columns
    lines = ["\t".join(header)]
    lines.extend("\t".join(str(row[column]) for column in header) for row in rows)
    path.write_text("\n".join(lines) + "\n")


def _deep_update(base: dict, overrides: dict) -> dict:
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = _deep_update(base[key], value)
        else:
            base[key] = value
    return base


class LoadGsPanelTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.panel_dir = Path(self._directory.name) / "gs_panel"

    def test_matrix_is_transposed_to_sample_rows(self) -> None:
        _write_panel(self.panel_dir)
        panel = gs_panel.load_gs_panel(self.panel_dir)

        # On disk: variant rows x sample columns. In memory: the SoyNAM
        # convention, sample rows x variant columns.
        self.assertEqual(panel.genotypes.shape, (3, 2))
        self.assertEqual(list(panel.sample_ids), SAMPLES)
        self.assertEqual(list(panel.variant_keys), VARIANTS)
        np.testing.assert_array_equal(panel.genotypes[:, 0], np.array([-1.0, 0.0, 1.0]))
        np.testing.assert_array_equal(panel.genotypes[1:, 1], np.array([1.0, -1.0]))
        self.assertTrue(np.isnan(panel.genotypes[0, 1]))
        self.assertEqual(panel.cohort_id, COHORT)
        self.assertFalse(panel.is_empty)
        self.assertEqual(panel.panel_status, "populated")

    def test_dosages_use_the_same_scale_as_the_soynam_loader(self) -> None:
        _write_panel(self.panel_dir)
        panel = gs_panel.load_gs_panel(self.panel_dir)

        observed = {value for value in panel.genotypes.ravel() if not np.isnan(value)}
        self.assertTrue(observed <= set(GENOTYPE_ENCODING.values()))
        self.assertEqual(gs_panel.EXPECTED_DOSAGES["0/0"], GENOTYPE_ENCODING["A/A"])
        self.assertEqual(
            gs_panel.EXPECTED_DOSAGES["0/1_or_1/0"], GENOTYPE_ENCODING["A/B"]
        )
        self.assertEqual(gs_panel.EXPECTED_DOSAGES["1/1"], GENOTYPE_ENCODING["B/B"])

    def test_empty_panel_keeps_the_sample_list(self) -> None:
        _write_panel(self.panel_dir, variants=[], rows=[])
        panel = gs_panel.load_gs_panel(self.panel_dir)

        # Zero GS-eligible variants is a normal outcome, not an error.
        self.assertEqual(panel.genotypes.shape, (3, 0))
        self.assertEqual(list(panel.sample_ids), SAMPLES)
        self.assertTrue(panel.is_empty)
        self.assertEqual(panel.panel_status, "empty")

    def test_zero_sample_header_is_an_error(self) -> None:
        _write_panel(self.panel_dir, samples=[], rows=[[], []])
        with self.assertRaisesRegex(ValueError, "no samples"):
            gs_panel.load_gs_panel(self.panel_dir)

    def test_cohort_id_is_derived_or_required(self) -> None:
        _write_panel(self.panel_dir, cohort_id="alpha")
        _write_panel(self.panel_dir, cohort_id="beta")

        with self.assertRaisesRegex(ValueError, "multiple cohorts"):
            gs_panel.load_gs_panel(self.panel_dir)

        panel = gs_panel.load_gs_panel(self.panel_dir, cohort_id="beta")
        self.assertEqual(panel.cohort_id, "beta")

        with self.assertRaises(FileNotFoundError):
            gs_panel.load_gs_panel(self.panel_dir, cohort_id="gamma")

    def test_missing_panel_directory_is_reported(self) -> None:
        (self.panel_dir).mkdir(parents=True)
        with self.assertRaisesRegex(FileNotFoundError, "manifest"):
            gs_panel.load_gs_panel(self.panel_dir)


class ManifestValidationTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.panel_dir = Path(self._directory.name) / "gs_panel"

    def _load_with(self, overrides: dict) -> None:
        _write_panel(self.panel_dir, manifest_overrides=overrides)
        gs_panel.load_gs_panel(self.panel_dir)

    def test_unsupported_schema_version_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "schema_version"):
            self._load_with({"schema_version": 3})

    def test_unsupported_encoding_schema_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "encoding schema"):
            self._load_with({"genotype_encoding": {"schema": "tetraploid_dosage_v2"}})

    def test_unexpected_orientation_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "orientation"):
            self._load_with(
                {
                    "genotype_encoding": {
                        "matrix_orientation": "sample_rows_by_variant_columns"
                    }
                }
            )

    def test_unexpected_missing_token_and_ploidy_fail(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing token"):
            self._load_with({"genotype_encoding": {"missing_token": "NA"}})

        with self.assertRaisesRegex(ValueError, "ploidy"):
            self._load_with({"genotype_encoding": {"ploidy": "any"}})

    def test_unexpected_dosage_table_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "dosage table"):
            self._load_with(
                {
                    "genotype_encoding": {
                        "dosage_by_genotype": {"0/0": 0, "0/1_or_1/0": 1, "1/1": 2}
                    }
                }
            )

    def test_cohort_id_mismatch_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "cohort_id"):
            self._load_with({"cohort_id": "other"})


class IntegrityTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.panel_dir = Path(self._directory.name) / "gs_panel"

    def test_checksum_mismatch_is_rejected(self) -> None:
        _write_panel(self.panel_dir)
        sample_path = self.panel_dir / f"{COHORT}{gs_panel.SAMPLE_METADATA_SUFFIX}"
        # Edit the file after the manifest recorded its checksum: one
        # sample renamed, which the manifest can no longer vouch for.
        sample_path.write_text(sample_path.read_text().replace("S3", "S9"))

        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            gs_panel.load_gs_panel(self.panel_dir)

        # The check can be waived explicitly, and then the edit shows up
        # as the metadata/matrix disagreement it actually is.
        with self.assertRaisesRegex(ValueError, "sample metadata"):
            gs_panel.load_gs_panel(self.panel_dir, verify_file_checksums=False)

    def test_out_of_contract_dosage_is_rejected(self) -> None:
        _write_panel(self.panel_dir, rows=[["-1", "0", "2"], ["nan", "1", "-1"]])
        with self.assertRaisesRegex(ValueError, "outside the contract"):
            gs_panel.load_gs_panel(self.panel_dir)

    def test_unparsable_dosage_is_rejected(self) -> None:
        _write_panel(self.panel_dir, rows=[["-1", "0", "NA"], ["nan", "1", "-1"]])
        with self.assertRaisesRegex(ValueError, "unparsable dosage"):
            gs_panel.load_gs_panel(self.panel_dir)

    def test_short_matrix_row_is_rejected(self) -> None:
        _write_panel(self.panel_dir, rows=[["-1", "0"], ["nan", "1", "-1"]])
        with self.assertRaisesRegex(ValueError, "dosage cells"):
            gs_panel.load_gs_panel(self.panel_dir)

    def test_duplicate_sample_ids_are_rejected(self) -> None:
        _write_panel(self.panel_dir, samples=["S1", "S1", "S3"])
        with self.assertRaisesRegex(ValueError, "duplicate sample IDs"):
            gs_panel.load_gs_panel(self.panel_dir)

    def test_metadata_order_mismatch_is_rejected(self) -> None:
        rows = [
            {
                "cohort_id": COHORT,
                "sample_index": index,
                "sample_id": sample_id,
                "missing_genotype_count": 0,
                "missing_genotype_rate": 0.0,
                "non_standard_genotype_count": 0,
            }
            for index, sample_id in enumerate(reversed(SAMPLES))
        ]
        _write_panel(self.panel_dir, sample_metadata_rows=rows)
        with self.assertRaisesRegex(ValueError, "sample metadata"):
            gs_panel.load_gs_panel(self.panel_dir)

    def test_metadata_missing_column_is_rejected(self) -> None:
        rows = [{"cohort_id": COHORT, "sample_id": sample_id} for sample_id in SAMPLES]
        _write_panel(self.panel_dir, sample_metadata_rows=rows)
        with self.assertRaisesRegex(ValueError, "sample_index"):
            gs_panel.load_gs_panel(self.panel_dir)


@pytest.mark.parametrize("samples", [["001", "002", "003"], ["NA", "null", "nan"]])
def test_metadata_preserves_opaque_ids(tmp_path, samples):
    _write_panel(tmp_path, samples=samples)
    panel = gs_panel.load_gs_panel(tmp_path)
    assert list(panel.sample_ids) == samples
    assert panel.sample_metadata["sample_id"].tolist() == samples


@pytest.mark.parametrize("version", [True, 1.0, "1", None])
def test_manifest_schema_requires_an_integer(tmp_path, version):
    _write_panel(tmp_path, manifest_overrides={"schema_version": version})
    with pytest.raises(ValueError, match="schema_version"):
        gs_panel.load_gs_panel(tmp_path)


@pytest.mark.parametrize("ploidy", [1, 4, True, "2", None])
def test_manifest_rejects_contradictory_ploidy(tmp_path, ploidy):
    _write_panel(tmp_path, manifest_overrides={"parameters": {"sample_ploidy": ploidy}})
    with pytest.raises(ValueError, match="sample_ploidy"):
        gs_panel.load_gs_panel(tmp_path)


def test_fractional_metadata_index_is_not_truncated(tmp_path):
    rows = [
        {"sample_id": sample, "sample_index": i + 0.5}
        for i, sample in enumerate(SAMPLES)
    ]
    _write_panel(tmp_path, sample_metadata_rows=rows)
    with pytest.raises(ValueError, match="0-indexed"):
        gs_panel.load_gs_panel(tmp_path)


def test_empty_sample_id_is_rejected(tmp_path):
    _write_panel(tmp_path, samples=["S1", "", "S3"])
    with pytest.raises(ValueError, match="empty sample IDs"):
        gs_panel.load_gs_panel(tmp_path)


@pytest.mark.parametrize("cohort", ["producer", "empty"])
def test_real_producer_synthetic_output(cohort):
    panel = gs_panel.load_gs_panel(
        Path(__file__).parent / "fixtures" / "gs_panel_producer_v2" / cohort
    )
    assert panel.manifest["schema_version"] == 2
    assert list(panel.sample_ids) == ["001", "NA", "sample3"]
    assert len(panel.manifest["containers"]) == 8
    if cohort == "empty":
        assert panel.genotypes.shape == (3, 0)
        assert panel.is_empty
    else:
        np.testing.assert_equal(
            panel.genotypes, np.array([[-1, np.nan], [0, 1], [1, -1]])
        )


if __name__ == "__main__":
    unittest.main()


def test_budget_rejects_before_checksum_or_matrix_read(tmp_path, monkeypatch):
    _write_panel(tmp_path)

    def unexpected(*args, **kwargs):
        raise AssertionError("matrix/checksum read before budget rejection")

    monkeypatch.setattr(gs_panel, "verify_checksums", unexpected)
    monkeypatch.setattr(gs_panel, "_read_matrix", unexpected)
    with pytest.raises(ValueError, match="memory budget"):
        gs_panel.load_gs_panel(tmp_path, max_memory_bytes=1)


def test_declared_shape_is_reconciled(tmp_path):
    _write_panel(tmp_path, manifest_overrides={"matrix_shape": [3, 3]})
    with pytest.raises(ValueError, match="matrix_shape"):
        gs_panel.load_gs_panel(tmp_path)


def test_bad_gzip_leaves_no_cache_and_retry_reads_input(tmp_path):
    _write_panel(tmp_path)
    path = tmp_path / f"{COHORT}{gs_panel.MATRIX_SUFFIX}"
    path.write_bytes(path.read_bytes()[:-8])
    before = sorted(p.name for p in tmp_path.iterdir())
    with pytest.raises((EOFError, OSError)):
        gs_panel.load_gs_panel(tmp_path, verify_file_checksums=False)
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    _write_panel(tmp_path)
    panel = gs_panel.load_gs_panel(tmp_path)
    assert panel.genotypes.flags.c_contiguous
    assert panel.genotypes.dtype == np.float64
    assert panel.genotypes.flags.owndata


def test_matrix_shape_cannot_overrun_allocation(tmp_path):
    _write_panel(tmp_path)
    path = tmp_path / f"{COHORT}{gs_panel.MATRIX_SUFFIX}"
    with gzip.open(path, "at") as handle:
        handle.write("Chr1:300:A:G\t0\t0\t0\n")
    with pytest.raises(ValueError, match="shape"):
        gs_panel.load_gs_panel(tmp_path, verify_file_checksums=False)


MASKED_FIXTURE = Path(__file__).parent / "fixtures" / "gs_panel_producer_v3" / "masked"
MASKED_MANIFEST = "masked" + gs_panel.MANIFEST_SUFFIX


def _copy_masked_panel(tmp_path, manifest_change=None):
    panel_dir = tmp_path / "panel"
    shutil.copytree(MASKED_FIXTURE, panel_dir)
    if manifest_change is not None:
        path = panel_dir / MASKED_MANIFEST
        manifest = json.loads(path.read_text())
        manifest_change(manifest)
        path.write_text(json.dumps(manifest))
    return panel_dir


def test_real_producer_quality_masked_output():
    """Schema 3 from the producer's own DP/GQ mask (see the fixture README)."""
    panel = gs_panel.load_gs_panel(MASKED_FIXTURE)
    assert panel.manifest["schema_version"] == 3
    assert len(panel.manifest["containers"]) == 10
    np.testing.assert_equal(
        panel.genotypes,
        np.array([[-1, np.nan, 0], [np.nan, np.nan, np.nan], [1, -1, -1]]),
    )
    missingness = panel.missingness
    assert missingness.total_cells == 9
    assert missingness.missing_cells == 4
    # NA's three calls failed DP, GQ, or both; 001 at Chr1:200 was ./. in the VCF.
    assert missingness.quality_masked_cells == 3
    assert missingness.other_missing_cells == 1
    assert missingness.quality_masked_by_sample == (0, 3, 0)
    assert missingness.quality_masked_by_variant == (1, 1, 1)
    assert (
        missingness.quality_mask_policy_hash
        == (panel.manifest["genotype_quality_mask"]["policy_hash"])
    )


@pytest.mark.parametrize("cohort", ["producer", "empty"])
def test_unmasked_panels_report_no_quality_masked_cells(cohort):
    panel = gs_panel.load_gs_panel(
        Path(__file__).parent / "fixtures" / "gs_panel_producer_v2" / cohort
    )
    assert panel.missingness.quality_masked_cells == 0
    assert panel.missingness.quality_mask_policy_hash is None
    assert panel.missingness.other_missing_cells == int(np.isnan(panel.genotypes).sum())


def _drop_block(manifest):
    del manifest["genotype_quality_mask"]


def _extra_block_key(manifest):
    manifest["genotype_quality_mask"]["note"] = "x"


def _disabled_block(manifest):
    manifest["genotype_quality_mask"]["enabled"] = False


def _nan_flag_false(manifest):
    manifest["genotype_quality_mask"]["matrix_nan_includes_quality_masked_calls"] = (
        False
    )


def _edited_policy(manifest):
    manifest["genotype_quality_mask"]["policy"]["min_dp"] = 6


def _no_thresholds(manifest):
    block = manifest["genotype_quality_mask"]
    block["policy"].update(min_dp=None, min_gq=None)
    block["policy_hash"] = gs_panel.canonical_json_hash(block["policy"])


def _unknown_policy_schema(manifest):
    block = manifest["genotype_quality_mask"]
    block["policy"]["schema"] = "gs_genotype_quality_policy_v2"
    block["policy_hash"] = gs_panel.canonical_json_hash(block["policy"])


def _unrecorded_masked_vcf(manifest):
    del manifest["checksums"][manifest["genotype_quality_mask"]["quality_masked_vcf"]]


def _v2_with_block(manifest):
    manifest["schema_version"] = 2


@pytest.mark.parametrize(
    "change,match",
    [
        (_drop_block, "requires the 'genotype_quality_mask' block"),
        (_extra_block_key, "unexpected 'genotype_quality_mask' keys"),
        (_disabled_block, "enabled' must be true"),
        (_nan_flag_false, "matrix_nan_includes_quality_masked_calls"),
        (_edited_policy, "policy_hash does not match"),
        (_no_thresholds, "at least one must be set"),
        (_unknown_policy_schema, "unsupported genotype quality policy"),
        (_unrecorded_masked_vcf, "quality_masked_vcf"),
        (_v2_with_block, "defined only for manifest schema_version 3"),
    ],
)
def test_quality_mask_block_is_required_exactly_for_schema_3(tmp_path, change, match):
    panel_dir = _copy_masked_panel(tmp_path, change)
    with pytest.raises(ValueError, match=match):
        gs_panel.load_gs_panel(panel_dir)


SAMPLE_META = gs_panel.SAMPLE_METADATA_SUFFIX
VARIANT_META = gs_panel.VARIANT_METADATA_SUFFIX
MASKED_COLUMN = gs_panel.QUALITY_MASKED_COLUMN


@pytest.mark.parametrize(
    "suffix,column,row,value,match",
    [
        (VARIANT_META, MASKED_COLUMN, None, None, "missing the 'quality_masked"),
        (SAMPLE_META, MASKED_COLUMN, 0, "2", "exceeds the matrix's nan cells"),
        (SAMPLE_META, MASKED_COLUMN, 1, "2", "totals differ between sample"),
        (VARIANT_META, MASKED_COLUMN, 0, "-1", "non-negative decimal integers"),
        (VARIANT_META, "missing_genotype_count", 0, "0", "does not match the matrix"),
    ],
)
def test_quality_masked_counts_are_reconciled_with_the_matrix(
    tmp_path, suffix, column, row, value, match
):
    panel_dir = _copy_masked_panel(tmp_path)
    path = panel_dir / f"masked{suffix}"
    frame = pd.read_table(path, dtype=str, keep_default_na=False)
    if row is None:
        frame = frame.drop(columns=column)
    else:
        frame.loc[row, column] = value
    frame.to_csv(path, sep="\t", index=False)
    with pytest.raises(ValueError, match=match):
        gs_panel.load_gs_panel(panel_dir, verify_file_checksums=False)


def test_unmasked_schema_rejects_a_quality_masked_column(tmp_path):
    rows = [
        {
            "sample_id": sample,
            "sample_index": index,
            gs_panel.QUALITY_MASKED_COLUMN: 0,
        }
        for index, sample in enumerate(SAMPLES)
    ]
    _write_panel(
        tmp_path, sample_metadata_rows=rows, manifest_overrides={"schema_version": 2}
    )
    with pytest.raises(ValueError, match="only manifest schema_version 3"):
        gs_panel.load_gs_panel(tmp_path)


def test_nan_counts_are_identical_in_small_blocks():
    rng = np.random.default_rng(47)
    matrix = rng.integers(-1, 2, (7, 5)).astype(np.float64)
    matrix[rng.random(matrix.shape) < 0.3] = np.nan
    by_sample, by_variant = gs_panel._count_nan(matrix, block_bytes=5)
    np.testing.assert_array_equal(by_sample, np.isnan(matrix).sum(axis=1))
    np.testing.assert_array_equal(by_variant, np.isnan(matrix).sum(axis=0))
