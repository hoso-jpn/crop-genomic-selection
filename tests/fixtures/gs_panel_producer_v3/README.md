# Producer integration fixture: manifest schema 3 (DP/GQ quality mask)

This tiny, wholly synthetic panel was emitted by the actual upstream
`bin/build_gs_panel.py` CLI with `--genotype-quality-mask --genotype-min-dp 5
--genotype-min-gq 20`, and its manifest by `build_gs_panel_manifest.build_manifest`
with `genotype_quality_mask_block`, from
[crop-variant-pipeline (formerly adzuki-snp-pipeline) at dcac7a4](https://github.com/hoso-jpn/crop-variant-pipeline/tree/dcac7a45772c6655ad6bec3a55411611c8151ed8)
(contract: `docs/gs_panel_data_contract.md`, "Schema v3: only for a masked panel").

It covers calls masked for low DP, low GQ and both, a phased masked call, a
call already missing in the VCF (`./.`, not masked), the appended
`quality_masked_genotype_count` metadata column, and manifest schema 3.

Rebuild with `python tests/fixtures/gs_panel_producer_v3/regenerate.py /path/to/producer`.
The script requires that exact producer commit and contains the full synthetic
VCF input. The policy JSON and the quality-masked VCF are written to a temporary
directory: their checksums are recorded in the manifest as the producer does,
but the files are not distributed, because the loader reads only the matrix and
the two metadata files. The fixed run ID/timestamp and `fixture/unused:synthetic`
container identities are placeholders, not evidence of a Nextflow or container
run. No real data, threshold calibration, variant-calling result, performance
claim, or biological validation is included.
