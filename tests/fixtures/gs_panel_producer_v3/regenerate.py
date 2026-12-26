"""Rebuild the schema 3 (DP/GQ quality-masked) fixture with the pinned producer.

Usage: python tests/fixtures/gs_panel_producer_v3/regenerate.py /path/to/producer
No network access, real cohort data, variant calling, or containers are used.
"""

import argparse
import gzip
import hashlib
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

PRODUCER_COMMIT = "dcac7a45772c6655ad6bec3a55411611c8151ed8"
COHORT = "masked"
MIN_DP = 5
MIN_GQ = 20

HEADER = (
    "##fileformat=VCFv4.2\n"
    '##INFO=<ID=AC,Number=A,Type=Integer,Description="Allele count">\n'
    '##INFO=<ID=AN,Number=1,Type=Integer,Description="Allele number">\n'
    '##INFO=<ID=AF,Number=A,Type=Float,Description="Allele frequency">\n'
    '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
    '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Read depth">\n'
    '##FORMAT=<ID=GQ,Number=1,Type=Integer,Description="Genotype quality">\n'
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t001\tNA\tsample3\n"
)
# One call per masking reason (DP low, GQ low, both low), one call already
# missing in the VCF, and calls that pass. Phased calls are evaluated too.
VARIANTS = (
    "Chr1\t100\t.\tA\tT\t100\tPASS\tAC=3;AN=6;AF=0.5\tGT:DP:GQ"
    "\t0/0:12:40\t0|1:3:40\t1/1:15:50\n"
    "Chr1\t200\t.\tG\tC\t100\tPASS\tAC=2;AN=4;AF=0.5\tGT:DP:GQ"
    "\t./.:0:0\t1|1:20:10\t0/0:18:45\n"
    "Chr1\t300\t.\tC\tG\t100\tPASS\tAC=1;AN=6;AF=0.167\tGT:DP:GQ"
    "\t0/1:9:30\t0/0:2:5\t0/0:11:35\n"
)


def sha256(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("producer", type=Path)
    producer = parser.parse_args().producer.resolve()
    commit = subprocess.check_output(
        ["git", "-C", str(producer), "rev-parse", "HEAD"], text=True
    ).strip()
    if commit != PRODUCER_COMMIT:
        parser.error(f"expected producer commit {PRODUCER_COMMIT}, got {commit}")
    sys.path.insert(0, str(producer / "bin"))
    builder = runpy.run_path(str(producer / "bin/build_gs_panel_manifest.py"))
    quality = runpy.run_path(str(producer / "bin/gs_genotype_quality.py"))
    output = Path(__file__).resolve().parent / COHORT
    output.mkdir(exist_ok=True)
    names = {
        "matrix": f"{COHORT}.gs_panel.genotype_matrix.tsv.gz",
        "sample-metadata": f"{COHORT}.gs_panel.sample_metadata.tsv",
        "variant-metadata": f"{COHORT}.gs_panel.variant_metadata.tsv",
    }
    masked_vcf_name = f"{COHORT}.gs_panel.quality_masked.vcf.gz"
    policy_name = f"{COHORT}.gs_panel.genotype_quality_policy.json"
    with tempfile.TemporaryDirectory() as scratch:
        temporary = Path(scratch)
        vcf = temporary / "synthetic.vcf.gz"
        vcf.write_bytes(gzip.compress((HEADER + VARIANTS).encode(), mtime=0))
        command = [
            sys.executable,
            str(producer / "bin/build_gs_panel.py"),
            "--gs-pass-vcf",
            str(vcf),
            "--cohort-id",
            COHORT,
            "--sample-ploidy",
            "2",
            "--genotype-accounting-output",
            str(temporary / "accounting.tsv"),
            "--genotype-accounting-summary-output",
            str(temporary / "summary.txt"),
            "--genotype-quality-mask",
            "--genotype-min-dp",
            str(MIN_DP),
            "--genotype-min-gq",
            str(MIN_GQ),
            "--genotype-quality-policy-output",
            str(temporary / policy_name),
            "--quality-masked-vcf-output",
            str(temporary / masked_vcf_name),
        ]
        for option, name in names.items():
            command.extend([f"--{option}-output", str(output / name)])
        subprocess.run(command, check=True, capture_output=True, text=True)
        policy = quality["policy_from_document"](
            json.loads((temporary / policy_name).read_text(encoding="utf-8"))
        )
        # The policy JSON and masked VCF are recorded, not distributed: the
        # loader reads only the matrix and the two metadata files.
        checksums = {
            name: sha256(temporary / name) for name in (policy_name, masked_vcf_name)
        }
    checksums.update({name: sha256(output / name) for name in names.values()})
    containers = dict.fromkeys(
        (
            *builder["CONTAINER_PROCESS_NAMES"],
            *builder["QUALITY_MASK_CONTAINER_PROCESS_NAMES"],
        ),
        "fixture/unused:synthetic",
    )
    manifest = builder["build_manifest"](
        cohort_id=COHORT,
        pipeline_version="synthetic-fixture",
        git_commit=commit,
        containers=containers,
        sample_ploidy=2,
        snp_filter_params={},
        panel_status="populated",
        checksums=dict(sorted(checksums.items())),
        run_id=f"synthetic-{COHORT}",
        generated_at="2026-12-26T00:00:00Z",
        genotype_quality_mask=builder["genotype_quality_mask_block"](
            policy, masked_vcf_name
        ),
    )
    (output / f"{COHORT}.gs_panel.manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
