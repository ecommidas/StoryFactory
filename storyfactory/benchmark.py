from __future__ import annotations

import json
import re
import time

from storyfactory.providers import generate

WEIGHTS = {
    "Narrative voice": 20, "Sentence structure": 15, "Vocabulary": 15,
    "Dialogue": 15, "Description": 10, "Pacing": 10,
    "Audio readability": 10, "Anti-patterns": 5,
}

def _prompt_for_story(premise, genre, style, outline=None, chapter_number=1):
    if outline:
        chapter = next((c for c in outline["chapters"] if int(c["number"]) == int(chapter_number)), outline["chapters"][0])
        return f"""Viết một chương truyện tiếng Việt theo Global Style Bible.
GLOBAL STYLE BIBLE:
{style}
THỂ LOẠI: {genre}
PREMISE: {premise}
OUTLINE CHUNG (giữ nguyên, không thay đổi canon):
{json.dumps(outline, ensure_ascii=False, indent=2)}
CHƯƠNG:
{json.dumps(chapter, ensure_ascii=False, indent=2)}
Viết khoảng 900-1200 từ, có cảnh cụ thể, hành động, hội thoại tự nhiên, nhân quả rõ,
giữ tính cách nhân vật và kết thúc theo turning point. Chỉ trả truyện."""
    return f"""Sáng tác truyện tiếng Việt nguyên bản theo Global Style Bible.
GLOBAL STYLE BIBLE:
{style}
THỂ LOẠI: {genre}
PREMISE: {premise}
Tự xây dựng cốt truyện, nhân vật và viết chương mở đầu hoàn chỉnh khoảng 900-1200 từ.
Không sao chép tác phẩm có sẵn. Chỉ trả truyện."""

def run_benchmark(models, mode, premise, genre, style, api_keys, chapter_number=1, evaluator=None):
    if len(models) != 3:
        raise ValueError("Benchmark mặc định cần đúng 3 model.")
    started = time.time()
    common_outline = None
    if mode == "same_outline":
        # Outline generated once by the first configured model, then shared verbatim.
        first = models[0]
        outline_prompt = f"""Trả về JSON outline truyện tiếng Việt gồm title, logline, synopsis, characters và chapters.
Tạo 6 chương; mỗi chương có number, title, summary, turning_point.
Premise: {premise}
Thể loại: {genre}
Global Style Bible: {style}
Chỉ tạo tác phẩm nguyên bản. Chỉ trả JSON hợp lệ."""
        raw = generate(first["provider"], first["model"], outline_prompt,
                       api_keys.get(first["provider"], ""), max_tokens=5000)
        try:
            common_outline = json.loads(raw)
        except json.JSONDecodeError:
            common_outline = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
        if not common_outline.get("chapters"):
            raise RuntimeError("Model tạo outline chung không hợp lệ.")
    results = []
    for item in models:
        t0 = time.time()
        try:
            model_outline = common_outline
            if mode == "independent":
                outline_prompt = f"""Tạo outline truyện tiếng Việt nguyên bản dạng JSON hợp lệ.
Các trường: title, logline, synopsis, characters, chapters.
Tạo 6 chương; mỗi chương có number, title, summary, turning_point.
Premise: {premise}
Thể loại: {genre}
Global Style Bible: {style}
Chỉ trả JSON, không thêm markdown."""
                raw_outline = generate(item["provider"], item["model"], outline_prompt,
                    api_keys.get(item["provider"], ""), max_tokens=5000)
                try:
                    model_outline = json.loads(raw_outline)
                except json.JSONDecodeError:
                    model_outline = json.loads(raw_outline[raw_outline.find("{"):raw_outline.rfind("}") + 1])
                if not model_outline.get("chapters"):
                    raise RuntimeError("Model không tạo được outline hợp lệ.")
            prompt = _prompt_for_story(premise, genre, style, model_outline, chapter_number) if model_outline else _prompt_for_story(premise, genre, style)
            text = generate(item["provider"], item["model"], prompt,
                            api_keys.get(item["provider"], ""), max_tokens=7000)
            results.append({**item, "status": "success", "content": text,
                            "outline": model_outline if mode == "independent" else None,
                            "seconds": round(time.time()-t0, 2), "error": ""})
        except Exception as exc:
            results.append({**item, "status": "error", "content": "",
                            "seconds": round(time.time()-t0, 2), "error": str(exc)})
    for result in results:
        if result["status"] == "success":
            result["metrics"] = score_story(result["content"], style)
    evaluation = ""
    if evaluator and len([r for r in results if r["status"] == "success"]) >= 2:
        anonymous = [{"id": f"Story {i+1}", "content": r["content"][:14000]}
                     for i, r in enumerate([x for x in results if x["status"] == "success"])]
        try:
            evaluation = generate(evaluator["provider"], evaluator["model"],
                compare_prompt(anonymous, style), api_keys.get(evaluator["provider"], ""),
                temperature=0.2, max_tokens=4500)
        except Exception as exc:
            evaluation = f"AI Judge chưa chạy được: {exc}"
    return {"mode": mode, "outline": common_outline, "results": results,
            "evaluation": evaluation, "evaluator": evaluator,
            "seconds": round(time.time()-started, 2)}

def score_story(content, style_bible=""):
    words = re.findall(r"\b[\wÀ-ỹ]+\b", content, flags=re.UNICODE)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", content) if s.strip()]
    dialogue = len(re.findall(r'["“「][^"”」]{2,}["”」]', content))
    paragraphs = [p for p in content.splitlines() if p.strip()]
    avg_sentence = sum(len(s.split()) for s in sentences) / max(1, len(sentences))
    repeated = sum(content.lower().count(term) for term in ["bỗng nhiên", "đột nhiên", "lúc này", "tuy nhiên"])
    raw = {
        "Narrative voice": 78,
        "Sentence structure": max(45, min(98, int(95 - abs(avg_sentence-18)*1.5))),
        "Vocabulary": max(50, min(95, 65 + min(len(set(w.lower() for w in words))/max(1,len(words))*100, 30))),
        "Dialogue": max(45, min(98, 55 + dialogue*2)),
        "Description": max(50, min(95, 60 + len(paragraphs)//3)),
        "Pacing": max(45, min(95, 80 - max(0, avg_sentence-28))),
        "Audio readability": max(45, min(98, int(95 - max(0,avg_sentence-22)*2 - max(0,8-avg_sentence)*2))),
        "Anti-patterns": max(40, min(98, 95 - repeated*5)),
    }
    total = round(sum(raw[k]*v for k,v in WEIGHTS.items())/100)
    return {"total": total, "criteria": raw, "word_count": len(words),
            "sentence_count": len(sentences), "dialogue_markers": dialogue,
            "notes": ["Điểm sơ bộ dựa trên heuristic; cần AI judge và người dùng hiệu chỉnh trước khi coi là đánh giá chất lượng."]}

def compare_prompt(stories, style_bible):
    return f"""Bạn là giám khảo biên tập độc lập. Đánh giá các bản truyện bằng tiếng Việt theo
Global Style Bible, so sánh công bằng, không thiên vị tên model. Chấm từng bản 0-100
về giọng kể, cấu trúc câu, từ vựng, hội thoại, miêu tả, nhịp truyện, khả năng đọc audio,
nhất quán nhân vật/cốt truyện và độ nguyên bản. Nêu ưu nhược điểm, dẫn chứng ngắn
từ nội dung, xếp hạng và khuyến nghị. Không xem điểm heuristic là sự thật tuyệt đối.
STYLE:
{style_bible}
CÁC BẢN:
{json.dumps(stories, ensure_ascii=False)[:50000]}
"""
