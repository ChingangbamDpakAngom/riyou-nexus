"""Name-set matching: exact, alias, guarded fuzzy (suffix-preserving), one-to-one + P/R/F1."""

from __future__ import annotations

from exdeval.eval.matching import match_names
from exdeval.eval.metrics import evaluate, prf_from_counts

ALIASES = {"cnndm": "CNN/DailyMail", "rougel": "ROUGE-L"}


def test_exact_ignores_punctuation_and_parentheticals():
    cm = match_names(["CNN/DailyMail"], ["CNN/Daily Mail (CNNDM)"], aliases={})
    assert len(cm.matched) == 1
    assert cm.matched[0].method == "exact"


def test_alias_table():
    cm = match_names(["CNN/DailyMail"], ["cnndm"], aliases=ALIASES)
    assert len(cm.matched) == 1
    assert cm.matched[0].method == "alias"


def test_guarded_fuzzy_strips_qualifiers():
    # 'ROUGE-1 F1' ~ 'ROUGE-1' (F1 qualifier); 'BART-large (MLE-trained)' ~ 'BART'.
    cm = match_names(["ROUGE-1", "BART"], ["ROUGE-1 F1", "BART-large (MLE-trained)"], aliases={})
    assert len(cm.matched) == 2


def test_suffixes_are_preserved():
    # The discriminating suffix must block a match.
    assert match_names(["ROUGE-1"], ["ROUGE-2"], aliases={}).matched == []
    assert match_names(["ROUGE-L"], ["ROUGE-1"], aliases={}).matched == []
    # ...but the right suffix still matches.
    assert len(match_names(["ROUGE-2"], ["ROUGE-2 F1"], aliases={}).matched) == 1


def test_one_to_one_each_gold_matched_once():
    cm = match_names(["BART"], ["BART-large (MLE-trained)", "BART-large (RL-tuned)"], aliases={})
    assert len(cm.matched) == 1
    assert len(cm.unmatched_pred) == 1  # the second BART variant is a false positive


def test_prf_from_counts():
    p = prf_from_counts(tp=2, fp=2, fn=1)
    assert p.precision == 0.5  # 2 / (2+2)
    assert p.recall == round(2 / 3, 4)  # 2 / (2+1)
    assert p.f1 == round(2 * 0.5 * (2 / 3) / (0.5 + 2 / 3), 4)


def test_evaluate_aggregates_per_category():
    gold = {
        "p1": {
            "datasets": [{"name": "CNN/DailyMail"}, {"name": "XSum"}],
            "baselines": [],
            "metrics": [{"name": "ROUGE-1"}],
        }
    }
    pred = {
        "p1": {
            "datasets": [{"name": "CNN/Daily Mail (CNNDM)"}],
            "baselines": [],
            "metrics": [{"name": "ROUGE-1 F1"}, {"name": "BLEU"}],
        }
    }
    rep = evaluate(gold, pred, aliases={})
    ds = rep["per_category"]["datasets"]["micro"]
    assert (ds["tp"], ds["fp"], ds["fn"]) == (1, 0, 1)  # matched CNN/DM, missed XSum
    mt = rep["per_category"]["metrics"]["micro"]
    assert (mt["tp"], mt["fp"], mt["fn"]) == (1, 1, 0)  # ROUGE-1 matched; BLEU is a false positive
