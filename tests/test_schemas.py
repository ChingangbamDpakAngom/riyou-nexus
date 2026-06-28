"""Schema round-trips; the model emits a design-only block that the pipeline wraps."""

from __future__ import annotations

from exdeval.schemas import ExperimentalDesign, GenerationRecord, Item, PaperRecord


def test_item_defaults():
    item = Item(name="ROUGE-L")
    assert item.citation == ""
    assert item.details == ""


def test_design_roundtrip():
    design = ExperimentalDesign(
        datasets=[Item(name="CNN/DailyMail", details="standard summarisation benchmark")],
        baselines=[Item(name="BART")],
        metrics=[Item(name="ROUGE-1"), Item(name="ROUGE-2"), Item(name="ROUGE-L")],
    )
    restored = ExperimentalDesign.model_validate(design.model_dump())
    assert restored == design
    assert restored.significance_tests == []  # present in schema, empty for now
    # Suffixes are discriminating: the three ROUGE variants are distinct items.
    assert [m.name for m in restored.metrics] == ["ROUGE-1", "ROUGE-2", "ROUGE-L"]


def test_generation_record_wraps_design_only():
    paper = PaperRecord(
        paper_id=38,
        title="SAPGraph",
        authors=["Alice"],
        year="2022",
        anthology_id="2022.aacl-main.44",
        link="https://aclanthology.org/2022.aacl-main.44/",
    )
    design = ExperimentalDesign(datasets=[Item(name="XSum")])
    record = GenerationRecord(
        **paper.model_dump(),
        experimental_design=design,
        provenance={"setup": 1, "prompt_version": "setup1.v1"},
    )
    dumped = record.model_dump()
    assert dumped["anthology_id"] == "2022.aacl-main.44"
    assert dumped["provenance"]["setup"] == 1
    assert GenerationRecord.model_validate_json(record.model_dump_json()) == record
