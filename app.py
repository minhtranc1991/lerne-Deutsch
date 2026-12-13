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
    nums = core.weighted_numbers(df, MAX_NUM)  # số hay sai lên trước; pick() lo tỉ trọng của tag zahlen
    for k in core.KINDS:
        if k in ("num_to_word", "word_to_num"):
            items = nums
        else:
            items = c["items"][k]
        for it in items:
            tag = core.tag_of(k, it)
            if only_tags is None or tag in only_tags:
                pool.append((k, it, tag))
    picked = core.pick(pool, df, n, weak=True)
    S.qs = [core.make_question(k, it, c) for k, it in picked]
    S.i, S.fb, S.res, S.t0, S.run = 0, None, [], time.time(), time.strftime("%Y%m%d%H%M%S")


def check(q):
    if q["type"] == "match":
        given = [S.get(f"ans{S.i}_{j}") for j in range(len(q["pairs"]))]
        if S.fb is not None or None in given:
            return
        ok, secs = core.grade(q, given), time.time() - S.t0
        for p, g in zip(q["pairs"], given):  # log từng cặp để thống kê từ vựng chính xác
            db.log(dict(id=f"vocab_match:{p['de']}", tag="vocab", kind="vocab_match", lektion=p["lektion"], topic=p["topic"],
                        prompt=f"Nối: {p['de']}", type="text", answer=p["vi"]), g == p["vi"], g, secs / len(given), run=S.run)
        S.res.append(dict(q=q, given="; ".join(f"{p['de']} = {g}" for p, g in zip(q["pairs"], given)), ok=ok, picks=given))
        S.fb = ok
        if not ok and not q.get("retry"):
            S.qs.insert(min(S.i + 4, len(S.qs)), {**q, "retry": True})
        return
    given = S.get(f"ans{S.i}")
    if S.fb is not None or given in (None, "", []):
        return
    ok = core.grade(q, given)
    db.log(q, ok, given, time.time() - S.t0, run=S.run)
    S.res.append(dict(q=q, given=" ".join(given) if isinstance(given, list) else str(given), ok=ok))
    S.fb = ok
    if not ok and not q.get("retry"):  # sai thì hỏi lại đúng câu đó sau vài câu (một lần)
        S.qs.insert(min(S.i + 4, len(S.qs)), {**q, "retry": True})


def add_char(ch):
    S[f"ans{S.i}"] = S.get(f"ans{S.i}", "") + ch


# Enter = bấm nút Kiểm tra / Câu tiếp / Xem kết quả (Streamlit không có phím tắt sẵn). Cài một lần vào trang cha.
_ENTER_JS = """<script>
const d = window.parent.document, w = window.parent;
if (w.__enterH) d.removeEventListener('keydown', w.__enterH, true);
w.__enterH = e => {
  if (e.key !== 'Enter' || e.repeat || e.isComposing) return;
  const t = e.target;
  if (t.tagName === 'BUTTON' || (t.closest && t.closest('[data-baseweb="select"]'))) return;
  const b = [...d.querySelectorAll('button')].find(x => ['Kiểm tra', 'Câu tiếp', 'Xem kết quả'].includes(x.innerText.trim()));
  if (!b) return;
  e.preventDefault();
  if (t.blur) t.blur();                // chốt giá trị ô nhập trước khi nộp
  setTimeout(() => b.click(), 250);
};
d.addEventListener('keydown', w.__enterH, true);
</script>"""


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
    st.progress(S.i / len(S.qs), text=f"Câu {S.i + 1}/{len(S.qs)} · {core.tag_label(q['tag'])} · Lektion {q['lektion']}" + (" · 🔁 làm lại" if q.get("retry") else ""))
    st.markdown(f"### {q['prompt']}")
    key = f"ans{S.i}"
    if S.fb is None:
        if q["type"] == "match":
            for j, p in enumerate(q["pairs"]):
                a, b = st.columns([1, 2])
                a.markdown(f"**{p['de']}**")
                b.selectbox(p["de"], q["options"], index=None, placeholder="Chọn nghĩa", key=f"{key}_{j}", label_visibility="collapsed")
        elif q["type"] == "choice":
            st.radio("Chọn", q["options"], index=None, key=key, label_visibility="collapsed")
        elif q["type"] == "order":
            st.multiselect("Chọn từ theo đúng thứ tự", q["options"], key=key)
        else:
            st.text_input("Đáp án (Enter để kiểm tra)", key=key)
            cols = st.columns(len(UML) + 5)
            for col, ch in zip(cols, UML):
                col.button(ch, key=f"c{ch}", on_click=add_char, args=(ch,))
        st.button("Kiểm tra", type="primary", on_click=check, args=(q,))
    else:
        r = S.res[-1]
        (st.success if r["ok"] else st.error)("✅ Đúng" if r["ok"] else "❌ Sai")
        if q["type"] == "match":
            st.dataframe(pd.DataFrame([{"": "✅" if g == p["vi"] else "❌", "Từ": p["de"], "Bạn chọn": g, "Đáp án": p["vi"]}
                                       for p, g in zip(q["pairs"], r["picks"])]), hide_index=True, width="stretch")
        else:
            mine = f"**{r['given']}**" if r["ok"] or q["type"] == "choice" else core.diff_html(q, r["given"])
            st.markdown(f"Bạn trả lời: {mine}  \nĐáp án: **{core.show_answer(q)}**" + (f"  \nNghĩa: *{q['vi']}*" if q.get("vi") else ""), unsafe_allow_html=True)
        label = "Câu tiếp" if S.i + 1 < len(S.qs) else "Xem kết quả"
        if st.button(label, type="primary"):
            S.i, S.fb, S.t0 = S.i + 1, None, time.time()
            st.rerun()
    st.iframe(_ENTER_JS, height=1)


def done():
    r = pd.DataFrame([dict(tag=x["q"]["tag"], ok=x["ok"]) for x in S.res])
    st.success(f"Xong: {r['ok'].sum()}/{len(r)} đúng ({r['ok'].mean() * 100:.0f}%)")
    st.subheader("Chi tiết từng câu")
    d = pd.DataFrame([{"#": i + 1, "": "✅" if x["ok"] else "❌", "Câu hỏi": x["q"]["prompt"].replace("**", "").replace("_", ""),
                       "Bạn trả lời": x["given"], "Đáp án": core.show_answer(x["q"]), "Kỹ năng": x["q"]["tag"]} for i, x in enumerate(S.res)])
    st.dataframe(d.style.apply(lambda row: ["background-color: #fde2e2; color: #111" if row[""] == "❌" else ""] * len(row), axis=1),
                 hide_index=True, width="stretch")
    st.subheader("Theo kỹ năng")
    st.dataframe(r.assign(tag=r["tag"].map(core.tag_label)).groupby("tag")["ok"].agg(đúng="sum", tổng="size").assign(acc=lambda t: (t["đúng"] / t["tổng"] * 100).round(0)).sort_values("acc"))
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


page = st.sidebar.radio("Chế độ", ["Luyện tập", "Metrics"], key="page")
practice() if page == "Luyện tập" else metrics()
