"""Sinh game/data.js từ content/l01..l04_*.yaml. Chạy lại sau khi sửa YAML: python game/build_data.py"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import PRONOUNS, load, make_question, number_to_german  # noqa: E402

import yaml  # noqa: E402

LEKTIONS = ("l01", "l02", "l03", "l04")
OUT = Path(__file__).parent / "game" / "data.js"
# địa điểm theo tag; từ vựng/mạo từ/số nhiều -> schule
PLACE = {
    "konj_regular": "buero", "konj_s_stem": "buero", "konj_stem_change": "buero", "konj_sein_haben": "buero", "modalverb": "buero",
    "begruessung": "cafe", "dialog": "cafe", "pronomen": "cafe", "translate": "cafe",
    "fragewort": "bahnhof", "wortstellung": "bahnhof", "praeposition": "bahnhof", "zahlen": "bahnhof",
    "buchstabieren": "amt", "schreiben": "amt", "lesen": "amt", "formular": "amt",
    "konj_t_d_stem": "buero", "trennbar": "buero", "funktion": "cafe", "imperativ": "bahnhof", "richtung": "bahnhof", "masse": "bahnhof",
}


def build(d: dict) -> list[dict]:
    rng = random.Random(1)
    items: dict[str, dict] = {}

    def add(tag, prompt, answer, pool=(), say=None, place=None, **extra):
        answer = [str(a) for a in (answer if isinstance(answer, list) else [answer])]
        opts = [o for o in dict.fromkeys(str(p) for p in pool) if o not in answer]
        iid = f"{tag}|{prompt}|{answer[0]}"
        items[iid] = {"id": iid, "tag": tag, "place": place or PLACE.get(tag, "schule"), "prompt": prompt,
                      "answer": answer, "options": rng.sample(opts, min(3, len(opts))), "say": say, **extra}

    vocab = [v for v in d.get("vocab", []) if v["topic"] != "zahl"]
    for v in vocab:
        same = [w["de"] for w in vocab if w["topic"] == v["topic"]]
        add("vocab", f"Tiếng Đức: “{v['vi']}”", v["de"], same, say=v["de"])
        if v.get("art"):
            add("artikel_gender", f"___ {v['de']} ({v['vi']})", v["art"], ["der", "die", "das"], say=f"{v['art']} {v['de']}")
        if v.get("pl"):
            de = v["de"]
            add("plural", f"Số nhiều: {v['art']} {de} → die ___", v["pl"],
                [de + s for s in ("e", "en", "n", "s", "er", "")], say=f"die {v['pl']}")
    for vb in d.get("verbs", []):
        for i, (pron, form) in enumerate(zip(PRONOUNS, vb["forms"])):
            add(vb["tag"], f"{pron} ___ ({vb['inf']}: {vb['vi']})", form, vb["forms"], say=f"{pron.split('/')[0]} {form}")
    for m in d.get("mcq", []):
        full = m["q"].replace("___", str(m["answer"])) if "___" in m["q"] else str(m["answer"])
        add(m["tag"], m["q"], m["answer"], m["options"], say=full if "___" in m["q"] and ";" not in str(m["answer"]) else None)
    for c in d.get("cloze", []):
        add(c["tag"], c["text"], c["answer"], c["bank"], say=c["text"].replace("___", str(c["answer"])))
    sents = d.get("sentences", [])
    for s in sents:
        add("translate", f"Nói bằng tiếng Đức: “{s['vi']}”", s["de"], [x["de"] for x in sents], say=s["de"])
    qa = d.get("qa", [])
    for q in qa:
        add(q["tag"], q["prompt"].replace("**", ""), q["answer"], [x["answer"][0] for x in qa if x["tag"] == q["tag"]])
    for p in d.get("pairs", []):
        for left, right in p["items"]:
            add(p["tag"], f"{p['title'].split(' (')[0]}\n{left}", right, [r for _, r in p["items"]], say=right)
    for dlg in d.get("dialogs", []):
        add("dialog", f"Xếp đúng thứ tự hội thoại: {dlg['title'].split(' (')[0]}", " | ".join(dlg["lines"]), place="cafe",
            say=" ".join(dlg["lines"]), lines=dlg["lines"])
    for n in range(101):
        word = number_to_german(n)
        add("zahlen", "🔊 Nghe và ghi số (chữ số)", str(n), [str(x) for x in rng.sample(range(101), 4)], say=word, listen=True)
    for s_ in d.get("sorts", []):
        for left, cat in s_["items"].items():
            add(s_["tag"], f"{s_['title'].split(' (')[0]}\n{left}", cat, s_["cats"], fixed=True)
    for t in d.get("texts", []):  # mỗi chỗ trống một câu, các chỗ khác điền sẵn
        parts = t["text"].replace("  ", "\n").split("___")
        for j, a in enumerate(t["answers"]):
            full = "".join(x + ("" if i == len(t["answers"]) else "___" if i == j else str(t["answers"][i])) for i, x in enumerate(parts))
            line = next(ln for ln in full.split("\n") if "___" in ln)
            add(t["tag"], f"{t['title'].split(' (')[0]}\n{line}", a, t["bank"], say=line.replace("___", str(a)))
    for r in d.get("reads", []):
        for st in r["statements"]:
            add(r["tag"], f"{r['text']}\n\nRichtig oder falsch? {st['s']}", "richtig" if st["ok"] else "falsch", ["richtig", "falsch"], fixed=True)
    for w in d.get("writes", []):
        add("schreiben", f"{w['title']}\n{w['prompt']}", w["sample"], checks=w["checks"])
    return list(items.values())


def generated() -> list[dict]:
    """Dạng sinh tự động lấy từ core: Buchstabensalat, giá tiền, nghe chép."""
    content, rng, out = load(), random.Random(2), []
    for kind in ("anagram", "preis", "hoeren"):
        for it in content["items"][kind]:
            q = make_question(kind, it, content, rng=rng)
            if kind == "hoeren" and it["topic"] == "satz":
                continue  # gõ cả câu sau khi nghe quá khó trong game
            answer = q["answer"] if isinstance(q["answer"], list) else [q["answer"]]
            place = {"anagram": "schule", "preis": "bahnhof"}.get(kind) or ("amt" if it["topic"] == "buchstabieren" else "bahnhof")
            prompt = q["prompt"].replace("**", "").replace("_", "").replace("  \n", "\n")
            out.append({"id": f"{q['id']}", "tag": q["tag"], "place": place, "prompt": prompt, "answer": answer, "options": [],
                        "say": q.get("say") or answer[0], "typed": True, **({"listen": True} if kind == "hoeren" else {})})
    return out


if __name__ == "__main__":
    files = [f for lek in LEKTIONS for f in sorted((ROOT / "content").glob(f"{lek}_*.yaml"))]
    assert len(files) == len(LEKTIONS), "thiếu file content/l0N_*.yaml"
    merged: dict[str, list] = {}
    for f in files:
        for key, val in yaml.safe_load(f.read_text(encoding="utf-8")).items():
            if isinstance(val, list):
                merged.setdefault(key, []).extend(val)
    merged["verbs"] = list({v["inf"]: v for v in merged["verbs"]}.values())
    items = build(merged) + generated()
    places = {"schule", "buero", "cafe", "bahnhof", "amt"}
    assert places == {i["place"] for i in items}, "có địa điểm không có câu nào"
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("const ITEMS=" + json.dumps(items, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"{len(items)} câu -> {OUT}")
