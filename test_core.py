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
    assert c["lektions"] == [1, 2, 3, 4]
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


def test_exercise_formats():
    c = core.load()
    random.seed(5)
    for k in ("conj_table", "pairs", "wortkasten", "ending", "letters", "sort", "dialog_order", "read_tf", "punct", "word_chain", "word_search"):
        assert c["items"][k], k
    assert core.grade({"type": "words", "answer": ["a", "b"]}, "b a") and not core.grade({"type": "words", "answer": ["a", "b"]}, "a a") and not core.grade({"type": "words", "answer": ["a", "b"]}, "a")
    it = c["items"]["conj_table"][0]  # bảng chia: đủ mọi ô mới đúng
    q = core.make_question("conj_table", it, c)
    bad = it["forms"][:]
    bad[1] = "xx"
    assert q["type"] == "table" and len(q["prefill"]) == 2 and core.grade(q, it["forms"]) and not core.grade(q, bad)
    for k in ("pairs", "sort", "wortkasten"):  # nhiều ô chọn, chấm cả bộ
        for it in c["items"][k]:
            q = core.make_question(k, it, c)
            assert q["single"] and len(q["pairs"]) == len(q["answer"]) and set(q["answer"]) <= set(q["options"]), q
            assert core.grade(q, q["answer"]) and not core.grade(q, ["__"] * len(q["answer"]))
            if k == "wortkasten":
                assert q["body"].count("＿＿＿") == len(q["answer"]), q
    for it in c["items"]["ending"]:  # gốc + đuôi = đúng dạng chia trong câu
        q = core.make_question("ending", it, c)
        assert it["stem"] + it["ending"] == core._bare(it["de"].split()[it["idx"]]) and "＿＿" in q["prompt"], q
    for it in c["items"]["letters"]:
        q = core.make_question("letters", it, c)
        masked = q["prompt"].split("**")[1]
        assert "＿" in masked and "*" not in masked and q["answer"][0].startswith(it["art"] + " " + it["de"]), q
    for it in c["items"]["word_search"]:  # đủ từ, nằm ngang hoặc dọc
        q = core.make_question("word_search", it, c)
        g = [r.split() for r in q["body"].strip("`\n").split("\n")]
        rows = ["".join(r) for r in g] + ["".join(col) for col in zip(*g)]
        assert len(g) == 9 and all(any(w.upper() in r for r in rows) for w in it["words"]), (it["words"], g)
    for it in c["items"]["word_chain"]:
        q = core.make_question("word_chain", it, c)
        chain = q["prompt"].split("**")[-2]
        assert sorted(chain) == sorted("".join(it["words"]).upper()) and all(w.upper() in chain for w in it["words"]), q
    for it in c["items"]["dialog_order"]:
        q = core.make_question("dialog_order", it, c)
        assert q["lines"] and core.grade(q, it["lines"]) and not core.grade(q, it["lines"][::-1]) and sorted(q["options"]) == sorted(it["lines"])
    answers = {core.make_question("read_tf", it, c)["answer"] for it in c["items"]["read_tf"]}
    assert answers == {"richtig", "falsch"}
    for it in c["items"]["read_tf"]:
        q = core.make_question("read_tf", it, c)
        assert (q["answer"] == "falsch") == bool(q["note"]), q  # câu falsch luôn kèm lời sửa
    for it in c["items"]["punct"]:
        q = core.make_question("punct", it, c)
        assert q["answer"][0] == it["de"].strip()[-1], q


def test_part_logging_and_retry():
    c = core.load()
    random.seed(9)
    # mỗi ô một lần thử; id gốc + #ô; ô đúng/sai tính riêng
    it = next(x for x in c["items"]["sort"] if x["tag"] == "artikel_gender")
    q = core.make_question("sort", it, c)
    given = q["answer"][:]
    given[0] = next(o for o in q["options"] if o != q["answer"][0])
    rows = core.part_attempts(q, given)
    assert len(rows) == len(q["answer"]) and [r[1] for r in rows] == [False] + [True] * (len(given) - 1)
    assert all(r[0]["id"].startswith(q["id"] + "#") and r[0]["kind"] == "sort" for r in rows)
    # hỏi lại: sort/pairs giữ ô sai + tối đa 2 ô đúng; chấm đúng với đáp án mới
    r = core.retry_question(q, given)
    assert r["retry"] and r["pairs"][0:0] == [] and q["pairs"][0] in r["pairs"] and 1 < len(r["pairs"]) <= 3 and core.grade(r, r["answer"])
    # hộp từ: chỉ ô sai để trống, ô đúng hiện đáp án
    w = core.make_question("wortkasten", c["items"]["wortkasten"][0], c)
    g = w["answer"][:]
    g[1] = "zzz"
    r = core.retry_question(w, g)
    assert r["part_idx"] == [1] and r["body"].count("＿＿＿") == 1 and r["answer"] == [w["answer"][1]] and core.grade(r, r["answer"])
    assert "\n\n" in w["body"]  # mỗi phần một dòng
    # bảng chia: ô đúng được điền sẵn; ô có sẵn không tính lượt thử
    t = core.make_question("conj_table", c["items"]["conj_table"][0], c)
    g = t["answer"][:]
    g[0] = "xx" if 0 not in t["prefill"] else g[0]
    r = core.retry_question(t, g)
    assert set(t["prefill"]) <= set(r["prefill"]) and len(core.part_attempts(t, g)) == 6 - len(t["prefill"])
    assert core.retry_question({"type": "text", "answer": ["a"]}, None)["retry"]
    # ô hay sai được chọn nhiều hơn: bộ > 6 ô, ô 0 từng sai nhiều
    big = max((x for x in c["items"]["sort"] if x["tag"] != "artikel_gender"), key=lambda x: len(x["items"]))  # bộ lớn nhất: nền ngẫu nhiên ≈ 6/n
    base = f"sort:{big['key']}"
    hist = {f"{base}#0": 0.95, **{f"{base}#{j}": 0.02 for j in range(1, len(big["items"]))}}
    hits = sum(0 in core.make_question("sort", big, c, hist=hist)["part_idx"] for _ in range(200))
    none = sum(0 in core.make_question("sort", big, c)["part_idx"] for _ in range(200))
    assert hits > none + 20 and hits > 150, (hits, none)
    # pick: id có #ô quy về câu gốc (không bị coi là câu chưa làm)
    q2 = core.make_question("pairs", c["items"]["pairs"][0], c)
    rows = [(f"{q2['id']}#{j}", "fragewort", 1) for j in q2["part_idx"]]
    df = _df(rows)
    assert core._base_ids(df["item_id"]).unique().tolist() == [q2["id"]]
    assert core.part_hist(df) and all(0 < v < 1 for v in core.part_hist(df).values())
    assert core.part_hist(_df([])) == {}


def test_writing():
    c = core.load()
    assert len(c["items"]["write"]) >= 6
    for it in c["items"]["write"]:  # bài mẫu phải đạt checklist (load đã kiểm), thiếu ý/ngắn thì không đạt
        q = core.make_question("write", it, c)
        ok = core.check_writing(q, q["answer"], lt=False)
        assert ok["ok"] and not ok["lt"] and ok["words"] >= q["min_words"] and core.grade(q, q["answer"]) in (True, False)
        assert not core.check_writing(q, "Ich wohne.", lt=False)["ok"] and not core.check_writing(q, "", lt=False)["ok"]
        rows = core.write_attempts(q, core.check_writing(q, q["answer"], lt=False))
        assert len(rows) == len(q["checks"]) and all(r[1] and "#" in r[0]["id"] for r in rows)
    ser = [x for x in c["items"]["write"] if x["title"] == "Stellen Sie sich vor"][0]
    q = core.make_question("write", ser, c)
    bad = core.check_writing(q, "Hallo, ich heiße Minh. Ich komme aus Vietnam. Ich wohne in Berlin. Ich spreche Deutsch und Englisch.", lt=False)
    assert bad["ok"]
    assert core._base_ids(pd.Series([f"{q['id']}#0", f"{q['id']}#2"])).nunique() == 1
    if core._lt():  # cần Java + language_tool_python; thiếu thì bỏ qua phần này
        r = core.check_writing(q, "ich heisse Minh. Ich komme aus Vietnam und wohne in Berlin. Ich spreche Deutsch.")
        assert r["lt"] and not r["ok"] and any("heisse" in e["bad"] for e in r["errors"]) and not any(e["bad"] == "Minh" for e in r["errors"])
        assert core.check_writing(q, q["answer"])["ok"]


def test_new_kinds():
    assert core.price_words(220) == ["zwei Euro zwanzig", "zwei Euro zwanzig Cent"]
    assert core.price_words(109)[0] == "ein Euro neun" and core.price_words(99) == ["neunundneunzig Cent"] and core.price_words(100) == ["ein Euro"]
    c = core.load()
    for kind in ("anagram", "preis", "hoeren"):
        assert c["items"][kind]
        for it in c["items"][kind]:
            q = core.make_question(kind, it, c)
            assert core.grade(q, q["answer"][0] if isinstance(q["answer"], list) else q["answer"]) and not core.grade(q, "zzz")
            assert core._item_key(kind, it) == q["id"] and core.tag_of(kind, it) == q["tag"]
    q = core.make_question("hoeren", next(x for x in c["items"]["hoeren"] if x["topic"] == "telefon"), c)
    assert core.grade(q, " ".join(q["answer"][0]))  # số điện thoại gõ cách nhau vẫn đúng
    for it in c["items"]["cloze"]:
        assert it["text"].count("___") == 1, it["text"]


def test_game_server_auth():
    import base64, tempfile, threading, urllib.error, urllib.request
    from pathlib import Path
    from game.serve import make_server
    tmp = tempfile.TemporaryDirectory()
    srv = make_server("127.0.0.1", 0, "mk", Path(tmp.name) / "save.json")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    try:
        for method in ("GET", "HEAD"):
            try:
                urllib.request.urlopen(urllib.request.Request(url, method=method), timeout=5)
                raise AssertionError("phải bị chặn khi thiếu mật khẩu")
            except urllib.error.HTTPError as e:
                assert e.code == 401
        auth = {"Authorization": "Basic " + base64.b64encode(b"u:mk").decode()}
        assert urllib.request.urlopen(urllib.request.Request(url, headers=auth), timeout=5).status == 200
        save = url.replace("index.html", "save.json")
        send = lambda body: urllib.request.urlopen(urllib.request.Request(save, data=body, headers={**auth, "Content-Type": "application/json"}), timeout=5).status
        assert send(b'{"t": 2, "stars": 5}') == 204 and send(b'{"t": 1, "stars": 0}') == 204  # bản cũ bị bỏ qua
        assert urllib.request.urlopen(urllib.request.Request(save, headers=auth), timeout=5).read() == b'{"t": 2, "stars": 5}'
        for bad in (urllib.request.Request(save), urllib.request.Request(save, data=b'{"t": 3}')):
            try:
                urllib.request.urlopen(bad, timeout=5)
                raise AssertionError("thiếu mật khẩu phải bị chặn")
            except urllib.error.HTTPError as e:
                assert e.code == 401
    finally:
        srv.shutdown()
        srv.server_close()
        tmp.cleanup()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
