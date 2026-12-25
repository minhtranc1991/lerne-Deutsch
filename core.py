"""Nội dung YAML -> câu hỏi -> chấm điểm -> thống kê điểm yếu. Không phụ thuộc Streamlit."""
import collections
import difflib
import html
import math
import os
import random
import re
import shutil
from pathlib import Path

import pandas as pd
import yaml

CONTENT = Path(__file__).parent / "content"
PRONOUNS = ["ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie"]
KINDS = {
    "vocab_de_vi": "Từ vựng: Đức → Việt (chọn)",
    "vocab_vi_de": "Từ vựng: Việt → Đức (gõ)",
    "vocab_match": "Nối 5 từ Đức với nghĩa Việt",
    "artikel": "Mạo từ der/die/das",
    "plural": "Số nhiều",
    "verb": "Chia động từ",
    "mcq": "Trắc nghiệm A/B/C/D",
    "cloze": "Hoàn thành câu (từ cho sẵn)",
    "order": "Sắp xếp câu",
    "translate": "Dịch Việt → Đức",
    "qa": "Bài tập sách (gõ đáp án)",
    "spot_sentence": "Chọn câu đúng ngữ pháp",
    "find_error": "Tìm từ sai trong câu",
    "cloze_type": "Gõ từ còn thiếu (gợi ý chữ cái đầu)",
    "odd_one": "Chọn từ khác nhóm",
    "num_to_word": "Số → chữ",
    "word_to_num": "Chữ → số",
    "conj_table": "Bảng chia động từ (Tabelle ergänzen)",
    "pairs": "Nối hai cột (Ordnen Sie zu)",
    "wortkasten": "Điền từ từ hộp từ (Wortkasten)",
    "ending": "Điền đuôi động từ",
    "letters": "Điền nguyên âm thiếu",
    "sort": "Xếp vào nhóm (Sortieren)",
    "dialog_order": "Sắp xếp hội thoại",
    "read_tf": "Đọc hiểu: richtig / falsch",
    "punct": "Dấu câu: câu hỏi hay câu kể",
    "word_chain": "Wortschlange: tách từ",
    "word_search": "Wortsuche: tìm từ trong bảng",
    "write": "Viết tự do (checklist + LanguageTool)",
    "anagram": "Buchstabensalat: xếp lại chữ cái",
    "preis": "Đọc giá tiền (Preise sprechen)",
    "hoeren": "Nghe và chép lại (giọng máy)",
}
TAG_VI = {
    "adjektiv": "Tính từ", "artikel_bestimmt": "Mạo từ xác định", "artikel_gender": "Giống der/die/das",
    "artikel_unbestimmt": "Mạo từ bất định", "begruessung": "Chào hỏi", "buchstabieren": "Đánh vần", "dialog": "Hội thoại",
    "formular": "Điền biểu mẫu", "fragewort": "Từ để hỏi", "funktion": "Mẫu câu chức năng", "imperativ": "Câu mệnh lệnh",
    "konj_regular": "Chia động từ thường", "konj_s_stem": "Chia động từ gốc -s/ß", "konj_sein_haben": "Chia sein/haben",
    "konj_stem_change": "Động từ đổi nguyên âm", "konj_t_d_stem": "Động từ gốc -t/-d", "modalverb": "Động từ khuyết thiếu",
    "negation_kein": "Phủ định kein", "masse": "Hỏi số đo (hoch/lang/breit/alt)", "plural": "Số nhiều", "praeposition": "Giới từ", "pronomen": "Đại từ",
    "richtung": "Chỉ hướng", "aussprache": "Phát âm", "hoeren": "Nghe", "tage": "Thứ trong tuần", "trennbar": "Động từ tách", "vocab": "Từ vựng",
    "lesen": "Đọc hiểu", "schreiben": "Viết tự do", "satzzeichen": "Dấu câu", "wortstellung": "Trật tự từ", "fehlersuche": "Tìm lỗi sai", "satz_luecke": "Điền từ trong câu", "zahlen": "Số đếm", "translate": "Dịch câu",
}


def tag_label(tag: str) -> str:
    return f"{tag} ({TAG_VI[tag]})" if tag in TAG_VI else tag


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


def price_words(cents: int) -> list[str]:
    """220 -> 'zwei Euro zwanzig' (kèm biến thể có 'Cent'), 99 -> 'neunundneunzig Cent', 109 -> 'ein Euro neun'."""
    e, c = divmod(cents, 100)
    cw = "ein" if c == 1 else number_to_german(c)
    if not e:
        return [f"{cw} Cent"]
    head = f"{'ein' if e == 1 else number_to_german(e)} Euro"
    return [f"{head} {number_to_german(c)}", f"{head} {cw} Cent"] if c else [head]


# ---------- chấm ----------
_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def normalize(s: str) -> str:
    """casefold, bỏ dấu câu, gom khoảng trắng; ä/ö/ü/ß ≡ ae/oe/ue/ss.
    ponytail: bỏ qua viết hoa danh từ; thêm kiểm tra riêng khi cần."""
    s = s.casefold().translate(_FOLD)
    s = re.sub(r"[.,!?;:\"“”„]", " ", s)
    return " ".join(s.split())


_DAYS = {"montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag", "wochenende"}


def alt_orders(toks: list[str]) -> list[list[str]]:
    """Các thứ tự khác cũng đúng khi câu có 'am <Tag>' ngay sau chủ ngữ + động từ (V S am X ... / S V am X ...) hoặc đứng đầu (Am X V S ...).
    Đưa 'am X' lên đầu <-> về sau chủ ngữ; bỏ qua dấu câu khi chấm. ponytail: chỉ xử lý 'am <Tag>', thêm quy tắc khi cần."""
    t = [w.casefold().strip(".,!?") for w in toks]
    if len(toks) > 4 and t[2] == "am" and t[3] in _DAYS:
        return [toks[2:4] + toks[:2] + toks[4:]]
    if len(toks) > 4 and t[0] == "am" and t[1] in _DAYS:
        return [toks[3:4] + toks[2:3] + toks[:2] + toks[4:]]
    return []


def grade(q: dict, given) -> bool:
    if q["type"] == "order":
        return normalize(" ".join(given)) in {normalize(" ".join(a)) for a in [q["answer"], *q.get("alts", [])]}
    if q["type"] in ("choice", "match"):
        return given == q["answer"]
    if q["type"] == "write":
        return check_writing(q, given)["ok"]
    if q["type"] == "table":  # bảng chia: đủ mọi ô
        return len(given) == len(q["answer"]) and all(normalize(g or "") == normalize(a) for g, a in zip(given, q["answer"]))
    if q["type"] == "words":  # tập từ, không phân biệt thứ tự (Wortschlange / Wortsuche)
        toks = given.split() if isinstance(given, str) else given
        return len(toks) == len(q["answer"]) and {normalize(t) for t in toks} == {normalize(a) for a in q["answer"]}
    answers = q["answer"] if isinstance(q["answer"], list) else [q["answer"]]
    norm = (lambda x: normalize(x).replace("-", "").replace(" ", "")) if q.get("tag") == "zahlen" or q.get("digits") else normalize  # số: cho phép tách bằng "-" hoặc dấu cách
    return norm(given or "") in {norm(a) for a in answers}


_LT = []  # [tool | None]: khởi động một lần (Java server), None nếu không chạy được


def _lt():
    if not _LT:
        try:
            if not shutil.which("java"):  # winget cài Temurin nhưng PATH của tiến trình đang chạy có thể chưa cập nhật
                for d in sorted(Path("C:/Program Files/Eclipse Adoptium").glob("jdk-*/bin"), reverse=True)[:1]:
                    os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"
            import language_tool_python
            _LT.append(language_tool_python.LanguageTool("de-DE"))
        except Exception:  # thiếu package / Java / tải model lỗi: chỉ chấm checklist
            _LT.append(None)
    return _LT[0]


def check_writing(q: dict, text: str, lt=None) -> dict:
    """Chấm bài viết tự do: checklist regex (ngữ pháp mục tiêu + đủ ý) và LanguageTool (chính tả, viết hoa, một số lỗi ngữ pháp).
    lt=False: bỏ LanguageTool. Đạt = đủ số từ + mọi mục checklist + không còn lỗi LanguageTool (nếu chạy được)."""
    text = (text or "").strip()
    words = len(re.findall(r"\w+", text))
    checks = [(c["label"], any(re.search(r, text, re.I) for r in c["any"])) for c in q["checks"]]
    tool = _lt() if lt is None else lt or None
    errors = []
    if tool and text:
        for m in tool.check(text):
            bad = text[m.offset:m.offset + m.error_length]
            at_start = not text[:m.offset].strip() or text[:m.offset].rstrip()[-1:] in ".!?"
            if m.category == "TYPOS" and bad[:1].isupper() and not at_start:
                continue  # từ viết hoa giữa câu mà không có trong từ điển: coi là tên riêng (Minh, Hanoi)
            errors.append(dict(rule=m.rule_id, msg=m.message, bad=bad, fix=m.replacements[:3]))
    long_enough = words >= q["min_words"]
    return dict(words=words, checks=checks, errors=errors, lt=bool(tool), long_enough=long_enough,
                ok=long_enough and all(ok for _, ok in checks) and not errors)


def write_attempts(q: dict, rep: dict) -> list[tuple[dict, bool, str]]:
    """Mỗi mục checklist + 'Ngữ pháp/chính tả' (nếu có LanguageTool) là một lần thử riêng (id write:tiêu đề#ô)."""
    parts = [(lab, ok, "" if ok else "thiếu") for lab, ok in rep["checks"]]
    if rep["lt"]:
        parts.append(("Chính tả / ngữ pháp (LanguageTool)", not rep["errors"], "; ".join(e["bad"] for e in rep["errors"])))
    return [(dict(id=f"{q['id']}#{k}", tag=q["tag"], kind="write", lektion=q["lektion"], topic=q["topic"], prompt=f"{q['title']}: {lab}",
                  type="text", answer="đạt"), ok, g) for k, (lab, ok, g) in enumerate(parts)]


def show_answer(q: dict) -> str:
    a = q["answer"]
    if q["type"] == "match":
        return "; ".join(f"{p['de']} = {p['vi']}" for p in q["pairs"])
    if q["type"] == "order":
        return " / ".join((" | " if q.get("lines") else " ").join(x) for x in [a, *q.get("alts", [])])
    if q["type"] == "words":
        return " ".join(a)
    return " / ".join(a) if isinstance(a, list) else str(a)


def diff_html(q: dict, given: str) -> str:
    """Câu trả lời của người dùng, đoạn sai tô đỏ so với đáp án gần nhất (ký tự; câu sắp xếp thì theo từ); chỗ thiếu hiện ‸."""
    words = q["type"] == "order"
    if q.get("tag") == "zahlen":
        given = given.replace("-", "")
    answers = [" ".join(x) for x in [q["answer"], *q.get("alts", [])]] if words else q["answer"] if isinstance(q["answer"], list) else [q["answer"]]
    cut = (lambda x: x.split()) if words else list
    g = cut(given.casefold())
    best = max(answers, key=lambda a: difflib.SequenceMatcher(None, g, cut(a.casefold())).ratio())
    raw, sep = cut(given), " " if words else ""
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, g, cut(best.casefold())).get_opcodes():
        seg = html.escape(sep.join(raw[i1:i2]))
        if op == "equal":
            out.append(seg)
            continue
        if seg:
            out.append(f"<span style='color:#d00;font-weight:700'>{seg}</span>")
        if j2 > j1 and i1 == i2:
            out.append("<span style='color:#d00;font-weight:700'>‸</span>")
    return sep.join(out) if words else "".join(out)


# ---------- sinh bài từ câu mẫu / từ vựng ----------
ODD_BAD = {"ein bisschen", "deutsch", "das Land", "der Monat", "die Jahreszeit", "die Station", "der Weg", "die Taxifahrt", "zu Fuß", "gern",
           "nicht gern", "nicht so gern", "das Hobby", "die Freizeit", "der Wochentag", "der Kollege", "die Kollegin"}  # từ lẫn chủ đề/không phải thành viên của nhóm
ODD_VI = {"land": "tên nước", "sprache": "ngôn ngữ", "monat": "tháng và mùa", "tag": "thứ trong tuần", "farbe": "màu sắc",
          "zahl": "số đếm", "beruf": "nghề nghiệp", "verkehr": "giao thông", "hobby": "sở thích"}  # chủ đề đủ rõ nghĩa để dùng cho "khác nhóm"
_PUNCT = ".,!?;:"


def _bare(tok: str) -> str:
    return tok.strip(_PUNCT + "„“\"")


def verb_error(toks: list[str], verbs: list[dict], rng=random):
    """Thay một dạng chia động từ bằng dạng chắc chắn SAI (ngôi ich/du/ihr, loại trùng dạng er/wir-sie để không vô tình đúng).
    Trả (toks_mới, vị_trí_sai) hoặc None. ponytail: chỉ xét động từ có trong bảng chia; câu có token lặp thì bỏ."""
    if len({t.casefold() for t in toks}) != len(toks):
        return None
    for i, tok in enumerate(toks):
        b = _bare(tok).casefold()
        hit = [v for v in verbs if b in [f.casefold() for f in v["forms"]]]
        if len(hit) != 1:
            continue
        f = [x.casefold() for x in hit[0]["forms"]]
        bad = [hit[0]["forms"][j] for j in (0, 1, 4) if f[j] != b and f[j] not in (f[2], f[3])]
        if bad:
            w = rng.choice(bad)
            w = w[:1].upper() + w[1:] if tok[:1].isupper() else w
            new = toks[:i] + [tok.replace(_bare(tok), w, 1)] + toks[i + 1:]
            return new, i
    return None


_SUBJ = {"ich", "du", "er", "wir", "ihr"}  # sie/Sie/es bỏ vì mơ hồ (số ít/số nhiều, lịch sự)


def blank_candidates(toks: list[str], verbs: list[dict]) -> list[int]:
    """Chỉ khoét chủ ngữ (ich/du/er/wir/ihr) hoặc động từ đã chia: luyện ngữ pháp, không khoét tên riêng/danh từ."""
    vf = {f.casefold() for v in verbs for f in v["forms"]}
    return [i for i, t in enumerate(toks) if _bare(t).isalpha() and _bare(t).casefold() in vf | _SUBJ]


def _shuffled(toks: list[str], bad: set, rng, k: int, verbs=()) -> list[str]:
    """k câu sai trật tự (xáo trộn). Chữ hoa đầu câu và dấu cuối câu được sửa cho khỏi lộ. Ưu tiên bản xáo mà động từ chia
    rơi vào vị trí ≥ 4 (chắc chắn sai V2), nới dần nếu câu quá ngắn."""
    vf = {f.casefold() for v in verbs for f in v["forms"]}
    end = toks[-1][len(toks[-1].rstrip(_PUNCT)):]
    words = toks[:-1] + [toks[-1].rstrip(_PUNCT)]
    out = []
    for min_pos in (3, 2, 0):
        for _ in range(60):
            if len(out) >= k:
                return out
            w = words[:]
            rng.shuffle(w)
            if any(_bare(x).casefold() in vf and j < min_pos for j, x in enumerate(w)):
                continue
            w = [x[:1].lower() + x[1:] if x == toks[0] and j else x for j, x in enumerate(w)]  # từ đầu câu gốc đứng giữa thì hạ chữ thường
            w[0] = w[0][:1].upper() + w[0][1:]
            sent = " ".join(w) + end
            if normalize(sent) not in bad and sent not in out:
                out.append(sent)
    return out


# ---------- dạng bài tự sinh từ từ vựng / động từ / câu mẫu ----------
_END = ("e", "st", "t", "en", "est", "et")


def _ending_item(v: dict, verbs: list[dict]):
    """Câu mẫu có động từ chia đều (gốc + đuôi) -> (vị trí, gốc, đuôi, tag). Bỏ động từ đổi nguyên âm (fährt, liest...)."""
    for i, tok in enumerate(v["de"].split()):
        b = _bare(tok)
        hit = [x for x in verbs if b.casefold() in [f.casefold() for f in x["forms"]]]
        if len(hit) != 1 or not b.isalpha():
            continue
        inf = hit[0]["inf"]
        stem = inf[:-2] if inf.endswith("en") else inf[:-1]
        if b.casefold().startswith(stem) and b[len(stem):].casefold() in _END:
            return i, b[:len(stem)], b[len(stem):], hit[0]["tag"]
    return None


def _word_groups(vocab: list[dict], k: int, max_len: int, seed: int) -> list[dict]:
    """Nhóm k từ cùng chủ đề (chủ đề rõ nghĩa), không từ nào nằm trong từ khác để chuỗi/bảng chỉ có một cách đọc."""
    by = {}
    for v in vocab:
        if v["topic"] in ODD_VI and v["full"] not in ODD_BAD and v["de"].isalpha() and "ß" not in v["de"] and 3 <= len(v["de"]) <= max_len:
            by.setdefault(v["topic"], []).append(v)
    rng, out = random.Random(seed), []
    for t, vs in sorted(by.items()):
        rng.shuffle(vs)
        for i in range(0, len(vs) - k + 1, k):
            ws = [x["de"] for x in vs[i:i + k]]
            low = [w.casefold() for w in ws]
            if len(set(low)) == k and not any(a != b and a in b for a in low for b in low):
                out.append({"topic": t, "words": ws, "key": "|".join(ws), "lektion": max(x["lektion"] for x in vs[i:i + k]), "tag": "vocab"})
    return out


def _auto_items(items: dict):
    items["conj_table"] = list(items["verb"])
    nouns = sorted(items["artikel"], key=lambda v: v["full"])
    random.Random(0).shuffle(nouns)
    for i in range(0, len(nouns) - 5, 6):  # 6 danh từ mỗi nhóm, phải có ≥2 giống
        ch = {v["de"]: v["art"] for v in nouns[i:i + 6]}
        if len(ch) == 6 and len(set(ch.values())) > 1:
            items["sort"].append({"lektion": max(v["lektion"] for v in nouns[i:i + 6]), "topic": "vocab", "tag": "artikel_gender", "key": "auto:" + "|".join(ch),
                                  "title": "Xếp mỗi danh từ vào đúng mạo từ", "cats": ["der", "die", "das"], "items": ch})
    items["ending"] = []
    for v in items["translate"]:
        e = _ending_item(v, items["verb"])
        if e:
            items["ending"].append({**v, "tag": e[3], "idx": e[0], "stem": e[1], "ending": e[2]})
    items["letters"] = [{**v, "tag": "plural"} for v in items["plural"] if v.get("art") and v["de"].isalpha() and len(v["de"]) >= 4]
    one = [v for v in items["translate"] if v["de"].strip()[-1] in ".?" and sum(v["de"].count(c) for c in ".?!") == 1]
    items["punct"] = [{**v, "tag": "satzzeichen"} for v in random.Random(0).sample(one, min(60, len(one)))]
    items["word_chain"] = _word_groups(items["vocab_de_vi"], 4, 9, 1)
    items["word_search"] = _word_groups(items["vocab_de_vi"], 5, 8, 2)
    items["anagram"] = [v for v in items["artikel"] if v["de"].isalpha() and 4 <= len(v["de"]) <= 10]
    rng = random.Random(3)
    cents = rng.sample(range(20, 100), 8) + [e * 100 + c for e, c in zip(rng.choices(range(1, 20), k=40), rng.choices(range(5, 100), k=40))] + [100, 109, 201, 300]
    items["preis"] = [{"n": n, "lektion": 4, "topic": "preis"} for n in dict.fromkeys(cents)]
    items["hoeren"] = _listening(items["translate"])


_NAMES = "Weber Hansen Kowalski Maurer Schmidt Fischer Gruber Wagner Becker Hoffmann Yildirim Manzoni".split()  # tên trong sách


def _listening(sents: list[dict]) -> list[dict]:
    """Nghe chép: số điện thoại, đánh vần tên, giá tiền, câu ngắn. 'say' là văn bản cho giọng đọc của trình duyệt."""
    rng = random.Random(4)
    out = []
    for _ in range(30):
        num = "0" + "".join(rng.choices("0123456789", k=rng.randint(6, 9)))
        out.append(dict(topic="telefon", lektion=1, say=", ".join(_ONES[int(d)] for d in num), answer=num, digits=True, ask="số điện thoại (chữ số)"))
    out += [dict(topic="buchstabieren", lektion=1, say=", ".join(n.upper()), answer=n, ask="tên được đánh vần") for n in _NAMES]
    for _ in range(30):
        e, c = rng.randint(1, 20), rng.randrange(5, 100, 5)
        out.append(dict(topic="preis", lektion=4, say=f"{e} Euro {c}", answer=f"{e},{c:02d}", ask="giá tiền (dạng 2,20)"))
    out += [dict(topic="satz", lektion=v["lektion"], say=v["de"], answer=v["de"], ask="câu nghe được", vi=v["vi"])
            for v in sents if len(v["de"].split()) <= 8 and not any(ch.isdigit() for ch in v["de"])]
    return [{**x, "tag": "hoeren"} for x in out]


def _word_grid(words: list[str], rng, n=9) -> list[list[str]]:
    """Bảng n×n: từ đặt ngang → hoặc dọc ↓ (có thể giao nhau ở chữ giống nhau), ô còn lại điền chữ ngẫu nhiên."""
    for _ in range(300):
        g = [[None] * n for _ in range(n)]
        for w in sorted(words, key=len, reverse=True):
            W = w.upper()
            for _ in range(100):
                dr, dc = rng.choice([(0, 1), (1, 0)])
                r, c = rng.randrange(n - (len(W) - 1) * dr), rng.randrange(n - (len(W) - 1) * dc)
                cells = [(r + dr * k, c + dc * k) for k in range(len(W))]
                if all(g[a][b] in (None, ch) for (a, b), ch in zip(cells, W)):
                    for (a, b), ch in zip(cells, W):
                        g[a][b] = ch
                    break
            else:
                break
        else:
            return [[x or rng.choice("ABCDEFGHIKLMNORSTUW") for x in row] for row in g]
    raise RuntimeError(f"không xếp được {words}")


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
            items["vocab_match"].append(v)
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
                items["order"].append({**v, "alts": alt_orders(toks)})
            items["translate"].append({**v, "alts": alt_orders(toks)})

        for v in d.get("qa", []):
            w = f"{f.name} qa {v.get('prompt')}"
            _need(v.get("prompt") and v.get("answer") and v.get("tag"), w, "thiếu prompt/answer/tag")
            v = {**base, "topic": "buch", **v}
            v["answer"] = v["answer"] if isinstance(v["answer"], list) else [v["answer"]]
            if new("qa", v["prompt"]):
                items["qa"].append(v)

        for v in d.get("pairs", []):  # Ordnen Sie zu: nối cột trái với cột phải
            w = f"{f.name} pairs {v.get('title')}"
            _need(v.get("title") and v.get("tag") and len(v.get("items", [])) >= 3, w, "cần title, tag, ≥3 cặp")
            _need(all(len(p) == 2 for p in v["items"]) and len({p[0] for p in v["items"]}) == len(v["items"]), w, "mỗi cặp [trái, phải]; vế trái không trùng")
            if new("pairs", v["title"]):
                items["pairs"].append({**base, "topic": "buch", **v})

        for v in d.get("texts", []):  # Wortkasten: đoạn văn nhiều chỗ ___ + hộp từ chung
            w = f"{f.name} texts {v.get('title')}"
            _need(v.get("title") and v.get("tag") and v.get("text"), w, "cần title, text, tag")
            _need(v["text"].count("___") == len(v.get("answers", [])) >= 2, w, "số ___ phải bằng số answers (≥2)")
            _need(all(a in v.get("bank", []) for a in v["answers"]), w, "mọi answer phải nằm trong bank")
            if new("wortkasten", v["title"]):
                items["wortkasten"].append({**base, "topic": "buch", **v})

        for v in d.get("sorts", []):  # Sortieren: xếp từ vào nhóm
            w = f"{f.name} sorts {v.get('title')}"
            _need(v.get("title") and v.get("tag") and len(v.get("cats", [])) >= 2 and len(v.get("items", {})) >= 3, w, "cần title, tag, ≥2 cats, ≥3 items")
            _need(all(c in v["cats"] for c in v["items"].values()), w, "giá trị của items phải nằm trong cats")
            if new("sort", v["title"]):
                items["sort"].append({**base, "topic": "buch", "key": v["title"], **v})

        for v in d.get("dialogs", []):  # sắp xếp các dòng hội thoại
            w = f"{f.name} dialogs {v.get('title')}"
            _need(v.get("title") and v.get("tag") and len(v.get("lines", [])) >= 3, w, "cần title, tag, ≥3 lines")
            _need(len(set(v["lines"])) == len(v["lines"]), w, "các dòng không được trùng nhau")
            if new("dialog_order", v["title"]):
                items["dialog_order"].append({**base, "topic": "buch", **v})

        for v in d.get("reads", []):  # đoạn văn + các câu richtig/falsch
            w = f"{f.name} reads {v.get('title')}"
            _need(v.get("title") and v.get("tag") and v.get("text") and v.get("statements"), w, "cần title, text, tag, statements")
            for st_ in v["statements"]:
                _need(st_.get("s") and isinstance(st_.get("ok"), bool), w, "mỗi statement cần s và ok (true/false)")
                if new("read_tf", f"{v['title']}:{st_['s']}"):
                    items["read_tf"].append({**base, "topic": "buch", "title": v["title"], "text": v["text"], "tag": v["tag"], **st_})
        for v in d.get("writes", []):  # bài viết tự do: đề + checklist regex + bài mẫu
            w = f"{f.name} writes {v.get('title')}"
            _need(v.get("title") and v.get("tag") and v.get("prompt") and v.get("sample") and v.get("checks"), w, "cần title, tag, prompt, sample, checks")
            for c in v["checks"]:
                _need(c.get("label") and c.get("any"), w, "mỗi check cần label và any (danh sách regex)")
                for r in c["any"]:
                    re.compile(r)
                _need(any(re.search(r, v["sample"], re.I) for r in c["any"]), w, f"bài mẫu không đạt check '{c['label']}'")
            if new("write", v["title"]):
                items["write"].append({**base, "topic": "buch", "min_words": 15, **v})
    sents = items["translate"]
    items["spot_sentence"] = [v for v in sents if len(v["de"].split()) >= 4]
    items["find_error"] = [{**v, "tag": "fehlersuche"} for v in sents if verb_error(v["de"].split(), items["verb"])]
    items["cloze_type"] = [{**v, "tag": "satz_luecke"} for v in sents if blank_candidates(v["de"].split(), items["verb"])]
    items["odd_one"] = [v for v in items["vocab_de_vi"] if v["topic"] in ODD_VI and v["full"] not in ODD_BAD]
    _auto_items(items)
    vi_of = {normalize(x["de"]): x["vi"] for x in items["translate"]}  # nghĩa Việt cho đáp án qa trùng một câu mẫu (vd. Imperativ)
    for x in items["qa"]:
        x.setdefault("vi", next((vi_of[normalize(a)] for a in x["answer"] if normalize(a) in vi_of), None))
    return {"items": items, "lektions": sorted(lektions)}


# ---------- sinh câu hỏi ----------
def _choices(correct, pool, k=3):
    others = [p for p in dict.fromkeys(pool) if p != correct]
    opts = random.sample(others, min(k, len(others))) + [correct]
    random.shuffle(opts)
    return opts


def make_question(kind: str, it: dict, content: dict, rng=random, hist: dict | None = None) -> dict:
    q = {"kind": kind, "lektion": it.get("lektion", 0), "topic": it.get("topic", ""), "options": []}
    allv = content["items"]["vocab_de_vi"]
    if kind == "vocab_de_vi":
        q |= dict(tag="vocab", type="choice", id=f"{kind}:{it['full']}", prompt=f"**{it['full']}** nghĩa là gì?",
                  answer=it["vi"], options=_choices(it["vi"], [v["vi"] for v in allv]))
    elif kind == "vocab_vi_de":
        same = [v["full"] for v in allv if v["vi"] == it["vi"]]  # nhiều từ Đức cùng nghĩa (hundert/einhundert...) đều đúng
        hint = {"verb": " (động từ)", "adj": " (tính từ)", "zahl": " (số)"}.get(it["topic"], "") + (" (kèm mạo từ)" if it.get("art") else "")
        q |= dict(tag="vocab", type="text", id=f"{kind}:{it['full']}", prompt=f"Dịch sang tiếng Đức: **[{it['vi']}]**{hint}",
                  answer=same if len(same) > 1 else it["full"])
    elif kind == "vocab_match":
        near = [v for v in allv if v["topic"] == it["topic"] and v["vi"] != it["vi"]]  # ưu tiên cùng chủ đề cho khó hơn
        rest = [v for v in allv if v["vi"] != it["vi"] and v not in near]
        pairs = [it]
        for v in rng.sample(near, min(4, len(near))) + rng.sample(rest, 4):
            if len(pairs) < 5 and all(v["vi"] != x["vi"] for x in pairs):
                pairs.append(v)
        rng.shuffle(pairs)
        q |= dict(tag="vocab", type="match", id=f"{kind}:{it['full']}", prompt="Nối mỗi từ với nghĩa đúng",
                  pairs=[dict(de=v["full"], vi=v["vi"], lektion=v["lektion"], topic=v["topic"]) for v in pairs],
                  answer=[v["vi"] for v in pairs], options=rng.sample([v["vi"] for v in pairs], len(pairs)))
    elif kind == "spot_sentence":
        toks = it["de"].split()
        bad = {normalize(" ".join(a)) for a in [toks, *it.get("alts", [])]}
        wrong = _shuffled(toks, bad, rng, 3, content["items"]["verb"])
        ve = verb_error(toks, content["items"]["verb"], rng)
        if ve and len(wrong) == 3:
            wrong[0] = " ".join(ve[0])
        opts = [" ".join(toks), *wrong]
        rng.shuffle(opts)
        q |= dict(tag="wortstellung", type="choice", id=f"{kind}:{it['de']}", prompt=f"Câu nào đúng ngữ pháp? _{it['vi']}_",
                  answer=" ".join(toks), options=opts)
    elif kind == "find_error":
        toks = it["de"].split()
        new, i = verb_error(toks, content["items"]["verb"], rng)
        q |= dict(tag="fehlersuche", type="choice", inline=True, id=f"{kind}:{it['de']}", answer=new[i], options=new,
                  prompt=f"Chọn từ SAI trong câu: **{' '.join(new)}**  \n_(nghĩa: {it['vi']})_", note=f"Câu đúng: {it['de']}")
    elif kind == "cloze_type":
        toks = it["de"].split()
        i = rng.choice(blank_candidates(toks, content["items"]["verb"]))
        b = _bare(toks[i])
        shown = toks[:i] + [toks[i].replace(b, b[0] + "＿" * (len(b) - 1), 1)] + toks[i + 1:]
        q |= dict(tag="satz_luecke", type="text", id=f"{kind}:{it['de']}", answer=[b], note=f"Câu đầy đủ: {it['de']}",
                  prompt=f"Điền từ còn thiếu ({len(b)} chữ cái): **{' '.join(shown)}**  \n_{it['vi']}_")
    elif kind == "odd_one":
        ok = [v for v in allv if v["topic"] in ODD_VI and v["full"] not in ODD_BAD]
        same = [v for v in ok if v["topic"] == it["topic"] and v["full"] != it["full"] and v["vi"] != it["vi"]]
        odd = rng.choice([v for v in ok if v["topic"] != it["topic"]])
        opts = [it["full"], *[v["full"] for v in rng.sample(same, 2)], odd["full"]]
        rng.shuffle(opts)
        q |= dict(tag="vocab", type="choice", inline=True, id=f"{kind}:{it['full']}", prompt="Từ nào **khác nhóm** với ba từ còn lại?",
                  answer=odd["full"], options=opts,
                  note=f"Ba từ kia là {ODD_VI[it['topic']]}; {odd['full']} ({odd['vi']}) là {ODD_VI[odd['topic']]}.")
    elif kind == "artikel":
        q |= dict(tag="artikel_gender", type="choice", id=f"{kind}:{it['de']}", prompt=f"___ **{it['de']}** ({it['vi']})",
                  answer=it["art"], options=["der", "die", "das"])
    elif kind == "plural":
        q |= dict(tag="plural", type="text", id=f"{kind}:{it['de']}", prompt=f"Số nhiều của **{it['full']}**", answer=[it["pl"], "die " + it["pl"]])  # chấp nhận cả khi có mạo từ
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
                  answer=toks, alts=it.get("alts", []), options=rng.sample(toks, len(toks)))
    elif kind == "qa":
        q |= dict(tag=it["tag"], type="text", id=f"qa:{it['prompt']}", prompt=it["prompt"], answer=it["answer"], vi=it.get("vi"))
    elif kind == "translate":
        q |= dict(tag="translate", type="text", id=f"{kind}:{it['de']}", prompt=f"Dịch sang tiếng Đức: **{it['vi']}**" + pron_hint(it["vi"]),
                  answer=[it["de"], *(" ".join(a) for a in it.get("alts", []))] if it.get("alts") else it["de"])
    elif kind == "num_to_word":
        n = it["n"]
        q |= dict(tag="zahlen", type="text", id=f"{kind}:{n}", prompt=f"Viết bằng chữ: **{n}**" + (" (có thể tách bằng dấu -)" if n >= 100 else ""), answer=num_variants(n))
    elif kind == "word_to_num":
        n = it["n"]
        q |= dict(tag="zahlen", type="text", id=f"{kind}:{n}", prompt=f"Số nào? **{number_to_german(n)}**", answer=str(n))
    elif kind in ("pairs", "sort", "wortkasten"):  # nhiều ô chọn: một câu, mỗi ô là một lần thử riêng (xem part_attempts)
        base = f"{kind}:{it.get('key', it['title'])}"
        body = gaps = None
        if kind == "wortkasten":
            rows = [(j, f"({j + 1})", a) for j, a in enumerate(it["answers"])]
            src = it["bank"]
            gaps = dict(parts=it["text"].replace("  ", "\n\n").split("___"), answers=it["answers"])  # hai dấu cách trong YAML = xuống dòng
            body = _gap_body(gaps, set(range(len(rows))))
        else:
            lst = [tuple(x) for x in it["items"]] if kind == "pairs" else list(it["items"].items())
            rows = [(j, *lst[j]) for j in _pick_parts(lst, kind, base, rng, hist)]
            rng.shuffle(rows)
            src = [b for _, _, b in rows] if kind == "pairs" else it["cats"]
        opts = list(dict.fromkeys(src))
        if kind != "sort":
            rng.shuffle(opts)
        q |= dict(tag=it["tag"], type="match", single=True, id=base, prompt=it["title"], body=body, gaps=gaps,
                  pairs=[dict(de=a, vi=b) for _, a, b in rows], answer=[b for _, _, b in rows], options=opts,
                  part_idx=[j for j, _, _ in rows], part_prompts=[f"{it['title']} — {a}" for _, a, _ in rows])
    elif kind == "conj_table":
        q |= dict(tag=it["tag"], type="table", id=f"{kind}:{it['inf']}", prompt=f"Hoàn thành bảng chia **{it['inf']}** ({it.get('vi', '')})",
                  answer=it["forms"], prefill=sorted(rng.sample(range(6), 2)),
                  part_idx=list(range(6)), part_prompts=[f"{it['inf']}: {pr} ___" for pr in PRONOUNS])
    elif kind == "dialog_order":
        q |= dict(tag=it["tag"], type="order", lines=True, id=f"{kind}:{it['title']}", prompt=f"Sắp xếp các dòng thành hội thoại: **{it['title']}**",
                  answer=it["lines"], alts=[], options=rng.sample(it["lines"], len(it["lines"])))
    elif kind == "read_tf":
        q |= dict(tag=it["tag"], type="choice", inline=True, id=f"{kind}:{it['title']}:{it['s']}", prompt=f"Câu này **richtig** hay **falsch**? _{it['s']}_",
                  body="> " + it["text"].replace("\n", "\n> "), answer="richtig" if it["ok"] else "falsch", options=["richtig", "falsch"],
                  note=it.get("fix") or None)
    elif kind == "write":
        q |= dict(tag=it["tag"], type="write", id=f"{kind}:{it['title']}", title=it["title"], prompt=f"Viết: **{it['title']}**", body=it["prompt"],
                  answer=it["sample"], checks=it["checks"], min_words=it["min_words"], note="Bài mẫu (không phải đáp án duy nhất): " + it["sample"])
    elif kind == "punct":
        toks = it["de"].split()
        mark = "." if toks[-1].endswith(".") else "?"
        q |= dict(tag="satzzeichen", type="choice", inline=True, id=f"{kind}:{it['de']}",
                  prompt=f"Câu này kết thúc bằng dấu nào? **{' '.join(toks)[:-1]}＿**  \n_{it['vi']}_",
                  answer=". (câu kể / mệnh lệnh)" if mark == "." else "? (câu hỏi)", options=[". (câu kể / mệnh lệnh)", "? (câu hỏi)"], note=f"Câu đầy đủ: {it['de']}")
    elif kind == "ending":
        toks = it["de"].split()
        b = _bare(toks[it["idx"]])
        shown = toks[:it["idx"]] + [toks[it["idx"]].replace(b, it["stem"] + "＿＿", 1)] + toks[it["idx"] + 1:]
        q |= dict(tag=it["tag"], type="text", id=f"{kind}:{it['de']}", answer=[it["ending"], b], note=f"Đáp án: -{it['ending']} (gõ '{it['ending']}' hoặc cả từ '{b}'). Câu đầy đủ: {it['de']}",  # chấp nhận cả từ đầy đủ
                  prompt=f"Điền đuôi động từ: **{' '.join(shown)}**  \n_{it['vi']}_")
    elif kind == "letters":
        masked = re.sub("[aeiouäöüAEIOUÄÖÜ]", "＿", it["de"]).upper()  # không dùng * vì Markdown hiểu là in đậm
        ans = f"{it['art']} {it['de']}, die {it['pl']}"
        q |= dict(tag="plural", type="text", id=f"{kind}:{it['de']}", answer=[ans],
                  prompt=f"Điền nguyên âm còn thiếu, viết mạo từ + từ + số nhiều (dạng: der Tisch, die Tische): **{masked}**  \n_{it['vi']}_")
    elif kind == "word_chain":
        ws = rng.sample(it["words"], len(it["words"]))
        q |= dict(tag="vocab", type="words", id=f"{kind}:{it['key']}", answer=it["words"],
                  prompt=f"Wortschlange: tách thành {len(ws)} từ thuộc chủ đề **{ODD_VI[it['topic']]}** (gõ các từ cách nhau bằng khoảng trắng): **{''.join(ws).upper()}**")
    elif kind == "word_search":
        grid = _word_grid(it["words"], rng)
        q |= dict(tag="vocab", type="words", id=f"{kind}:{it['key']}", answer=it["words"], body="```\n" + "\n".join(" ".join(r) for r in grid) + "\n```",
                  prompt=f"Wortsuche: tìm {len(it['words'])} từ thuộc chủ đề **{ODD_VI[it['topic']]}** (nằm ngang → hoặc dọc ↓; gõ các từ cách nhau bằng khoảng trắng)")
    elif kind == "anagram":
        w = it["de"].upper()
        mix = w
        for _ in range(20):
            mix = "".join(rng.sample(w, len(w)))
            if mix != w:
                break
        q |= dict(tag="vocab", type="text", id=f"{kind}:{it['de']}", answer=it["full"],
                  prompt=f"Xếp lại chữ cái, viết mạo từ + từ: **{mix}**  \n_{it['vi']}_")
    elif kind == "preis":
        e, c = divmod(it["n"], 100)
        q |= dict(tag="zahlen", type="text", id=f"{kind}:{it['n']}", prompt=f"Đọc giá bằng chữ: **{e},{c:02d} €**", answer=price_words(it["n"]))
    elif kind == "hoeren":
        q |= dict(tag="hoeren", type="text", id=f"{kind}:{it['say']}", say=it["say"], answer=[it["answer"]], digits=it.get("digits", False), vi=it.get("vi"),
                  prompt=f"🔊 Bấm nghe rồi gõ {it['ask']}", note=f"Đã đọc: {it['say']}")
    else:
        raise KeyError(kind)
    return q


def _gap_body(g: dict, blank: set) -> str:
    """Đoạn văn hộp từ: chỗ trống đánh số (ô cần làm), ô đã đúng hiện sẵn đáp án in đậm."""
    n = len(g["parts"]) - 1
    return "".join(x + ((f"**({i + 1})** ＿＿＿" if i in blank else f"**{g['answers'][i]}**") if i < n else "") for i, x in enumerate(g["parts"]))


def _pick_parts(lst: list, kind: str, base: str, rng, hist: dict | None, k=6) -> list[int]:
    """Tối đa k ô mỗi câu; ô (từ/cặp) từng sai nhiều được chọn nhiều hơn. Xếp nhóm cần ≥2 nhóm khác nhau."""
    idx = list(range(len(lst)))
    if len(idx) <= k:
        return idx
    for _ in range(30):
        pick = sorted(sorted(idx, key=lambda j: rng.random() ** (1 / (0.15 + (hist or {}).get(f"{base}#{j}", 0.5))), reverse=True)[:k])
        if kind != "sort" or len({lst[j][1] for j in pick}) > 1:
            return pick
    return idx[:k]


def part_attempts(q: dict, given: list) -> list[tuple[dict, bool, str]]:
    """Bài nhiều ô (nối cột, xếp nhóm, hộp từ, bảng chia) -> mỗi ô là một lần thử riêng (id kind:key#ô) để biết đúng ô/nhóm nào sai.
    Ô có sẵn đáp án (bảng chia) không tính."""
    rows = []
    for k, g in enumerate(given):
        if q["type"] == "table" and k in q["prefill"]:
            continue
        a = q["answer"][k]
        ok = normalize(g or "") == normalize(a) if q["type"] == "table" else g == a
        sub = dict(id=f"{q['id']}#{q['part_idx'][k]}", tag=q["tag"], kind=q["kind"], lektion=q["lektion"], topic=q["topic"],
                   prompt=q["part_prompts"][k], type="text", answer=a)
        rows.append((sub, ok, g))
    return rows


def retry_question(q: dict, picks=None, rng=random) -> dict:
    """Câu làm sai -> câu hỏi lại. Bài nhiều ô chỉ hỏi lại các ô sai: hộp từ/bảng chia hiện sẵn đáp án các ô đã đúng,
    nối cột/xếp nhóm giữ ô sai kèm thêm tối đa 2 ô đúng làm ngữ cảnh."""
    r = {**q, "retry": True}
    if not picks or q["type"] not in ("match", "table") or (q["type"] == "match" and not q.get("single")):
        return r
    if q["type"] == "table":
        right = {k for k, g in enumerate(picks) if normalize(g or "") == normalize(q["answer"][k])}
        return {**r, "prefill": sorted(set(q["prefill"]) | right)}
    wrong = [k for k, g in enumerate(picks) if g != q["answer"][k]]
    keep = list(wrong)
    if q["kind"] != "wortkasten":
        ok = [k for k in range(len(picks)) if k not in wrong]
        keep += rng.sample(ok, min(max(0, 3 - len(wrong)), len(ok)))
    keep.sort()
    ans = [q["answer"][k] for k in keep]
    r |= dict(pairs=[q["pairs"][k] for k in keep], answer=ans, part_idx=[q["part_idx"][k] for k in keep],
              part_prompts=[q["part_prompts"][k] for k in keep], prompt=q["prompt"] + "  \n_(chỉ các phần bạn làm sai)_")
    if q["kind"] == "pairs":
        r["options"] = rng.sample(list(dict.fromkeys(ans)), len(set(ans)))
    if q["kind"] == "wortkasten":
        r["body"] = _gap_body(q["gaps"], {q["part_idx"][k] for k in wrong})
    return r


def part_hist(df: pd.DataFrame) -> dict:
    """{id ô: tỉ lệ sai làm mượt trên RECENT lần gần nhất} cho các ô của bài nhiều ô."""
    if df.empty:
        return {}
    p = df[df["item_id"].str.contains("#", regex=False)]
    if p.empty:
        return {}
    p = p.sort_values("ts").groupby("item_id").tail(RECENT)
    g = p.groupby("item_id")["correct"].agg(n="size", w=lambda x: int((1 - x).sum()))
    return {k: _err(r.w, r.n) for k, r in g.iterrows()}


def _base_ids(s: pd.Series) -> pd.Series:
    """item_id -> khóa câu: verb: gộp mọi ngôi; bài nhiều ô gộp mọi ô (#ô) để tỉ lệ sai của câu = tỉ lệ ô sai."""
    s = s.where(~s.str.startswith("verb:"), s.str.rsplit(":", n=1).str[0] + ":")
    return s.where(~s.str.match(r"^(pairs|sort|wortkasten|conj_table|write):"), s.str.rsplit("#", n=1).str[0])


_FIXED_TAG = {"spot_sentence": "wortstellung", "find_error": "fehlersuche", "cloze_type": "satz_luecke", "odd_one": "vocab", "vocab_match": "vocab", "vocab_de_vi": "vocab", "vocab_vi_de": "vocab", "artikel": "artikel_gender", "plural": "plural", "translate": "translate",
              "num_to_word": "zahlen", "word_to_num": "zahlen", "punct": "satzzeichen", "letters": "plural", "word_chain": "vocab", "word_search": "vocab",
              "anagram": "vocab", "preis": "zahlen", "hoeren": "hoeren"}


def pron_hint(vi: str) -> str:
    """Tiếng Việt 'bạn' có thể là du/ihr/Sie: gợi ý đại từ để câu dịch có đáp án duy nhất."""
    v = vi.casefold()
    return " (Sie)" if "ngài" in v else " (ihr)" if "các bạn" in v else " (du)" if "bạn" in v else ""


def tag_of(kind: str, it: dict) -> str:
    """Tag của câu hỏi (khớp make_question) mà không cần dựng câu hỏi."""
    return _FIXED_TAG.get(kind) or it["tag"]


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


def _err(w, n) -> float:
    """Tỉ lệ sai làm mượt (Laplace): chưa có dữ liệu = 0.5 (khám phá), đúng liên tục -> ~0."""
    return (w + 1) / (n + 2)


def pick(pool: list[tuple[str, dict, str]], df: pd.DataFrame, n: int, weak=False, rng=random) -> list[tuple[str, dict]]:
    """pool: [(kind, item, tag)]. Ba tầng, không chia đều theo dạng bài:
    1) tag: w = (0.05 + err² | 0.12 nếu dưới MIN_N lần thử) + 0.3 × tỉ lệ câu CHƯA từng làm × (1 + log10(số câu chưa làm))  -> tag yếu và tag còn nhiều nội dung chưa kiểm tra lên trước;
    2) chủ đề (topic) trong tag: w = 0.3 + err_topic + 0.7 × tỉ lệ chưa làm trong topic (chưa từng làm: err = 0.5)  -> chủ đề chưa kiểm tra/yếu lên trước, không phụ thuộc kích thước topic;
    3) câu: (0.15 + err_câu) × (0.5 + err_dạng_trong_tag), câu từng sai/chưa gặp lên trước.
    err = Laplace (w+1)/(n+2) trên RECENT lần gần nhất. Không lặp câu trong một lượt. weak=False hoặc chưa có lịch sử: đồng đều giữa các tag."""
    by_tag = {}
    for kind, it, tag in pool:
        by_tag.setdefault(tag, {}).setdefault(it.get("topic", ""), []).append((kind, it))
    use = weak and not df.empty
    seen = set()
    if not df.empty:  # câu chưa từng làm luôn được đưa lên trước, cả khi weak=False
        seen = set(_base_ids(df["item_id"]))
    if use:
        d = df.sort_values("ts").assign(kind=lambda x: x["item_id"].str.split(":").str[0])  # id luôn bắt đầu bằng kind
        if "topic" not in d:
            d["topic"] = ""
        agg = lambda g: pd.Series({"n": len(g), "w": int((1 - g["correct"]).sum())})
        rec = lambda cols: {k: _err(r.w, r.n) for k, r in d.groupby(cols).tail(RECENT).groupby(cols).apply(agg).iterrows()}
        t_n = {t: r.n for t, r in d.groupby("tag").tail(RECENT).groupby("tag").apply(agg).iterrows()}
        t_err, k_err, tp_err = rec("tag"), rec(["tag", "kind"]), rec(["tag", "topic"])
        ids = _base_ids(d["item_id"])
        i_err = {k: _err(r.w, r.n) for k, r in d.assign(k=ids).groupby("k").apply(agg).iterrows()}
        n_unseen = lambda c: sum(_item_key(k, it) not in i_err for k, it in c)
        unseen = lambda c: n_unseen(c) / len(c)
        cover = lambda c: 0.3 * unseen(c) * (1 + math.log10(1 + n_unseen(c)))  # kho chưa kiểm tra càng lớn (vd. từ vựng) càng được cộng nhiều, tăng chậm theo log
    chosen = []
    while len(chosen) < n and by_tag:
        tags = list(by_tag)
        if use:
            tw = [(0.12 if t_n.get(t, 0) < MIN_N else 0.05 + t_err[t] ** 2) + cover([x for c in by_tag[t].values() for x in c]) for t in tags]
        else:
            tw = None
        tag = rng.choices(tags, weights=tw)[0]
        topics = list(by_tag[tag])
        top_w = [0.3 + tp_err.get((tag, tp), 0.5) + 0.7 * unseen(by_tag[tag][tp]) if use else 1 for tp in topics]
        topic = rng.choices(topics, weights=top_w)[0]
        cand = by_tag[tag][topic]
        w = [(0.15 + i_err.get(_item_key(k, it), 0.5)) * (0.5 + k_err.get((tag, k), 0.5)) if use else 1 for k, it in cand]
        w = [x * 3 if _item_key(k, it) not in seen else x for x, (k, it) in zip(w, cand)] if use else w  # chưa từng làm: ×3
        chosen.append(cand.pop(rng.choices(range(len(cand)), weights=w)[0]))
        if not cand:
            del by_tag[tag][topic]
            if not by_tag[tag]:
                del by_tag[tag]
    return sorted(chosen, key=lambda x: _item_key(*x) in seen)  # sort ổn định: chưa làm (False) lên trước


# ---------- số đếm: tập trung vào số/thành phần hay sai ----------
NUM_PARTS = ["zehn", "zwölf", "elf", "sechzehn", "siebzehn", "sechzig", "siebzig", "dreißig", "zig", "sechs", "sieben", "acht",
             "einund", "hundert", "tausend"]  # thành phần dễ sai khi viết/nghe; ponytail: khớp chuỗi con, chưa phân biệt vị trí


def _num_rows(df: pd.DataFrame):
    """(n, đúng?) của các lần thử dạng số đếm sinh động (num_to_word / word_to_num); bỏ mcq/qa cùng tag zahlen."""
    for iid, ok in zip(df["item_id"], df["correct"]):
        if iid.startswith(("num_to_word:", "word_to_num:")):
            yield int(iid.split(":")[1]), ok


def num_parts(n: int) -> list[str]:
    w = number_to_german(n)
    return [p for p in NUM_PARTS if p in w]


def num_part_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mỗi thành phần: attempts, wrong, err (%). Một lần sai tính cho mọi thành phần có trong số đó (nhiễu lúc ít dữ liệu)."""
    st = {}
    for n, ok in _num_rows(df):
        for p in num_parts(n):
            a = st.setdefault(p, [0, 0])
            a[0] += 1
            a[1] += int(not ok)
    t = pd.DataFrame([dict(part=p, attempts=a, wrong=w, err=round(w / a * 100)) for p, (a, w) in st.items()], columns=["part", "attempts", "wrong", "err"])
    return t.sort_values(["err", "attempts"], ascending=False).reset_index(drop=True)


def weighted_numbers(df: pd.DataFrame, max_n: int, k=60, rng=random) -> list[dict]:
    """Chọn k số trong 0..max_n: 4 nhóm cỡ (<20, <100, <1000, còn lại) có khối lượng bằng nhau; trong nhóm, số có thành phần hay sai
    và số từng sai được ưu tiên. Chưa có lịch sử thì ngẫu nhiên đều trong nhóm."""
    part, item = {}, {}
    for n, ok in _num_rows(df):
        for p in num_parts(n):
            a = part.setdefault(p, [0, 0]); a[0] += 1; a[1] += int(not ok)
        a = item.setdefault(n, [0, 0]); a[0] += 1; a[1] += int(not ok)
    edges = [e for e in (0, 20, 100, 1000) if e <= max_n] + [max_n + 1]
    grp = {n: next(i for i in range(len(edges) - 1) if n < edges[i + 1]) for n in range(max_n + 1)}
    size = collections.Counter(grp.values())
    keys = {}
    for n in range(max_n + 1):
        ps = num_parts(n)
        pe = sum(_err(part.get(p, [0, 0])[1], part.get(p, [0, 0])[0]) for p in ps) / len(ps) if ps else 0.5
        w_, n_ = item.get(n, [0, 0])[1], item.get(n, [0, 0])[0]
        w = (0.1 + pe + (_err(w_, n_) if w_ else 0.0)) / size[grp[n]]
        keys[n] = rng.random() ** (1 / w)
    top = sorted(keys, key=keys.get, reverse=True)[:k]
    return [{"n": n, "lektion": 1, "topic": "zahlen"} for n in top]


def _item_key(kind: str, it: dict) -> str:
    """Tiền tố id tương ứng make_question (verb: bỏ đại từ nên khớp mọi ngôi)."""
    if kind in ("vocab_de_vi", "vocab_vi_de", "vocab_match"):
        return f"{kind}:{it['full']}"
    if kind in ("artikel", "plural"):
        return f"{kind}:{it['de']}"
    if kind == "verb":
        return f"verb:{it['inf']}:"
    if kind == "mcq":
        return f"mcq:{it['q']}"
    if kind == "cloze":
        return f"cloze:{it['text']}"
    if kind in ("order", "translate", "spot_sentence", "find_error", "cloze_type"):
        return f"{kind}:{it['de']}"
    if kind == "odd_one":
        return f"odd_one:{it['full']}"
    if kind == "conj_table":
        return f"conj_table:{it['inf']}"
    if kind in ("pairs", "wortkasten", "dialog_order"):
        return f"{kind}:{it['title']}"
    if kind in ("sort", "word_chain", "word_search"):
        return f"{kind}:{it.get('key', it.get('title'))}"
    if kind == "read_tf":
        return f"read_tf:{it['title']}:{it['s']}"
    if kind == "write":
        return f"write:{it['title']}"
    if kind == "hoeren":
        return f"hoeren:{it['say']}"
    if kind in ("ending", "punct", "letters", "anagram"):
        return f"{kind}:{it['de']}"
    if kind == "qa":
        return f"qa:{it['prompt']}"
    return f"{kind}:{it['n']}"
