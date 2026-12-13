import random
import time

import pandas as pd
import streamlit as st

import core
import db

st.set_page_config(page_title="Deutsch A1", page_icon="🇩🇪", layout="wide")
S = st.session_state


@st.cache_data
def content():
    return core.load()


MAX_NUM = 9999
UML = "äöüßÄÖÜ"


def start(n, only_tags=None):
    """Luôn lấy mọi Lektion + mọi dạng bài, tự dồn vào điểm yếu (core.pick xử lý; chưa có dữ liệu thì ngẫu nhiên)."""
    c = content()
    df = db.attempts()
    pool = []
    for k in core.KINDS:
        if k in ("num_to_word", "word_to_num"):
            items = random.sample(core.number_items(MAX_NUM), 40)  # lấy mẫu để số đếm không lấn át các dạng khác
        else:
            items = c["items"][k]
        for it in items:
            tag = "zahlen" if k in ("num_to_word", "word_to_num") else it.get("tag") or core.make_question(k, it, c)["tag"]
            if only_tags is None or tag in only_tags:
                pool.append((k, it, tag))
    picked = core.pick(pool, df, n, weak=True)
    S.qs = [core.make_question(k, it, c) for k, it in picked]
    S.i, S.fb, S.res, S.t0 = 0, None, [], time.time()


def check(q):
    given = S.get(f"ans{S.i}")
    if S.fb is not None or given in (None, "", []):
        return
    ok = core.grade(q, given)
    db.log(q, ok, given, time.time() - S.t0)
    S.res.append(dict(q=q, given=" ".join(given) if isinstance(given, list) else str(given), ok=ok))
    S.fb = ok


def add_char(ch):
    S[f"ans{S.i}"] = S.get(f"ans{S.i}", "") + ch


def practice():
    with st.sidebar:
        n = st.radio("Số câu mỗi lượt", [10, 20, 50], horizontal=True)
        if st.button("▶ Bắt đầu", type="primary"):
            start(n)
    if "qs" not in S:
        st.info("Chọn số câu rồi bấm **Bắt đầu**. App tự trộn mọi Lektion và mọi dạng bài, và tự dồn vào kỹ năng bạn hay sai (cần ít nhất vài lượt để có dữ liệu).")
        return
    if not S.qs:
        st.warning("Không có câu hỏi nào.")
        return
    if S.i >= len(S.qs):
        done()
        return

    q = S.qs[S.i]
    st.progress(S.i / len(S.qs), text=f"Câu {S.i + 1}/{len(S.qs)} · tag: {q['tag']} · Lektion {q['lektion']}")
    st.markdown(f"### {q['prompt']}")
    key = f"ans{S.i}"
    if S.fb is None:
        if q["type"] == "choice":
            st.radio("Chọn", q["options"], index=None, key=key, label_visibility="collapsed")
        elif q["type"] == "order":
            st.multiselect("Chọn từ theo đúng thứ tự", q["options"], key=key)
        else:
            st.text_input("Đáp án (Enter để kiểm tra)", key=key, on_change=check, args=(q,))
            cols = st.columns(len(UML) + 5)
            for col, ch in zip(cols, UML):
                col.button(ch, key=f"c{ch}", on_click=add_char, args=(ch,))
        st.button("Kiểm tra", type="primary", on_click=check, args=(q,))
    else:
        r = S.res[-1]
        (st.success if r["ok"] else st.error)("✅ Đúng" if r["ok"] else "❌ Sai")
        st.markdown(f"Bạn trả lời: **{r['given']}**  \nĐáp án: **{core.show_answer(q)}**")
        label = "Câu tiếp" if S.i + 1 < len(S.qs) else "Xem kết quả"
        if st.button(label, type="primary"):
            S.i, S.fb, S.t0 = S.i + 1, None, time.time()
            st.rerun()


def done():
    r = pd.DataFrame([dict(tag=x["q"]["tag"], ok=x["ok"]) for x in S.res])
    st.success(f"Xong: {r['ok'].sum()}/{len(r)} đúng ({r['ok'].mean() * 100:.0f}%)")
    st.subheader("Chi tiết từng câu")
    d = pd.DataFrame([{"#": i + 1, "": "✅" if x["ok"] else "❌", "Câu hỏi": x["q"]["prompt"].replace("**", "").replace("_", ""),
                       "Bạn trả lời": x["given"], "Đáp án": core.show_answer(x["q"]), "Kỹ năng": x["q"]["tag"]} for i, x in enumerate(S.res)])
    st.dataframe(d.style.apply(lambda row: ["background-color: #fde2e2; color: #111" if row[""] == "❌" else ""] * len(row), axis=1),
                 hide_index=True, width="stretch")
    st.subheader("Theo kỹ năng")
    st.dataframe(r.groupby("tag")["ok"].agg(đúng="sum", tổng="size").assign(acc=lambda t: (t["đúng"] / t["tổng"] * 100).round(0)).sort_values("acc"))
    if st.button("Luyện lượt mới", type="primary"):
        del S["qs"]
        st.rerun()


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
    tt = core.tag_table(df)
    st.dataframe(tt, hide_index=True, width="stretch",
                 column_config={"recent": f"acc {core.RECENT} lần cuối (%)", "acc": "acc tổng (%)", "avg_secs": "giây/câu"})
    st.caption(f"🔴 <60% · 🟡 60–80% · 🟢 ≥80% · ⚪ dưới {core.MIN_N} lần thử (chưa đủ dữ liệu)")
    weak = core.weak_tags(df)
    if weak:
        def go():
            start(10, only_tags=set(weak))
            S.page = "Luyện tập"
        st.button(f"🎯 Luyện 10 câu từ tag yếu nhất: {', '.join(weak)}", on_click=go)

    l, r = st.columns(2)
    with l:
        st.subheader("Tag × Lektion (acc %)")
        heat = (df.pivot_table(index="tag", columns="lektion", values="correct", aggfunc="mean") * 100).round(0)
        st.dataframe(heat.style.map(_color).format("{:.0f}", na_rep="–"), width="stretch")
    with r:
        st.subheader("Từ vựng theo chủ đề (acc %)")
        v = df[df["tag"] == "vocab"]
        if len(v):
            st.bar_chart((v.groupby("topic")["correct"].mean() * 100).round(0))
        else:
            st.caption("Chưa có dữ liệu từ vựng.")

    st.subheader("Xu hướng theo ngày (acc %)")
    st.line_chart(df.groupby(df["ts"].dt.date)["correct"].mean() * 100)

    st.subheader("20 câu sai nhiều nhất")
    g = df.groupby("item_id").agg(prompt=("prompt", "last"), answer=("answer", "last"), tries=("correct", "size"), wrong=("correct", lambda s: int((1 - s).sum())))
    st.dataframe(g[g["wrong"] > 0].sort_values(["wrong", "tries"], ascending=False).head(20), width="stretch")

    st.subheader("Nhật ký lỗi gần nhất")
    st.dataframe(df[df["correct"] == 0].tail(30).iloc[::-1][["ts", "tag", "prompt", "given", "answer"]], hide_index=True, width="stretch")


page = st.sidebar.radio("Chế độ", ["Luyện tập", "Metrics"], key="page")
practice() if page == "Luyện tập" else metrics()
