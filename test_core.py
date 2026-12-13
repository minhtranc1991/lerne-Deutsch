"""python test_core.py -- assert-based, không framework."""
import random
import tempfile
from pathlib import Path

import pandas as pd

import core
import db


def test_numbers():
    n = core.number_to_german
    assert n(0) == "null" and n(13) == "dreizehn" and n(16) == "sechzehn" and n(17) == "siebzehn"
    assert n(21) == "einundzwanzig" and n(30) == "dreißig" and n(60) == "sechzig" and n(70) == "siebzig"
    assert n(101) == "einhunderteins" and n(403) == "vierhundertdrei" and n(1000) == "eintausend"
    assert n(21000) == "einundzwanzigtausend" and n(101000) == "einhunderteintausend"
    assert n(6701) == "sechstausendsiebenhunderteins" and n(1_000_000) == "eine Million"
    assert "hundert" in core.num_variants(100) and "einhundert" in core.num_variants(100)
    for i in range(0, 10001):
        core.number_to_german(i)


def test_grade():
    assert core.normalize("  Schöne  Grüße! ") == core.normalize("schoene gruesse")
    q = {"type": "text", "answer": "die Köchin"}
    assert core.grade(q, "die Koechin") and core.grade(q, "Die köchin.") and not core.grade(q, "die Kochin")
    assert core.grade({"type": "text", "answer": ["hundert", "einhundert"]}, "einhundert")
    assert core.grade({"type": "order", "answer": ["Ich", "höre", "gern", "Musik."]}, ["ich", "höre", "gern", "musik."])
    assert not core.grade({"type": "order", "answer": ["a", "b", "c"]}, ["b", "a", "c"])
    assert core.grade({"type": "choice", "answer": "eine"}, "eine") and not core.grade({"type": "choice", "answer": "eine"}, None)


def test_alts_and_diff():
    t = "Kommst du am Samstag ins Café?".split()
    q = {"type": "order", "answer": t, "alts": core.alt_orders(t)}
    assert core.grade(q, "Am Samstag kommst du ins Café?".split()) and core.grade(q, t)
    t2 = "Am Dienstag gehe ich ins Kino.".split()
    assert core.grade({"type": "order", "answer": t2, "alts": core.alt_orders(t2)}, "Ich gehe am Dienstag ins Kino.".split())
    assert core.alt_orders("Wie heißen Sie?".split()) == []
    h = core.diff_html({"type": "text", "answer": "dreitausendzweihundert"}, "dreitausandzweinhundert")
    assert h.count("color:#d00") == 2 and "a</span>" in h, h


def test_hyphen_and_vi():
    q = {"type": "text", "tag": "zahlen", "answer": ["einhundertzwanzig"]}
    assert core.grade(q, "einhundert-zwanzig") and core.grade(q, "Ein-hundert-zwanzig") and not core.grade(q, "einhundert-zwanzich")
    assert core.grade({"type": "text", "tag": "zahlen", "answer": ["0159861043"]}, "0159-861043")
    assert not core.grade({"type": "text", "tag": "buchstabieren", "answer": ["h-loh@gny.com"]}, "hloh@gny.com")
    c = core.load()
    imp = [x for x in c["items"]["qa"] if x["tag"] == "imperativ"]
    assert imp and all(x["vi"] for x in imp), [x["prompt"] for x in imp if not x["vi"]]


def test_new_exercise_kinds():
    c = core.load()
    random.seed(7)
    for it in c["items"]["find_error"]:
        q = core.make_question("find_error", it, c)
        assert q["answer"] in q["options"] and len(set(q["options"])) == len(q["options"]) and q["note"].startswith("Câu đúng"), q
        good = it["de"].split()
        assert q["options"] != good and sum(a != b for a, b in zip(q["options"], good)) == 1, (q["options"], good)  # đúng một từ bị thay
    for it in c["items"]["spot_sentence"]:
        q = core.make_question("spot_sentence", it, c)
        assert len(q["options"]) == 4 and len(set(q["options"])) == 4 and q["answer"] == " ".join(it["de"].split()), q
    for it in c["items"]["cloze_type"]:
        q = core.make_question("cloze_type", it, c)
        assert core.grade(q, q["answer"][0]) and "＿" in q["prompt"] or len(q["answer"][0]) == 1, q
    for it in c["items"]["odd_one"]:
        q = core.make_question("odd_one", it, c)
        assert q["answer"] in q["options"] and len(set(q["options"])) == 4 and q["answer"] not in core.ODD_BAD, q


def test_content():
    c = core.load()
    assert c["lektions"] == [1, 2, 3]
    assert len(c["items"]["vocab_de_vi"]) > 400, len(c["items"]["vocab_de_vi"])
    random.seed(1)
    for kind, items in c["items"].items():
        if kind in ("num_to_word", "word_to_num"):
            continue  # sinh động, test bên dưới
        assert items, f"không có item cho {kind}"
        for it in items:
            q = core.make_question(kind, it, c)
            assert q["tag"] and q["id"] and q["prompt"], (kind, it)
            assert core.tag_of(kind, it) == q["tag"], (kind, it)
            if q["type"] == "choice":
                assert q["answer"] in q["options"], q
            a = q["answer"]
            for g in (a if isinstance(a, list) and q["type"] == "text" else [a]):
                assert core.grade(q, g), q
    for it in core.number_items(120):
        for k in ("num_to_word", "word_to_num"):
            q = core.make_question(k, it, c)
            assert core.grade(q, q["answer"][0] if isinstance(q["answer"], list) else q["answer"])


def _df(rows):
    d = pd.DataFrame(rows, columns=["item_id", "tag", "correct"])
    d["ts"] = pd.date_range("2026-12-01", periods=len(d), freq="min")
    d["secs"] = 3.0
    return d


def test_pick_prefers_weak():
    c = core.load()
    gender = [("artikel", it, "artikel_gender") for it in c["items"]["artikel"]]
    plural = [("plural", it, "plural") for it in c["items"]["plural"]]
    rows = [(f"artikel:{it['de']}", "artikel_gender", 0) for it in c["items"]["artikel"][:10]] * 2
    rows += [(f"plural:{it['de']}", "plural", 1) for it in c["items"]["plural"][:10]] * 2
    df = _df(rows)
    tt = core.tag_table(df)
    assert tt.iloc[0]["tag"] == "artikel_gender" and tt.iloc[0]["flag"] == "🔴"
    assert core.weak_tags(df) == ["artikel_gender"]
    random.seed(0)
    hits = sum(k == "artikel" for _ in range(200) for k, _ in core.pick(gender + plural, df, 5, weak=True))
    assert hits / 1000 > 0.55, hits  # nền 50% nếu ngẫu nhiên; lệch rõ về tag yếu
    assert core.tag_table(_df([])).empty


def test_pick_explores_unseen_topics():
    pool = [("vocab_de_vi", {"full": f"w{i}", "topic": t}, "vocab") for t in ("a", "b") for i in range(50) if (t, i) != ("b", 0)]
    pool = [(k, {**it, "full": f"{it['topic']}{it['full']}"}, tg) for k, it, tg in pool]
    rows = [(f"vocab_de_vi:a{f'w{i}'}", "vocab", 1) for i in range(50)]  # topic a đã làm đúng hết, topic b chưa đụng tới
    d = _df(rows)
    d["topic"] = "a"
    random.seed(0)
    hits = sum(it["topic"] == "b" for _ in range(100) for _, it in core.pick(pool, d, 6, weak=True))
    assert hits / 600 > 0.7, hits


def test_weighted_numbers():
    rows = [(f"num_to_word:{n}", "zahlen", 0) for n in (13, 14, 15, 16, 17, 18)] * 2 + [(f"num_to_word:{n}", "zahlen", 1) for n in (21, 22, 23, 24)] * 3
    df = _df(rows)
    assert core.num_part_table(df).iloc[0]["part"] in ("zehn", "sechzehn", "siebzehn")
    random.seed(0)
    hits = sum(13 <= it["n"] <= 18 for _ in range(200) for it in core.weighted_numbers(df, 99, k=6))
    assert hits / 1200 > 0.3, hits  # nền ~ 6/100 nếu đều; (có 4 nhóm cỡ nên <20 chiếm sẵn 1/4)
    assert len(core.weighted_numbers(_df([]), 9999, k=60)) == 60


def test_db_roundtrip():
    p = Path(tempfile.mkdtemp()) / "t.db"
    q = {"id": "x:1", "tag": "t", "kind": "k", "lektion": 1, "topic": "z", "prompt": "p", "type": "text", "answer": "a"}
    assert db.attempts(p).empty
    db.log(q, True, "a", 2.5, p)
    db.log(q, False, "b", 1.0, p)
    d = db.attempts(p)
    assert len(d) == 2 and d["correct"].tolist() == [1, 0] and d["given"].tolist() == ["a", "b"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
