"""Sinh game/data.js từ content/l01_*.yaml. Chạy lại sau khi sửa YAML: python game/build_data.py"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import PRONOUNS, number_to_german  # noqa: E402

import yaml  # noqa: E402

LEKTION = "l01"
OUT = Path(__file__).parent / "game" / "data.js"
# địa điểm theo tag; từ vựng/mạo từ/số nhiều -> schule
PLACE = {
    "konj_regular": "buero", "konj_s_stem": "buero", "konj_stem_change": "buero", "konj_sein_haben": "buero", "modalverb": "buero",
    "begruessung": "cafe", "dialog": "cafe", "pronomen": "cafe", "translate": "cafe",
    "fragewort": "bahnhof", "wortstellung": "bahnhof", "praeposition": "bahnhof", "zahlen": "bahnhof",
    "buchstabieren": "amt", "schreiben": "amt",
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
    for w in d.get("writes", []):
        add("schreiben", f"{w['title']}\n{w['prompt']}", w["sample"], checks=w["checks"])
    return list(items.values())


if __name__ == "__main__":
    files = sorted((ROOT / "content").glob(f"{LEKTION}_*.yaml"))
    assert files, f"không thấy content/{LEKTION}_*.yaml"
    items = build(yaml.safe_load(files[0].read_text(encoding="utf-8")))
    places = {"schule", "buero", "cafe", "bahnhof", "amt"}
    assert places == {i["place"] for i in items}, "có địa điểm không có câu nào"
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("const ITEMS=" + json.dumps(items, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"{len(items)} câu -> {OUT}")
