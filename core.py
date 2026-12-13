"""Nội dung YAML -> câu hỏi -> chấm điểm -> thống kê điểm yếu. Không phụ thuộc Streamlit."""
import random
import re
from pathlib import Path

import pandas as pd
import yaml

CONTENT = Path(__file__).parent / "content"
PRONOUNS = ["ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie"]
KINDS = {
    "vocab_de_vi": "Từ vựng: Đức → Việt (chọn)",
    "vocab_vi_de": "Từ vựng: Việt → Đức (gõ)",
    "artikel": "Mạo từ der/die/das",
    "plural": "Số nhiều",
    "verb": "Chia động từ",
    "mcq": "Trắc nghiệm A/B/C/D",
    "cloze": "Hoàn thành câu (từ cho sẵn)",
    "order": "Sắp xếp câu",
    "translate": "Dịch Việt → Đức",
    "qa": "Bài tập sách (gõ đáp án)",
    "num_to_word": "Số → chữ",
    "word_to_num": "Chữ → số",
}
MIN_N = 5      # dưới ngưỡng này tag coi là "chưa đủ dữ liệu"
RECENT = 20    # số lần thử gần nhất dùng để đo điểm yếu

# ---------- số đếm ----------
_ONES = ("null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn "
         "fünfzehn sechzehn siebzehn achtzehn neunzehn").split()
_TENS = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]


def number_to_german(n: int) -> str:
    assert 0 <= n <= 1_000_000, n
    if n == 1_000_000:
        return "eine Million"
    if n < 20:
        return _ONES[n]
    if n < 100:
        u, t = n % 10, n // 10
        return _TENS[t] if u == 0 else ("ein" if u == 1 else _ONES[u]) + "und" + _TENS[t]
    if n < 1000:
        h, r = divmod(n, 100)
        return ("ein" if h == 1 else _ONES[h]) + "hundert" + (number_to_german(r) if r else "")
    th, r = divmod(n, 1000)
    pre = number_to_german(th)
    pre = pre[:-1] if pre.endswith("eins") else pre  # eins -> ein trước tausend
    return pre + "tausend" + (number_to_german(r) if r else "")


def num_variants(n: int) -> list[str]:
    """Chấp nhận (ein)hundert / (ein)tausend như lớp đã dạy."""
    w = number_to_german(n)
    out = [w]
    for p in ("einhundert", "eintausend"):
        if w.startswith(p):
            out.append(w[3:])
    return out


# ---------- chấm ----------
_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def normalize(s: str) -> str:
    """casefold, bỏ dấu câu, gom khoảng trắng; ä/ö/ü/ß ≡ ae/oe/ue/ss.
    ponytail: bỏ qua viết hoa danh từ; thêm kiểm tra riêng khi cần."""
    s = s.casefold().translate(_FOLD)
    s = re.sub(r"[.,!?;:\"“”„]", " ", s)
    return " ".join(s.split())


def grade(q: dict, given) -> bool:
    if q["type"] == "order":
        return normalize(" ".join(given)) == normalize(" ".join(q["answer"]))
    if q["type"] == "choice":
        return given == q["answer"]
    answers = q["answer"] if isinstance(q["answer"], list) else [q["answer"]]
    return normalize(given or "") in {normalize(a) for a in answers}


def show_answer(q: dict) -> str:
    a = q["answer"]
    return " ".join(a) if q["type"] == "order" else " / ".join(a) if isinstance(a, list) else str(a)


# ---------- nạp + kiểm tra nội dung ----------
def _need(cond, where, msg):
    if not cond:
        raise ValueError(f"{where}: {msg}")


def load(folder: Path = CONTENT) -> dict:
    """Trả {'items': {kind: [item,...]}, 'lektions': [...]}; item đã có id, lektion, tag, topic."""
    items = {k: [] for k in KINDS}
    lektions = set()
    seen = set()  # bỏ trùng giữa các file: từ, động từ, câu đã có ở file trước thì bỏ

    def new(kind, key):
        if (kind, key) in seen:
            return False
        seen.add((kind, key))
        return True

    for f in sorted(folder.glob("*.yaml")):
        d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        lek = int(d["lektion"])
        lektions.add(lek)
        base = {"lektion": lek}

        for v in d.get("vocab", []):
            w = f"{f.name} vocab {v.get('de')}"
            _need(v.get("de") and v.get("vi"), w, "thiếu de/vi")
            _need(v.get("art") in (None, "der", "die", "das"), w, "art phải là der/die/das")
            v = {**base, "topic": "khac", **v}
            v["full"] = f"{v['art']} {v['de']}" if v.get("art") else v["de"]
            if not new("vocab", v["full"]):
                continue
            items["vocab_de_vi"].append(v)
            items["vocab_vi_de"].append(v)
            if v.get("art"):
                items["artikel"].append(v)
            if v.get("pl"):
                items["plural"].append(v)

        for v in d.get("verbs", []):
            w = f"{f.name} verb {v.get('inf')}"
            _need(len(v.get("forms", [])) == 6, w, "forms cần đủ 6 dạng (ich du er wir ihr sie/Sie)")
            if new("verb", v["inf"]):
                items["verb"].append({**base, "tag": "konj_regular", "topic": "verb", **v})

        for v in d.get("mcq", []):
            w = f"{f.name} mcq {v.get('q')}"
            _need(v.get("answer") in v.get("options", []), w, "answer phải nằm trong options")
            _need(v.get("tag"), w, "thiếu tag")
            if new("mcq", v["q"]):
                items["mcq"].append({**base, "topic": "grammar", **v})

        for v in d.get("cloze", []):
            w = f"{f.name} cloze {v.get('text')}"
            _need("___" in v.get("text", ""), w, "text cần ___")
            _need(v.get("answer") in v.get("bank", []), w, "answer phải nằm trong bank")
            _need(v.get("tag"), w, "thiếu tag")
            if new("cloze", v["text"]):
                items["cloze"].append({**base, "topic": "grammar", **v})

        for v in d.get("sentences", []):
            w = f"{f.name} sentence {v.get('de')}"
            _need(v.get("de") and v.get("vi"), w, "thiếu de/vi")
            v = {**base, "tag": "wortstellung", "topic": "sentence", **v}
            if not new("sentence", v["de"]):
                continue
            toks = v["de"].split()
            if len(set(toks)) == len(toks) and len(toks) > 2:  # token trùng thì chỉ dùng cho dịch
                items["order"].append(v)
            items["translate"].append(v)

        for v in d.get("qa", []):
            w = f"{f.name} qa {v.get('prompt')}"
            _need(v.get("prompt") and v.get("answer") and v.get("tag"), w, "thiếu prompt/answer/tag")
            v = {**base, "topic": "buch", **v}
            v["answer"] = v["answer"] if isinstance(v["answer"], list) else [v["answer"]]
            if new("qa", v["prompt"]):
                items["qa"].append(v)
    return {"items": items, "lektions": sorted(lektions)}


# ---------- sinh câu hỏi ----------
def _choices(correct, pool, k=3):
    others = [p for p in dict.fromkeys(pool) if p != correct]
    opts = random.sample(others, min(k, len(others))) + [correct]
    random.shuffle(opts)
    return opts


def make_question(kind: str, it: dict, content: dict, rng=random) -> dict:
    q = {"kind": kind, "lektion": it.get("lektion", 0), "topic": it.get("topic", ""), "options": []}
    allv = content["items"]["vocab_de_vi"]
    if kind == "vocab_de_vi":
        q |= dict(tag="vocab", type="choice", id=f"{kind}:{it['full']}", prompt=f"**{it['full']}** nghĩa là gì?",
                  answer=it["vi"], options=_choices(it["vi"], [v["vi"] for v in allv]))
    elif kind == "vocab_vi_de":
        q |= dict(tag="vocab", type="text", id=f"{kind}:{it['full']}",
                  prompt=f"Tiếng Đức của **{it['vi']}**" + (" (kèm mạo từ)" if it.get("art") else ""), answer=it["full"])
    elif kind == "artikel":
        q |= dict(tag="artikel_gender", type="choice", id=f"{kind}:{it['de']}", prompt=f"___ **{it['de']}** ({it['vi']})",
                  answer=it["art"], options=["der", "die", "das"])
    elif kind == "plural":
        q |= dict(tag="plural", type="text", id=f"{kind}:{it['de']}", prompt=f"Số nhiều của **{it['full']}**", answer=it["pl"])
    elif kind == "verb":
        i = rng.randrange(6)
        q |= dict(tag=it["tag"], type="text", id=f"{kind}:{it['inf']}:{PRONOUNS[i]}",
                  prompt=f"**{it['inf']}** ({it.get('vi', '')}): **{PRONOUNS[i]}** ___", answer=it["forms"][i])
    elif kind == "mcq":
        q |= dict(tag=it["tag"], type="choice", id=f"{kind}:{it['q']}", prompt=it["q"].replace("___", "＿＿＿"),
                  answer=it["answer"], options=rng.sample(it["options"], len(it["options"])))
    elif kind == "cloze":
        q |= dict(tag=it["tag"], type="choice", id=f"{kind}:{it['text']}", prompt=it["text"].replace("___", "＿＿＿"),
                  answer=it["answer"], options=rng.sample(it["bank"], len(it["bank"])))
    elif kind == "order":
        toks = it["de"].split()
        q |= dict(tag=it["tag"], type="order", id=f"{kind}:{it['de']}", prompt=f"Sắp xếp: _{it['vi']}_",
                  answer=toks, options=rng.sample(toks, len(toks)))
    elif kind == "qa":
        q |= dict(tag=it["tag"], type="text", id=f"qa:{it['prompt']}", prompt=it["prompt"], answer=it["answer"])
    elif kind == "translate":
        q |= dict(tag="translate", type="text", id=f"{kind}:{it['de']}", prompt=f"Dịch sang tiếng Đức: **{it['vi']}**", answer=it["de"])
    elif kind == "num_to_word":
        n = it["n"]
        q |= dict(tag="zahlen", type="text", id=f"{kind}:{n}", prompt=f"Viết bằng chữ: **{n}**", answer=num_variants(n))
    elif kind == "word_to_num":
        n = it["n"]
        q |= dict(tag="zahlen", type="text", id=f"{kind}:{n}", prompt=f"Số nào? **{number_to_german(n)}**", answer=str(n))
    else:
        raise KeyError(kind)
    return q


def number_items(max_n: int) -> list[dict]:
    return [{"n": n, "lektion": 1, "topic": "zahlen"} for n in range(0, max_n + 1)]


# ---------- thống kê ----------
def tag_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mỗi tag: attempts, acc, recent (RECENT lần cuối), avg_secs, flag. Yếu nhất lên đầu."""
    if df.empty:
        return pd.DataFrame(columns=["tag", "attempts", "acc", "recent", "avg_secs", "flag"])
    rows = []
    for tag, g in df.sort_values("ts").groupby("tag"):
        n = len(g)
        recent = g["correct"].tail(RECENT).mean() * 100
        flag = "⚪" if n < MIN_N else "🔴" if recent < 60 else "🟡" if recent < 80 else "🟢"
        rows.append(dict(tag=tag, attempts=n, acc=round(g["correct"].mean() * 100, 1), recent=round(recent, 1),
                         avg_secs=round(g["secs"].mean(), 1), flag=flag))
    t = pd.DataFrame(rows)
    t["_k"] = t["attempts"] < MIN_N
    return t.sort_values(["_k", "recent"]).drop(columns="_k").reset_index(drop=True)


def weak_tags(df: pd.DataFrame, k=3) -> list[str]:
    t = tag_table(df)
    t = t[t["attempts"] >= MIN_N]
    return list(t[t["recent"] < 80]["tag"].head(k))


def pick(pool: list[tuple[str, dict, str]], df: pd.DataFrame, n: int, weak=False, rng=random) -> list[tuple[str, dict]]:
    """pool: [(kind, item, tag)]. Trọng số = cân bằng theo dạng bài (mỗi dạng có cơ hội ngang nhau dù kho từ vựng lớn)
    × (nếu weak) 0.6*err_tag(recent) + 0.3*err_item + 0.1*chưa thấy; tag thiếu dữ liệu coi err=0.5 (khám phá)."""
    pool = list(pool)
    if not pool:
        return []
    per_kind = {}
    for k, _, _ in pool:
        per_kind[k] = per_kind.get(k, 0) + 1
    use_hist = weak and not df.empty
    if use_hist:
        tt = tag_table(df).set_index("tag")
        seen = df.groupby("item_id")["correct"].agg(["mean", "size"])
    weights = []
    for kind, it, tag in pool:
        w = 1.0
        if use_hist:
            e_tag = 0.5 if tag not in tt.index or tt.loc[tag, "attempts"] < MIN_N else 1 - tt.loc[tag, "recent"] / 100
            key = _item_key(kind, it)
            hits = seen[seen.index.str.startswith(key)] if kind == "verb" else seen[seen.index == key]
            n_seen = hits["size"].sum()
            e_item = 0.0 if n_seen == 0 else 1 - (hits["mean"] * hits["size"]).sum() / n_seen
            w = 0.6 * e_tag + 0.3 * e_item + 0.1 * (n_seen == 0) + 1e-3
        weights.append(w / per_kind[kind])
    chosen = []
    for _ in range(min(n, len(pool))):
        i = rng.choices(range(len(pool)), weights=weights)[0]
        chosen.append((pool[i][0], pool[i][1]))
        weights[i] = 0.0
        if not any(weights):
            break
    return chosen


def _item_key(kind: str, it: dict) -> str:
    """Tiền tố id tương ứng make_question (verb: bỏ đại từ nên khớp mọi ngôi)."""
    if kind in ("vocab_de_vi", "vocab_vi_de"):
        return f"{kind}:{it['full']}"
    if kind in ("artikel", "plural"):
        return f"{kind}:{it['de']}"
    if kind == "verb":
        return f"verb:{it['inf']}:"
    if kind == "mcq":
        return f"mcq:{it['q']}"
    if kind == "cloze":
        return f"cloze:{it['text']}"
    if kind in ("order", "translate"):
        return f"{kind}:{it['de']}"
    if kind == "qa":
        return f"qa:{it['prompt']}"
    return f"{kind}:{it['n']}"
