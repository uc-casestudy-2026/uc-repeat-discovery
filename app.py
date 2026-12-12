"""Urban Company repeat-booking discovery engine — Streamlit app.

Reads pre-computed data from data/processed (collected and AI-labelled offline). All numbers are computed
in code. The AI only writes summaries from evidence it is given (Ask the engine tab).
"""
import json, os, re
from collections import Counter
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from engine.codebook import CODEBOOK, CONTROLLABILITY, RESEARCH_QUESTIONS
from engine.analyze import opportunity_scores, EMPTY, RETURNERS, AT_RISK

ROOT = Path(__file__).resolve().parent
PROC, EVAL = ROOT / "data" / "processed", ROOT / "eval"
st.set_page_config(page_title="UC repeat-booking discovery engine", page_icon="🔎", layout="wide")

# Colour-blind-safe palette (Okabe-Ito)
BLUE, ORANGE, GREY, GREEN = "#0072B2", "#E69F00", "#999999", "#009E73"


def nice(v):
    return str(v).replace("_", " ").capitalize()


@st.cache_data
def load():
    core = [json.loads(l) for l in open(PROC / "core.jsonl", encoding="utf-8")]
    summary = json.load(open(PROC / "summary.json"))
    funnel = json.load(open(PROC / "funnel.json"))
    golden = json.load(open(EVAL / "golden_report.json")) if (EVAL / "golden_report.json").exists() else None
    fails = [json.loads(l) for l in open(PROC / "label_failures.jsonl", encoding="utf-8")] \
        if (PROC / "label_failures.jsonl").exists() else []
    context = json.load(open(PROC / "business_context.json")) if (PROC / "business_context.json").exists() else []
    return core, summary, funnel, golden, fails, context


core, summary, funnel, golden, fails, context = load()
df = pd.DataFrame([{**{k: v for k, v in r.items() if k != "label"}, **r["label"]} for r in core])

st.title("Why do Urban Company customers book again, or not?")
st.caption(f"AI discovery engine · {summary['n_core']} labelled posts from {sum(funnel['raw'].values()):,} collected · "
           "Research tool for a product case study. Not affiliated with Urban Company. "
           "Quotes are unverified public user claims.")

tabs = st.tabs(["Opportunity areas", "Research questions", "Returners vs at-risk", "Segments",
                "Ask the engine", "Evidence explorer", "Bias check", "Quality and evals", "How it works"])

# ---------------- 1. Opportunity areas ----------------
with tabs[0]:
    st.subheader("Which unmet needs could move 90-day repeat booking, from the customer's side?")
    st.markdown("**Score = posts × (1 + w₁ × share at risk) × (1 + w₂ × share where nothing went wrong) × "
                "controllability.** Top = 100. Controllability is our judgement of how much a customer-side "
                "product can act on the need without touching price, discounts, memberships or how "
                "professionals are paid or managed. Move the sliders to test it.")
    c1, c2 = st.columns(2)
    w1 = c1.slider("w₁: weight on closeness to not returning", 0.0, 3.0, 1.0, 0.25)
    w2 = c2.slider("w₂: weight on 'nothing went wrong' (the brief asks for this)", 0.0, 3.0, 1.0, 0.25)
    with st.expander("Edit controllability (0 = only pros/pricing can fix it, 1 = fully customer-side)"):
        ctrl = {k: st.slider(nice(k), 0.0, 1.0, float(v), 0.1, key=f"c_{k}") for k, v in CONTROLLABILITY.items()}
    opp = pd.DataFrame(opportunity_scores(core, ctrl, w1, w2))
    if not opp.empty:
        opp["Need"] = opp["need"].map(nice)
        fig = px.bar(opp.sort_values("score"), x="score", y="Need", orientation="h", text="score",
                     color_discrete_sequence=[BLUE], hover_data=["posts", "at_risk_pct", "no_bad_exp_pct", "controllability"])
        fig.update_layout(height=420, margin=dict(l=0, r=10, t=10, b=0), xaxis_title="Score (top = 100)", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(opp[["Need", "score", "posts", "at_risk_pct", "no_bad_exp_pct", "controllability"]]
                     .rename(columns={"at_risk_pct": "% at risk", "no_bad_exp_pct": "% nothing went wrong"}),
                     hide_index=True, use_container_width=True)
    st.info("Counts under 15 show a pattern, not its size.")

# ---------------- 2. Research questions ----------------
with tabs[1]:
    st.subheader("Answers to the brief's questions, counted in code")
    cA, cB = st.columns(2)
    weighted = cA.toggle("Reweight store reviews to the app's real star mix (corrects for angry-reviewer bias)", value=True)
    rnd_only = cB.toggle("Random sample only (to judge how common something is)", value=False,
                         help="The targeted sample was picked because it mentions locals, price or rebooking, "
                              "so it shows how people describe these things, not how often they happen.")
    for q, text in RESEARCH_QUESTIONS.items():
        fields = [f for f, s in CODEBOOK.items() if s["rq"] == q]
        if not fields:
            continue
        with st.expander(f"Q{q}. {text}", expanded=q in (3, 4)):
            cols = st.columns(len(fields))
            for col, f in zip(cols, fields):
                key = ("random_weighted" if weighted else "random") if rnd_only else ("weighted" if weighted else "all")
                c = summary["research_questions"][str(q)][f][key]
                if c:
                    d = pd.DataFrame({"value": [nice(k) for k in c], "posts": [round(v, 1) for v in c.values()]})
                    fig = px.bar(d, x="posts", y="value", orientation="h", color_discrete_sequence=[BLUE],
                                 title=CODEBOOK[f]["question"])
                    fig.update_layout(height=60 + 28 * len(d), margin=dict(l=0, r=0, t=40, b=0), yaxis_title="",
                                      yaxis={"categoryorder": "total ascending"}, title_font_size=14)
                    col.plotly_chart(fig, use_container_width=True)

# ---------------- 3. Returners vs at-risk ----------------
with tabs[2]:
    st.subheader("What separates people who come back from people who don't, in their own words")
    f = st.selectbox("Compare on", list(summary["compare"].keys()), format_func=nice, index=2)
    cmp = summary["compare"][f]
    st.caption(f"Returners (repeat user or says they will return): {cmp['n_returners']} posts · "
               f"At risk (undecided or will not return): {cmp['n_at_risk']} posts")
    d = pd.DataFrame(cmp["rows"])
    d = d[~d["value"].isin(EMPTY)]
    if not d.empty:
        long = pd.concat([pd.DataFrame({"value": d["value"].map(nice), "group": "Returners", "pct": d["returners_pct"]}),
                          pd.DataFrame({"value": d["value"].map(nice), "group": "At risk", "pct": d["at_risk_pct"]})])
        fig = px.bar(long, x="pct", y="value", color="group", barmode="group", orientation="h",
                     color_discrete_map={"Returners": BLUE, "At risk": ORANGE}, pattern_shape="group",
                     pattern_shape_map={"Returners": "", "At risk": "/"})
        fig.update_layout(height=80 + 40 * len(d), xaxis_title="% of the group's posts", yaxis_title="",
                          margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)

# ---------------- 4. Segments ----------------
with tabs[3]:
    st.subheader("How patterns differ by category, city, household and how they found Urban Company")
    seg = st.radio("Segment by", ["category", "city", "household", "acquisition"], horizontal=True, format_func=nice)
    metric = st.radio("Show", ["repeat_status", "unmet_need", "turn_to_next"], horizontal=True, format_func=nice)
    t = summary["segments"][seg][metric]
    if t:
        tab = pd.DataFrame(t).fillna(0).astype(int).T
        tab.index = tab.index.map(nice)
        tab.columns = tab.columns.map(nice)
        tab.insert(0, "Posts", tab.sum(axis=1))
        st.dataframe(tab, use_container_width=True)
        st.caption("Most posts do not state city, household or acquisition. Small rows show a pattern, not its size.")

# ---------------- 5. Ask the engine ----------------
with tabs[4]:
    st.subheader("Ask a question; the answer uses only matched evidence")
    q = st.text_input("Question", "Why do people go back to a local technician after using Urban Company?")
    k = st.slider("Posts to use as evidence", 5, 30, 15)
    if st.button("Ask", type="primary") and q:
        words = [w for w in re.findall(r"[a-z]{4,}", q.lower()) if w not in {"what", "why", "when", "does", "people", "their", "they", "with", "from", "after", "urban", "company"}]
        def score(r):
            blob = (r["text"] + " " + " ".join(str(v) for v in r["label"].values())).lower()
            return sum(blob.count(w) for w in words)
        hits = sorted(core, key=score, reverse=True)[:k]
        hits = [h for h in hits if score(h) > 0]
        if not hits:
            st.warning("No matching evidence. Try other words.")
        else:
            ev = "\n".join(f"[{i+1}] ({h['source']}) {h['label']['quote']}" for i, h in enumerate(hits))
            answer = None
            key = st.secrets.get("GROQ_API_KEY", os.environ.get("GROQ_API_KEY")) if hasattr(st, "secrets") else os.environ.get("GROQ_API_KEY")
            if key:
                try:
                    from groq import Groq
                    r = Groq(api_key=key).chat.completions.create(
                        model="openai/gpt-oss-120b", temperature=0, reasoning_effort="low", max_tokens=900,
                        messages=[{"role": "system", "content": "Answer ONLY from the numbered evidence. Cite like [3]. "
                                   "If the evidence does not answer it, say so. 120 words max. No numbers that are not in the evidence."},
                                  {"role": "user", "content": f"Question: {q}\n\nEvidence:\n{ev}"}])
                    answer = r.choices[0].message.content.strip()
                    cited = {int(x) for x in re.findall(r"\[(\d+)\]", answer)}
                    if not cited or max(cited) > len(hits):
                        answer = None
                except Exception:
                    answer = None
            if answer:
                st.markdown(answer)
                st.caption("AI summary checked by code: it must cite evidence numbers that exist.")
            else:
                st.info("AI summary unavailable or failed its check. Showing the evidence only.")
            st.markdown("**Evidence (verbatim quotes)**")
            for i, h in enumerate(hits):
                st.markdown(f"[{i+1}] *{h['label']['quote']}* — {h['source'].replace('_', ' ')}, {h.get('date','')}, "
                            f"{nice(h['label']['repeat_status'])}")

# ---------------- 6. Evidence explorer ----------------
with tabs[5]:
    st.subheader("Every labelled post")
    c0, c1, c2, c3 = st.columns(4)
    strat = c0.multiselect("Sample", sorted(df["stratum"].unique()))
    src = c1.multiselect("Source", sorted(df["source"].unique()))
    need = c2.multiselect("Unmet need", sorted(df["unmet_need"].unique()), format_func=nice)
    rs = c3.multiselect("Repeat status", sorted(df["repeat_status"].unique()), format_func=nice)
    text = st.text_input("Text contains")
    v = df.copy()
    if strat: v = v[v["stratum"].isin(strat)]
    if src: v = v[v["source"].isin(src)]
    if need: v = v[v["unmet_need"].isin(need)]
    if rs: v = v[v["repeat_status"].isin(rs)]
    if text: v = v[v["text"].str.contains(text, case=False, na=False)]
    st.caption(f"{len(v)} posts")
    st.dataframe(v[["stratum", "source", "date", "rating", "quote", "repeat_status", "turn_to_next", "non_return_reason",
                    "return_reason", "unmet_need", "category", "bad_experience", "url"]],
                 hide_index=True, use_container_width=True,
                 column_config={"url": st.column_config.LinkColumn("Link")})

# ---------------- 7. Bias check ----------------
with tabs[6]:
    st.subheader("Two biases, and what the engine does about them")
    st.markdown("**1. Public posts over-represent bad experiences.**")
    w = summary.get("star_weights") or {}
    c1, c2, c3 = st.columns(3)
    c1.metric("Store reviews describing a bad job", f"{summary['store_bad_pct']}%")
    c2.metric("Other-app reviews describing a bad job", f"{summary['alt_bad_pct']}%")
    hist = json.load(open(PROC / "store_histogram.json")) if (PROC / "store_histogram.json").exists() else {}
    if hist:
        tot = sum(hist.values())
        c3.metric("Play Store ratings that are 1★ (all users)", f"{100*hist['1']/tot:.1f}%")
        smp = Counter(r["rating"] for r in core if r["source"] in ("play_store", "app_store") and r.get("rating"))
        n = sum(smp.values()) or 1
        d = pd.DataFrame({"Stars": [f"{s}★" for s in range(1, 6)] * 2,
                          "Share %": [100 * hist[str(s)] / tot for s in range(1, 6)] + [100 * smp.get(s, 0) / n for s in range(1, 6)],
                          "Group": ["All Play Store ratings"] * 5 + ["Our sample of written reviews"] * 5})
        fig = px.bar(d, x="Stars", y="Share %", color="Group", barmode="group",
                     color_discrete_map={"All Play Store ratings": BLUE, "Our sample of written reviews": ORANGE})
        fig.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
    st.markdown("What we do: (a) every store review is reweighted so the star mix matches all ratings "
                f"(weights by star: {w}); (b) every theme is also counted only among posts where nothing went wrong; "
                "(c) the opportunity score rewards needs raised by people who had no bad experience.")
    st.markdown("**2. People who just stop booking leave no trace.**")
    sl = summary["silent_leaver_proxy"]
    st.markdown("What we do: (a) we collected reviews of the apps people use *instead* (Snabbit, Pronto, Housy, "
                "NoBroker, YesMadam), which show where customers go without complaining; (b) we count, among posts "
                "with no bad experience, who people turn to next; (c) the interviews deliberately include people who "
                "did not book again, and ask about the next need, not the last job.")
    alt = df[(df["source"] == "alt_apps_play") & (df["bad_experience"] != "yes")]
    if len(alt):
        c = alt["turn_to_next"][~alt["turn_to_next"].isin(EMPTY)].value_counts()
        st.markdown(f"Among {len(alt)} other-app reviews with no bad experience, people turn next to:")
        st.dataframe(pd.DataFrame({"Turn to": c.index.map(nice), "Posts": c.values}), hide_index=True)

# ---------------- 8. Quality ----------------
with tabs[7]:
    st.subheader("How we checked the AI")
    total = summary["n_core"] + len(fails)
    st.markdown(f"- **{total}** posts sent to the AI; **{summary['n_core']}** passed every code check; "
                f"**{sum(1 for f in fails if f['status']=='off_topic')}** marked off-topic; "
                f"**{sum(1 for f in fails if f['status']=='failed_gates')}** failed checks twice and were excluded.")
    fr = Counter(e.split(" (")[0][:60] for f in fails if f["status"] == "failed_gates" for e in f.get("errors", []))
    if fr:
        st.dataframe(pd.DataFrame({"Why excluded": list(fr), "Times": list(fr.values())}), hide_index=True)
    if golden:
        st.markdown(f"**Golden set:** {golden['n_items']} posts labelled by hand, blind to the AI. "
                    f"Agreement: **{golden['overall_agreement']}%** overall, **{golden['product_fields_agreement']}%** "
                    "on the fields that drive product decisions (unmet need, who they turn to, why they don't return).")
        st.dataframe(pd.DataFrame({"Field": [nice(k) for k in golden["per_field"]], "Agreement %": list(golden["per_field"].values())}),
                     hide_index=True)
        with st.expander("Where the AI disagreed with the human label"):
            st.dataframe(pd.DataFrame(golden["misses"]), hide_index=True, use_container_width=True)

# ---------------- 9. How it works ----------------
with tabs[8]:
    st.subheader("Pipeline")
    st.markdown(f"""
1. **Collect** public posts: {', '.join(f'{nice(k)} {v:,}' for k, v in funnel['raw'].items())}.
   App-store RSS, Google Play's public review feed, and reviews of alternative apps. Reddit, YouTube and Trustpilot
   were attempted; they block automated access from our server, and we did not try to get around that.
2. **Filter** to posts about choosing or re-choosing a home-service provider: {', '.join(f'{nice(k)} {v:,}' for k, v in funnel['kept'].items())}.
3. **Sample** with a fixed seed, stratified by source, at most 2 per thread: {sum(funnel['sample'].values())} posts
   ({', '.join(f'{k} {v}' for k, v in funnel.get('sample_by_stratum', {}).items())}). The *random* part shows how common
   things are; the *targeted* part (posts that mention locals, price, rebooking, "next time") shows how people describe them.
4. **AI labels** each post against a fixed codebook of {len(CODEBOOK)} fields tied to the brief's questions, with a word-for-word quote (Groq, gpt-oss-120b, temperature 0).
5. **Code checks** every label: the quote must exist in the post, every value must be in the codebook, logic rules must hold. One retry, then excluded.
6. **Code counts** everything, reweights store reviews to the real star mix, compares returners with at-risk users, and scores opportunities.
7. **Golden set**: 20 posts labelled by hand, blind to the AI, to measure agreement.
""")
    if context:
        st.subheader("Business context from Urban Company's public filings")
        for c in context:
            st.markdown(f"- {c['fact']} ([source]({c['url']}))")
    st.caption("Code: github repo linked from the case-study deck.")
