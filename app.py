import json
import time

import pandas as pd
import streamlit as st

import core
import db

st.set_page_config(page_title="Deutsch A1", page_icon="🇩🇪", layout="wide")
S = st.session_state

CSS = """<style>
.block-container{max-width:1000px;padding-top:4.5rem}
div[data-testid=stRadio] [role=radiogroup]>label{border:1px solid rgba(128,128,128,.35);border-radius:10px;padding:.5rem .9rem;margin-bottom:.3rem}
div[data-testid=stRadio] [role=radiogroup]>label:hover{border-color:#e4572e;background:rgba(228,87,46,.07)}
div[data-testid=stRadio] [role=radiogroup][aria-orientation=horizontal]>label{margin-right:.4rem}
.stButton>button{border-radius:10px}
.kind{display:inline-block;padding:.1rem .6rem;border-radius:999px;background:rgba(228,87,46,.14);color:#e4572e;font-size:.8rem;font-weight:600}
.sentence{font-size:1.4rem;padding:.6rem .9rem;border-radius:10px;border:1px dashed rgba(128,128,128,.5);min-height:3rem}
.card{font-size:2.2rem;font-weight:700;text-align:center;padding:2.2rem 1rem}
.card small{display:block;font-size:1rem;font-weight:400;opacity:.7;margin-top:.5rem}
</style>"""


@st.cache_data
def content():
    return core.load()


MAX_NUM = 9999
UML = "äöüßÄÖÜ"


def _reset(qs):
    for k in [k for k in S if k.startswith(("ans", "tile"))]:  # đáp án dạng danh sách (ghép từ) không tự xoá giữa các lượt
        del S[k]
    S.qs, S.i, S.fb, S.res, S.t0, S.run = qs, 0, None, [], time.time(), time.strftime("%Y%m%d%H%M%S")
    S.streak, S.best, S.started = 0, 0, time.time()


def start(n, only_tags=None, kinds=None):
    """Mọi Lektion; dạng bài lọc theo `kinds` (mặc định tất cả); core.pick dồn vào điểm yếu và chủ đề chưa kiểm tra."""
    c = content()
    df = db.attempts()
    pool = []
    nums = core.weighted_numbers(df, MAX_NUM)  # số hay sai lên trước; pick() lo tỉ trọng của tag zahlen
    for k in kinds or core.KINDS:
        for it in nums if k in ("num_to_word", "word_to_num") else c["items"][k]:
            tag = core.tag_of(k, it)
            if only_tags is None or tag in only_tags:
                pool.append((k, it, tag))
    hist = core.part_hist(df)  # ô (từ/cặp) hay sai được chọn nhiều hơn khi dựng bài nhiều ô
    _reset([core.make_question(k, it, c, hist=hist) for k, it in core.pick(pool, df, n, weak=True)])


def _finish(q, ok, given, **extra):
    S.res.append(dict(q=q, given=given, ok=ok, **extra))
    S.fb = ok
    S.streak = S.streak + 1 if ok else 0
    S.best = max(S.best, S.streak)
    if not ok and not q.get("retry"):  # sai thì hỏi lại đúng câu đó sau vài câu (một lần)
        S.qs.insert(min(S.i + 4, len(S.qs)), core.retry_question(q, extra.get("picks")))  # bài nhiều ô: chỉ hỏi lại ô sai


def check(q):
    if S.fb is not None:
        return
    secs = time.time() - S.t0
    if q["type"] in ("match", "table"):
        n = len(q["pairs"]) if q["type"] == "match" else len(core.PRONOUNS)
        given = [S.get(f"ans{S.i}_{j}") for j in range(n)]
        if any(g in (None, "") for g in given):
            return
        if q["type"] == "match" and not q.get("single"):
            for p, g in zip(q["pairs"], given):  # log từng cặp để thống kê từ vựng chính xác
                db.log(dict(id=f"vocab_match:{p['de']}", tag="vocab", kind="vocab_match", lektion=p["lektion"], topic=p["topic"],
                            prompt=f"Nối: {p['de']}", type="text", answer=p["vi"]), g == p["vi"], g, secs / len(given), run=S.run)
            _finish(q, core.grade(q, given), "; ".join(f"{p['de']} = {g}" for p, g in zip(q["pairs"], given)), picks=given)
            return
        ok = core.grade(q, given)  # nối cột / xếp nhóm / hộp từ / bảng chia: chấm cả bộ, nhưng log từng ô để biết nhóm/đoạn nào sai
        rows = core.part_attempts(q, given)
        for sub, pok, g in rows:
            db.log(sub, pok, g, secs / len(rows), run=S.run)
        _finish(q, ok, "; ".join(map(str, given)), picks=given)
        return
    given = S.get(f"ans{S.i}")
    if given in (None, "", []):
        return
    if q["type"] == "write":  # chấm một lần (LanguageTool chậm): log từng mục checklist + ngữ pháp/chính tả
        with st.spinner("Đang chấm…"):
            rep = core.check_writing(q, given)
        rows = core.write_attempts(q, rep)
        for sub, pok, g in rows:
            db.log(sub, pok, g, secs / len(rows), run=S.run)
        _finish(q, rep["ok"], given, rep=rep)
        return
    ok = core.grade(q, given)
    db.log(q, ok, given, secs, run=S.run)
    _finish(q, ok, " ".join(given) if isinstance(given, list) else str(given))


def add_char(ch):
    S[f"ans{S.i}"] = S.get(f"ans{S.i}", "") + ch


def add_tile(tok):
    S[f"ans{S.i}"] = [*S.get(f"ans{S.i}", []), tok]


def undo_tile(all_=False):
    S[f"ans{S.i}"] = [] if all_ else S.get(f"ans{S.i}", [])[:-1]


# Phím tắt (cài một lần vào trang cha): Enter = nút chính (Kiểm tra / Câu tiếp / Xem kết quả / Hiện đáp án / Nhớ rồi);
# 1-9 = chọn đáp án thứ n của câu trắc nghiệm, hoặc "Chưa nhớ" ở thẻ ghi nhớ.
_KEYS_JS = """<script>
const d = window.parent.document, w = window.parent;
if (w.__keyH) d.removeEventListener('keydown', w.__keyH, true);
w.__keyH = e => {
  if (e.repeat || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
  const t = e.target, typing = ['INPUT', 'TEXTAREA'].includes(t.tagName) && t.type !== 'radio';
  const btn = names => [...d.querySelectorAll('button')].find(x => names.includes(x.innerText.trim()));
  if (e.key === 'Enter') {
    if (t.tagName === 'TEXTAREA' || t.tagName === 'BUTTON' || (t.closest && t.closest('[data-baseweb="select"]'))) return;
    const b = btn(['Kiểm tra', 'Câu tiếp', 'Xem kết quả', 'Hiện đáp án', '✅ Nhớ rồi']);
    if (!b) return;
    e.preventDefault();
    if (t.blur) t.blur();                // chốt giá trị ô nhập trước khi nộp
    setTimeout(() => b.click(), 250);
  } else if (/^[1-9]$/.test(e.key) && !typing) {
    const no = btn(['😕 Chưa nhớ']);
    if (no && e.key === '1') { no.click(); return; }
    const main = d.querySelector('[data-testid="stMain"]') || d;
    const opts = main.querySelectorAll('[data-testid="stRadio"] [role="radiogroup"] label');
    if (opts[+e.key - 1]) { e.preventDefault(); opts[+e.key - 1].click(); }
  }
};
d.addEventListener('keydown', w.__keyH, true);
</script>"""


def speak_button(text):
    """Nút nghe bằng giọng tiếng Đức của trình duyệt (Web Speech API)."""
    t = json.dumps(text).replace("<", "\\u003c")
    st.iframe(f"""<button onclick="s(0.9)">🔊 Nghe</button> <button onclick="s(0.6)">🐢 Chậm</button>
<script>function s(r){{const u=new SpeechSynthesisUtterance({t});u.lang='de-DE';u.rate=r;
const v=speechSynthesis.getVoices().find(v=>v.lang.startsWith('de'));if(v)u.voice=v;speechSynthesis.cancel();speechSynthesis.speak(u)}}</script>""", height=45)


def render_input(q, key):
    t = q["type"]
    if t == "match":
        for j, p in enumerate(q["pairs"]):
            a, b = st.columns([1, 2])
            a.markdown(f"**{p['de']}**")
            b.selectbox(p["de"], q["options"], index=None, placeholder="Chọn nghĩa", key=f"{key}_{j}", label_visibility="collapsed")
    elif t == "table":
        for j, p in enumerate(core.PRONOUNS):
            a, b = st.columns([1, 3])
            a.markdown(f"**{p}**")
            if j in q["prefill"]:
                b.text_input(p, value=q["answer"][j], disabled=True, key=f"{key}_{j}", label_visibility="collapsed")
            else:
                b.text_input(p, key=f"{key}_{j}", label_visibility="collapsed", placeholder="Gõ dạng chia", autocomplete="off")
    elif t == "write":
        st.text_area("Bài viết", key=key, height=180, label_visibility="collapsed", placeholder=f"Viết ít nhất {q['min_words']} từ…")
        cols = st.columns(len(UML) + 5)
        for col, ch in zip(cols, UML):
            col.button(ch, key=f"c{ch}", on_click=add_char, args=(ch,), help="Chèn ký tự")
    elif t == "choice":
        st.radio("Chọn", q["options"], index=None, key=key, label_visibility="collapsed", horizontal=bool(q.get("inline")))
    elif t == "order":
        got = S.get(key) if isinstance(S.get(key), list) else []
        lines = bool(q.get("lines"))
        shown = ("<br>".join(f"{k + 1}. {x}" for k, x in enumerate(got)) if lines else " ".join(got)) or "<span style='opacity:.5'>Bấm theo đúng thứ tự…</span>"
        st.markdown(f"<div class='sentence'>{shown}</div>", unsafe_allow_html=True)
        left = [o for o in q["options"] if o not in got]
        cols = st.columns(1 if lines else min(len(left), 6) or 1)
        for i, tok in enumerate(left):
            cols[i % len(cols)].button(tok, key=f"tile{S.i}_{tok}", on_click=add_tile, args=(tok,), width="stretch")
        a, b, _ = st.columns([1, 1, 4])
        a.button("↩ Xoá từ cuối", on_click=undo_tile, disabled=not got)
        b.button("🗑 Làm lại", on_click=undo_tile, args=(True,), disabled=not got)
    else:
        st.text_input("Đáp án (Enter để kiểm tra)", key=key, label_visibility="collapsed", placeholder="Gõ đáp án rồi nhấn Enter", autocomplete="off")
        cols = st.columns(len(UML) + 5)
        for col, ch in zip(cols, UML):
            col.button(ch, key=f"c{ch}", on_click=add_char, args=(ch,), help="Chèn ký tự")


def render_feedback(q, r):
    if r["ok"]:
        st.success("✅ Đúng!" + (f"  🔥 {S.streak} câu liên tiếp" if S.streak >= 3 else ""))
    else:
        st.error("❌ Chưa đúng")
    if q["type"] == "write":
        rep = r["rep"]
        st.markdown(f"**{rep['words']} từ**" + ("" if rep["long_enough"] else f" ❌ (cần ≥ {q['min_words']})"))
        st.markdown("\n".join(f"- {'✅' if ok else '❌'} {lab}" for lab, ok in rep["checks"]))
        if not rep["lt"]:
            st.warning("LanguageTool không chạy được (cần Java + `pip install language_tool_python`): chỉ chấm checklist, chưa kiểm tra chính tả/ngữ pháp.")
        elif rep["errors"]:
            st.markdown("**LanguageTool:**\n" + "\n".join(f"- ❌ **{e['bad']}** → {', '.join(e['fix']) or '?'} · _{e['msg']}_" for e in rep["errors"]))
        else:
            st.markdown("- ✅ LanguageTool: không thấy lỗi chính tả/ngữ pháp")
        st.info("💡 " + q["note"])
        return
    if q["type"] == "match":
        st.dataframe(pd.DataFrame([{"": "✅" if g == p["vi"] else "❌", "Mục" if q.get("single") else "Từ": p["de"], "Bạn chọn": g, "Đáp án": p["vi"]}
                                   for p, g in zip(q["pairs"], r["picks"])]), hide_index=True, width="stretch")
        return
    if q["type"] == "table":
        st.dataframe(pd.DataFrame([{"": "✅" if core.normalize(g) == core.normalize(a) else "❌", "Ngôi": p, "Bạn nhập": g, "Đáp án": a}
                                   for p, g, a in zip(core.PRONOUNS, r["picks"], q["answer"])]), hide_index=True, width="stretch")
        return
    plain = r["ok"] or q["type"] in ("choice", "words") or q.get("lines")
    mine = f"**{r['given']}**" if plain else core.diff_html(q, r["given"])
    st.markdown(f"Bạn trả lời: {mine}  \nĐáp án: **{core.show_answer(q)}**" + (f"  \nNghĩa: *{q['vi']}*" if q.get("vi") else ""), unsafe_allow_html=True)
    if q.get("note"):
        st.info("💡 " + q["note"])


def practice():
    with st.sidebar:
        n = st.radio("Số câu mỗi lượt", [10, 20, 50], horizontal=True)
        with st.expander("Dạng bài"):
            kinds = st.multiselect("Dạng bài", list(core.KINDS), default=list(core.KINDS), format_func=core.KINDS.get, label_visibility="collapsed")
            st.caption("Bỏ trống = tất cả.")
        if st.button("▶ Bắt đầu", type="primary", width="stretch"):
            start(n, kinds=kinds or None)
        weak = core.weak_tags(db.attempts())
        if weak and st.button("🎯 Chỉ tag yếu", width="stretch", help=", ".join(map(core.tag_label, weak))):
            start(n, only_tags=set(weak), kinds=kinds or None)
    if "qs" not in S:
        st.markdown("## 🇩🇪 Deutsch A1")
        st.info("Chọn số câu rồi bấm **▶ Bắt đầu**. App trộn mọi Lektion và dạng bài, dồn vào kỹ năng bạn hay sai và chủ đề chưa kiểm tra. "
                "Phím tắt: **Enter** nộp/qua câu · **1–4** chọn đáp án.")
        return
    if not S.qs:
        st.warning("Không có câu hỏi nào.")
        return
    if S.i >= len(S.qs):
        done()
        return

    q = S.qs[S.i]
    key = f"ans{S.i}"
    top, right = st.columns([5, 1])
    top.markdown(f"<span class='kind'>{core.KINDS[q['kind']]}</span> &nbsp; {core.tag_label(q['tag'])} · Lektion {q['lektion']}"
                 + (" · 🔁 làm lại" if q.get("retry") else ""), unsafe_allow_html=True)
    right.markdown(f"🔥 **{S.streak}**")
    st.progress(S.i / len(S.qs), text=f"Câu {S.i + 1}/{len(S.qs)}")
    with st.container(border=True):
        st.markdown(f"### {q['prompt']}")
        if q.get("body"):
            st.markdown(q["body"])
        if q.get("say"):
            speak_button(q["say"])
        if S.fb is None:
            render_input(q, key)
        else:
            render_feedback(q, S.res[-1])
    if S.fb is None:
        st.button("Kiểm tra", type="primary", on_click=check, args=(q,))
    else:
        label = "Câu tiếp" if S.i + 1 < len(S.qs) else "Xem kết quả"
        if st.button(label, type="primary"):
            S.i, S.fb, S.t0 = S.i + 1, None, time.time()
            st.rerun()
    st.iframe(_KEYS_JS, height=1)


def done():
    r = pd.DataFrame([dict(tag=x["q"]["tag"], ok=x["ok"]) for x in S.res])
    acc = r["ok"].mean() * 100
    st.markdown(f"## {'🎉' if acc >= 80 else '💪'} Xong lượt này")
    a, b, c, d = st.columns(4)
    a.metric("Đúng", f"{r['ok'].sum()}/{len(r)}")
    b.metric("Accuracy", f"{acc:.0f}%")
    c.metric("Chuỗi đúng dài nhất", S.best)
    d.metric("Thời gian", f"{(time.time() - S.started) / 60:.1f} phút")

    wrong = list({x["q"]["id"]: x for x in S.res if not x["ok"]}.values())
    l, rr = st.columns(2)
    if l.button("▶ Lượt mới", type="primary", width="stretch"):
        del S["qs"]
        st.rerun()
    if rr.button(f"🔁 Luyện lại {len(wrong)} câu sai", width="stretch", disabled=not wrong):
        _reset([core.retry_question(x["q"], x.get("picks")) for x in wrong])
        st.rerun()

    st.subheader("Theo kỹ năng")
    t = r.assign(tag=r["tag"].map(core.tag_label)).groupby("tag")["ok"].agg(đúng="sum", tổng="size").assign(acc=lambda t: (t["đúng"] / t["tổng"] * 100).round(0)).sort_values("acc")
    st.dataframe(t, width="stretch", column_config={"acc": st.column_config.ProgressColumn("acc (%)", min_value=0, max_value=100, format="%d")})
    with st.expander("Chi tiết từng câu", expanded=bool(wrong)):
        d = pd.DataFrame([{"#": i + 1, "": "✅" if x["ok"] else "❌", "Câu hỏi": x["q"]["prompt"].replace("**", "").replace("_", ""),
                           "Bạn trả lời": x["given"], "Đáp án": core.show_answer(x["q"]), "Kỹ năng": x["q"]["tag"]} for i, x in enumerate(S.res)])
        st.dataframe(d.style.apply(lambda row: ["background-color: #fde2e2; color: #111" if row[""] == "❌" else ""] * len(row), axis=1),
                     hide_index=True, width="stretch")


# ---------- Thẻ ghi nhớ: lật thẻ, tự đánh giá (không phải gõ), thẻ chưa nhớ quay lại cuối hàng ----------
def fc_start(n):
    c = content()
    pool = [("vocab_de_vi", it, "vocab") for it in c["items"]["vocab_de_vi"]]
    S.fc = dict(cards=[it for _, it in core.pick(pool, db.attempts(), n, weak=True)], i=0, show=False, ok=0,
                run=time.strftime("%Y%m%d%H%M%S"), t0=time.time())


def fc_rate(ok):
    f = S.fc
    it = f["cards"][f["i"]]
    db.log(dict(id=f"vocab_de_vi:{it['full']}", tag="vocab", kind="flashcard", lektion=it["lektion"], topic=it["topic"],
                prompt=f"Thẻ: {it['full']}", type="text", answer=it["vi"]), ok, "nhớ" if ok else "chưa nhớ", time.time() - f["t0"], run=f["run"])
    f["ok"] += ok
    if not ok and not it.get("_again"):
        f["cards"].append({**it, "_again": True})
    f["i"], f["show"], f["t0"] = f["i"] + 1, False, time.time()


def flashcards():
    with st.sidebar:
        n = st.radio("Số thẻ", [10, 20, 30], horizontal=True)
        if st.button("▶ Bắt đầu thẻ", type="primary", width="stretch"):
            fc_start(n)
    st.markdown("## 🃏 Thẻ ghi nhớ")
    if "fc" not in S:
        st.info("Xem từ tiếng Đức, tự nhớ nghĩa, bấm **Hiện đáp án** rồi tự chấm. Nhanh hơn gõ từng từ; từ yếu và chủ đề chưa gặp được ưu tiên. "
                "Phím tắt: **Enter** hiện đáp án / nhớ rồi · **1** chưa nhớ.")
        return
    f = S.fc
    if f["i"] >= len(f["cards"]):
        st.success(f"Xong {len(f['cards'])} thẻ, nhớ ngay lần đầu {f['ok']} thẻ.")
        if st.button("▶ Bộ thẻ mới", type="primary"):
            del S["fc"]
            st.rerun()
        return
    it = f["cards"][f["i"]]
    st.progress(f["i"] / len(f["cards"]), text=f"Thẻ {f['i'] + 1}/{len(f['cards'])}" + (" · 🔁 ôn lại" if it.get("_again") else ""))
    with st.container(border=True):
        back = f"<small>{it['vi']}</small>" if f["show"] else "<small>&nbsp;</small>"
        st.markdown(f"<div class='card'>{it['full']}{back}</div>", unsafe_allow_html=True)
    if not f["show"]:
        if st.button("Hiện đáp án", type="primary"):
            f["show"] = True
            st.rerun()
    else:
        a, b, _ = st.columns([1, 1, 3])
        a.button("😕 Chưa nhớ", on_click=fc_rate, args=(0,), width="stretch")
        b.button("✅ Nhớ rồi", on_click=fc_rate, args=(1,), type="primary", width="stretch")
    st.iframe(_KEYS_JS, height=1)


def _color(v):
    if pd.isna(v):
        return ""
    return f"background-color: {'#f8b4b4' if v < 60 else '#fde68a' if v < 80 else '#a7f3d0'}; color: #111"


def metrics():
    df = db.attempts()
    st.header("Metrics")
    if df.empty:
        st.info("Chưa có dữ liệu. Làm vài câu ở chế độ Luyện tập.")
        return
    wk = df[df["ts"] >= pd.Timestamp.now() - pd.Timedelta(days=7)]
    a, b, c, d = st.columns(4)
    a.metric("Lần thử", len(df))
    b.metric("Accuracy", f"{df['correct'].mean() * 100:.0f}%")
    c.metric("Số ngày học", df["ts"].dt.date.nunique())
    d.metric("7 ngày gần nhất", f"{wk['correct'].mean() * 100:.0f}%" if len(wk) else "–")

    st.subheader("Theo kỹ năng (yếu nhất lên đầu)")
    tt = core.tag_table(df).assign(tag=lambda t: t["tag"].map(core.tag_label))
    st.dataframe(tt, hide_index=True, width="stretch",
                 column_config={"recent": f"acc {core.RECENT} lần cuối (%)", "acc": "acc tổng (%)", "avg_secs": "giây/câu"})
    st.caption(f"🔴 <60% · 🟡 60–80% · 🟢 ≥80% · ⚪ dưới {core.MIN_N} lần thử (chưa đủ dữ liệu)")
    weak = core.weak_tags(df)
    if weak:
        def go():
            start(10, only_tags=set(weak))
            S.page = "Luyện tập"
        st.button(f"🎯 Luyện 10 câu từ tag yếu nhất: {', '.join(map(core.tag_label, weak))}", on_click=go)

    st.subheader("Theo dạng bài")
    k = df.assign(kind=df["item_id"].str.split(":").str[0]).groupby("kind")["correct"].agg(lần="size", acc="mean")
    k["acc"] = (k["acc"] * 100).round(0)
    k.index = [core.KINDS.get(i, i) for i in k.index]
    st.dataframe(k.sort_values("acc"), width="stretch", column_config={"acc": st.column_config.ProgressColumn("acc (%)", min_value=0, max_value=100, format="%d")})

    l, r = st.columns(2)
    with l:
        st.subheader("Tag × Lektion (acc %)")
        heat = (df.assign(tag=df["tag"].map(core.tag_label)).pivot_table(index="tag", columns="lektion", values="correct", aggfunc="mean") * 100).round(0)
        st.dataframe(heat.style.map(_color).format("{:.0f}", na_rep="–"), width="stretch")
    with r:
        st.subheader("Từ vựng theo chủ đề (acc %)")
        v = df[df["tag"] == "vocab"]
        if len(v):
            st.bar_chart((v.groupby("topic")["correct"].mean() * 100).round(0))
        else:
            st.caption("Chưa có dữ liệu từ vựng.")

    m = df[df["kind"].isin(["pairs", "sort", "wortkasten", "conj_table", "write"])]
    if len(m):
        st.subheader("Bài nhiều ô: nhóm / phần hay sai")
        a, b = st.columns(2)
        srt = m[m["kind"] == "sort"].groupby("answer")["correct"].agg(lần="size", acc="mean")
        srt["acc"] = (srt["acc"] * 100).round(0)
        a.caption("Xếp vào nhóm: acc theo từng nhóm đích")
        a.dataframe(srt.sort_values("acc"), width="stretch", column_config={"acc": st.column_config.ProgressColumn("acc (%)", min_value=0, max_value=100, format="%d")})
        g = m.groupby("prompt").agg(lần=("correct", "size"), sai=("correct", lambda x: int((1 - x).sum())))
        b.caption("Phần/ô sai nhiều nhất (nối cột, hộp từ, bảng chia, mục checklist bài viết)")
        b.dataframe(g[g["sai"] > 0].sort_values(["sai", "lần"], ascending=False).head(15), width="stretch")

    pt = core.num_part_table(df)
    if len(pt):
        st.subheader("Số đếm: thành phần hay sai")
        st.dataframe(pt, hide_index=True, width="stretch", column_config={"part": "thành phần", "err": "sai (%)"})

    st.subheader("Xu hướng theo lượt (acc %)")
    gap = (df["ts"].diff() > pd.Timedelta(minutes=10)).cumsum().astype(str)  # dòng cũ chưa có run: tách lượt theo khoảng nghỉ 10 phút
    g = df.assign(lượt=df["run"].fillna("old" + gap)).groupby("lượt", sort=False).agg(ts=("ts", "min"), acc=("correct", "mean")).sort_values("ts")
    st.line_chart(pd.Series((g["acc"] * 100).values, index=pd.RangeIndex(1, len(g) + 1, name="lượt"), name="acc %"))

    st.subheader("20 câu sai nhiều nhất")
    g = df.groupby("item_id").agg(prompt=("prompt", "last"), answer=("answer", "last"), tries=("correct", "size"), wrong=("correct", lambda s: int((1 - s).sum())))
    st.dataframe(g[g["wrong"] > 0].sort_values(["wrong", "tries"], ascending=False).head(20), width="stretch")

    st.subheader("Nhật ký lỗi gần nhất")
    st.dataframe(df[df["correct"] == 0].tail(30).iloc[::-1][["ts", "tag", "prompt", "given", "answer"]], hide_index=True, width="stretch")


st.markdown(CSS, unsafe_allow_html=True)
page = st.sidebar.radio("Chế độ", ["Luyện tập", "Thẻ ghi nhớ", "Metrics"], key="page")
{"Luyện tập": practice, "Thẻ ghi nhớ": flashcards, "Metrics": metrics}[page]()
