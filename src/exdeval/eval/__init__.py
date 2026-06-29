"""Automatic evaluation.

``matching`` does suffix-preserving name-set matching (exact → alias → guarded fuzzy, one-to-one);
``metrics`` aggregates per-category Precision / Recall / F1 over the corpus; ``compare`` aligns a
single paper's prediction against gold into row-level verdicts for inspection. All three share the
``Item`` / ``ExperimentalDesign`` schema and the ``data/lexicons`` alias table.
"""
