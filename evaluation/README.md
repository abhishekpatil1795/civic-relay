# Blind category comparison

A separate writer produced [90 synthetic reports](blind.csv) without access to the implementation, examples or vocabulary. Each language has six reports per category, including two High in each category. We recorded the file checksum before development, froze the classifier before running it, and used the same data for both methods. There was no human adjudication or field validation.

| Language | Character prototypes | MiniLM | Urgency correct, both | High missed, both |
|---|---:|---:|---:|---:|
| English | 16/30 | 23/30 | 20/30 | 10/12 |
| Hindi | 20/30 | 20/30 | 26/30 | 4/12 |
| Marathi | 17/30 | 20/30 | 24/30 | 6/12 |
| Total | 53/90 (58.9%) | 63/90 (70.0%) | 70/90 | 20/36 |

**Safety limitation.** Neither method is suitable for unattended emergency triage. Review incoming reports manually, including Routine predictions. The original 36-report fixture overlaps with the prototype vocabulary and gives a more optimistic estimate.

[Measured results](results.json) include all predictions before review. Median per-report inference was 1.524 ms for the existing method and 26.118 ms for the new one. The first MiniLM call including model initialization took 20.84 s on the shared CPU host. These are single-run observations with concurrent test activity, excluding HTTP, storage and duplicate search. This set contains no labelled duplicate pairs.

The optional [quantized multilingual MiniLM](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2) runs locally on CPU. The encoder mean-pools up to 128 tokens and compares normalized embeddings against short category examples by cosine similarity. A score below 0.30 falls back to Other. Confidence is capped by four times the margin between the leading two categories. Urgency, the duplicate vector and review threshold stay fixed. Scores are heuristic. Avoid tuning against this published set.

## Reproduce on Python 3.12

```sh
python -m pip install -r requirements-embedding.txt
python semantic.py
python compare.py
```

The download script checks the two model files against pinned SHA-256 digests. For a standalone worker install the app dependencies too, supply DATABASE_URL and REDIS_URL, and run `CATEGORY_MODEL=minilm python worker.py` in place of the standard worker. Use the same model configuration across workers. No weights are bundled with the free deployment. The default Compose and Render images use character prototypes. Allow extra RAM for the model and tokenizer. The test suite mocks the embedding provider.
