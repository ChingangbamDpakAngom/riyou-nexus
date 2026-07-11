"""The stem/serial resolver: serial parsing + manifest joins via tmp_config."""

from __future__ import annotations

from exdeval.paths import (
    annotation_path,
    pdf_path,
    row_for_stem,
    serial_of_stem,
    stem_for,
    stem_from_title,
)

SAPGRAPH_STEM = "38_SAPGraph_Structure-aware_Extractive_Summarization"


def test_serial_of_stem():
    assert serial_of_stem("38_SAPGraph_Structure-aware") == 38
    assert serial_of_stem("01_BRIO_Bringing_Order") == 1  # zero-padded serial parses to int
    assert serial_of_stem("no_serial_here") is None


def test_stem_from_title_bootstrap():
    # {serial:02d}_{TitleWords}, capped, punctuation -> single separators, hyphens kept.
    assert stem_from_title(1, "BRIO: Bringing Order to Abstractive Summarization") == (
        "01_BRIO_Bringing_Order_to_Abstractive_Summarization"
    )
    assert stem_from_title(38, "SAPGraph: Structure-aware Extractive Summarization") == (
        "38_SAPGraph_Structure-aware_Extractive_Summarization"
    )
    # capped at max_words; the serial round-trips back out via serial_of_stem
    capped = stem_from_title(7, "a b c d e f g h i j", max_words=3)
    assert capped == "07_a_b_c"
    assert serial_of_stem(capped) == 7
    assert stem_from_title(5, "!!! ???") == "05_paper"  # no usable words -> 'paper'


def test_stem_for_and_row_join(tmp_config):
    # paper_id 38 (and zero-padded serial 1) resolve to their stems.
    assert stem_for(38, config=tmp_config) == SAPGRAPH_STEM
    assert stem_for(1, config=tmp_config) == "01_BRIO_Bringing_Order_to_Abstractive_Summarization"

    row = row_for_stem(SAPGRAPH_STEM, config=tmp_config)
    assert row.paper_id == 38
    assert row.anthology_id == "2022.aacl-main.44"  # anthology_id lives in the record, not the name


def test_path_builders_use_stem(tmp_config):
    assert pdf_path(tmp_config, SAPGRAPH_STEM).name == f"{SAPGRAPH_STEM}.pdf"
    assert annotation_path(tmp_config, SAPGRAPH_STEM).name == f"{SAPGRAPH_STEM}.json"
