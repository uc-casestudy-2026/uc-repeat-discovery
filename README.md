# Urban Company repeat-booking discovery engine

An AI discovery engine for a product case study: **why do Urban Company customers book another service within 90 days, or not?**
Not affiliated with Urban Company. Research tool only; quotes are unverified public user claims.

## What it does
1. **Collect** public feedback (`engine/collect.py`): Google Play and App Store reviews of Urban Company, plus Play Store reviews of the apps people use instead (Snabbit, Pronto, Housy, NoBroker, YesMadam). Public endpoints only; no logins, no Urban Company app or logged-in pages.
2. **Filter and sample** (`engine/filter.py`): keyword filter, then a fixed-seed sample stratified by source, max 2 per thread. A *random* stratum shows how common things are; a *targeted* stratum (posts mentioning locals, price, rebooking, "next time") shows how people describe them.
3. **AI labelling** (`engine/label.py`): Groq (gpt-oss-120b, then gpt-oss-20b once the daily quota ran out), temperature 0, a fixed codebook of 13 fields tied to the brief's research questions (`engine/codebook.py`), plus a word-for-word quote.
4. **Quality gates in code** (`engine/gates.py`): the quote must appear in the post, every value must be in the codebook, logic rules must hold. One retry, then the record is excluded and logged.
5. **Analysis in code** (`engine/analyze.py`): counts per research question, returners vs at-risk, segments, bias corrections (store reviews reweighted to the app's real star mix), opportunity scores.
6. **Golden set** (`engine/golden.py`): 20 posts labelled by hand, blind to the AI; field-by-field agreement.
7. **App** (`app.py`): Streamlit, reads the processed data in `data/processed`.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
To re-collect and re-label: `pip install -r requirements-collect.txt`, set `GROQ_API_KEY`, then
`python -m engine.collect all && python -m engine.filter && python -m engine.label && python -m engine.analyze`.

Tests: `pytest -q`
