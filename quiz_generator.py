"""Employee Quiz Builder (Option C): topic in -> validated multiple-choice quiz out.

Usage (from the repo root):
  python quiz_builder/quiz_generator.py "Top skills of a property agent in 2025" --n 5
"""
import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from llm import chat  # noqa: E402

SYSTEM_PROMPT = """You are an instructional designer for 99 Group, a property-technology company (Rumah123, 99.co).
Create short multiple-choice quizzes that test employees on property-industry knowledge.

Rules:
- Return ONLY valid JSON, with no markdown fences and no commentary.
- Schema: {"topic": str, "questions": [{"q": str, "options": [str, str, str, str], "answer_index": int, "explanation": str}]}
- Exactly the requested number of questions, exactly 4 options each, exactly one correct answer (answer_index is 0-3).
- Base questions on widely accepted industry knowledge. If a fact depends on current market data (prices, interest rates),
  ask a conceptual question instead and do not state specific numbers.
- Mix easy and medium difficulty. Plain, professional English. Each explanation is one or two sentences."""


def build_user_prompt(topic, n):
    return f"Topic: {topic}\nNumber of questions: {n}\nReturn the JSON now."


def parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)


def validate(quiz, n):
    errors = []
    questions = quiz.get("questions", []) if isinstance(quiz, dict) else []
    if len(questions) != n:
        errors.append(f"expected {n} questions, got {len(questions)}")
    for i, q in enumerate(questions, 1):
        if not isinstance(q, dict):
            errors.append(f"q{i}: not an object")
            continue
        if len(q.get("options", [])) != 4:
            errors.append(f"q{i}: needs exactly 4 options")
        idx = q.get("answer_index")
        if not isinstance(idx, int) or not 0 <= idx <= 3:
            errors.append(f"q{i}: answer_index must be an integer 0-3")
        if not q.get("explanation"):
            errors.append(f"q{i}: missing explanation")
    return errors


def generate(topic, n=5, retries=2):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(topic, n)},
    ]
    errors = []
    for _ in range(retries + 1):
        raw = chat(messages, json_mode=True)
        try:
            quiz = parse_json(raw)
            errors = validate(quiz, n)
        except json.JSONDecodeError as e:
            quiz, errors = None, [f"invalid JSON: {e}"]
        if not errors:
            return quiz
        # feed the validation errors back so the model can self-correct
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "Fix these problems and return only the corrected JSON: " + "; ".join(errors)},
        ]
    raise RuntimeError(f"Could not get a valid quiz after retries: {errors}")


def to_markdown(quiz):
    lines = [f"# Quiz: {quiz.get('topic', '')}", ""]
    for i, q in enumerate(quiz["questions"], 1):
        lines.append(f"**{i}. {q['q']}**")
        for j, opt in enumerate(q["options"]):
            lines.append(f"- {'ABCD'[j]}. {opt}")
        lines.append(f"\n*Answer: {'ABCD'[q['answer_index']]}. {q['explanation']}*\n")
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("topic")
    p.add_argument("--n", type=int, default=5)
    args = p.parse_args()

    quiz = generate(args.topic, args.n)
    slug = re.sub(r"[^a-z0-9]+", "-", args.topic.lower()).strip("-")[:40]
    out = pathlib.Path(__file__).parent / "samples"
    out.mkdir(exist_ok=True)
    (out / f"{slug}.json").write_text(json.dumps(quiz, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / f"{slug}.md").write_text(to_markdown(quiz), encoding="utf-8")
    print(to_markdown(quiz))
