# Test Corpus — 10 Papers (pipeline smoke test)

> **Purpose:** exercise the pipeline end to end on a corpus that is *not* the scored fifty
> and *not* the held-out validation ten. Used to verify a clean install from a fresh clone.
> **Source:** ACL 2022, Volume 1 (Long Papers). Titles, authors and anthology IDs were read
> from the ACL Anthology volume listing, not from memory.
> **Disjointness:** checked against all 60 anthology IDs already in
> `corpus_papers_list.md` (50 scored) and `validation_papers_list.csv` (10 validation) —
> no overlap with either.

---

## ACL 2022 (Long Papers)
*10 papers · Proceedings of the 60th Annual Meeting of the ACL, Volume 1*

| # | Title | Authors | NLP Task | Anthology Page | Direct PDF | Note |
|---|-------|---------|----------|---------------|------------|------|
| 1 | AlephBERT: Language Model Pre-training and Evaluation from Sub-Word to Sentence Level | Amit Seker, Elron Bandel, Dan Bareket, Idan Brusilovsky, Refael Greenfeld, Reut Tsarfaty | Language Model Pre-training | [🔗 View](https://aclanthology.org/2022.acl-long.4/) | [📄 PDF](https://aclanthology.org/2022.acl-long.4.pdf) | ✅ Include |
| 2 | Overlap-based Vocabulary Generation Improves Cross-lingual Transfer Among Related Languages | Vaidehi Patil, Partha Talukdar, Sunita Sarawagi | Cross-lingual Transfer | [🔗 View](https://aclanthology.org/2022.acl-long.18/) | [📄 PDF](https://aclanthology.org/2022.acl-long.18.pdf) | ✅ Include |
| 3 | Long-range Sequence Modeling with Predictable Sparse Attention | Yimeng Zhuang, Jing Zhang, Mei Tu | Efficient Attention | [🔗 View](https://aclanthology.org/2022.acl-long.19/) | [📄 PDF](https://aclanthology.org/2022.acl-long.19.pdf) | ✅ Include |
| 4 | Improving Personalized Explanation Generation through Visualization | Shijie Geng, Zuohui Fu, Yingqiang Ge, Lei Li, Gerard de Melo, Yongfeng Zhang | Explanation Generation | [🔗 View](https://aclanthology.org/2022.acl-long.20/) | [📄 PDF](https://aclanthology.org/2022.acl-long.20.pdf) | ✅ Include |
| 5 | Modeling U.S. State-Level Policies by Extracting Winners and Losers from Legislative Texts | Maryam Davoodi, Eric Waltenburg, Dan Goldwasser | Computational Social Science | [🔗 View](https://aclanthology.org/2022.acl-long.22/) | [📄 PDF](https://aclanthology.org/2022.acl-long.22.pdf) | ✅ Include |
| 6 | Towards Comprehensive Patent Approval Predictions: Beyond Traditional Document Classification | Xiaochen Gao, Zhaoyi Hou, Yifei Ning, Kewen Zhao, Beilei He, Jingbo Shang, Vish Krishnan | Document Classification | [🔗 View](https://aclanthology.org/2022.acl-long.28/) | [📄 PDF](https://aclanthology.org/2022.acl-long.28.pdf) | ✅ Include |
| 7 | Cross-Utterance Conditioned VAE for Non-Autoregressive Text-to-Speech | Yang Li, Cheng Yu, Guangzhi Sun, Hua Jiang, Fanglei Sun, Weiqin Zu, Ying Wen, Yang Yang, Jun Wang | Text-to-Speech | [🔗 View](https://aclanthology.org/2022.acl-long.30/) | [📄 PDF](https://aclanthology.org/2022.acl-long.30.pdf) | ✅ Include |
| 8 | Mix and Match: Learning-free Controllable Text Generation using Energy Language Models | Fatemehsadat Mireshghallah, Kartik Goyal, Taylor Berg-Kirkpatrick | Controllable Generation | [🔗 View](https://aclanthology.org/2022.acl-long.31/) | [📄 PDF](https://aclanthology.org/2022.acl-long.31.pdf) | ✅ Include |
| 9 | So Different Yet So Alike! Constrained Unsupervised Text Style Transfer | Abhinav Ramesh Kashyap, Devamanyu Hazarika, Min-Yen Kan, Roger Zimmermann, Soujanya Poria | Text Style Transfer | [🔗 View](https://aclanthology.org/2022.acl-long.32/) | [📄 PDF](https://aclanthology.org/2022.acl-long.32.pdf) | ✅ Include |
| 10 | Multilingual Knowledge Graph Completion with Self-Supervised Adaptive Graph Alignment | Zijie Huang, Zheng Li, Haoming Jiang, Tianyu Cao, Hanqing Lu, Bing Yin, Karthik Subbian, Yizhou Sun, Wei Wang | Knowledge Graph Completion | [🔗 View](https://aclanthology.org/2022.acl-long.36/) | [📄 PDF](https://aclanthology.org/2022.acl-long.36.pdf) | ✅ Include |

---

## Notes on the two titles I corrected

The Anthology's HTML renders some titles without a space where a `<fixed-case>` tag ends.
Two came off the page mangled and are written correctly above:

- #6 read `Predictions:Beyond` → `Predictions: Beyond`
- #8 read `Generationusing` → `Generation using`

Only whitespace was changed. Anthology IDs, authors and every other character are as
published — and the ID is what the downloader actually resolves, so a title fix cannot
affect which PDF is fetched.

## Why these ten

Chosen for topical spread rather than convenience, so the extractor meets a range of paper
shapes: pre-training, cross-lingual transfer, model efficiency, explanation generation,
computational social science, document classification, speech, controllable generation,
style transfer and knowledge graphs. A corpus of ten near-identical summarisation papers
would test the pipeline far more weakly.
