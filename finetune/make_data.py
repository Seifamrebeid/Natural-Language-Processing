"""Build synthetic training data for the question classifier (PEFT bonus).

    python -m finetune.make_data

Writes data/finetune/train.jsonl and valid.jsonl in the chat format mlx-lm
reads. Every example uses the same system prompt and question wrapper as the
running app, so the model is trained on exactly what the classify node sends.

The labeled test questions (data/sample_queries.json and data/evaluation/) are
never copied: any generated question that is close to one of them is dropped.
All questions are made up; none come from real applicants.
"""

import json
import random
import re
from difflib import SequenceMatcher
from pathlib import Path

from src.prompts import templates

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "finetune"
TEST_FILES = (ROOT / "data" / "sample_queries.json", ROOT / "data" / "evaluation" / "held_out.json")
TOO_CLOSE = 0.85  # difflib ratio at or above this counts as a copy of a test question
SEED = 7

PROGRAMS = [
    "Law", "Pharmacy", "Dentistry", "Medicine", "Physiotherapy", "Computer Science", "Information Systems",
    "Software Engineering", "Artificial Intelligence", "Cyber Security", "Mechanical Engineering",
    "Architecture", "Construction Engineering", "Marketing", "Accounting", "Finance", "Media",
    "Logistics", "Art and Design", "Maritime Transport", "Languages", "Business Information Systems",
]
CAMPUSES = ["Abu Qir", "Smart Village", "Heliopolis", "El Alamein", "Aswan", "South Valley", "Port Said"]
STUDENTS = ["an Egyptian student", "a student from another country", "a Sudanese student", "an Arab student"]
CERTS = ["Thanaweya Amma", "IGCSE", "the American diploma", "the Azhar certificate", "the STEM certificate",
         "the Nile certificate", "an equivalent certificate", "the French baccalaureate"]
PEOPLE = ["My son", "My daughter", "My friend", "My brother", "My sister", "My cousin"]
OPENERS = ["", "", "", "Hello, ", "Hi, ", "Please tell me, ", "Quick question: ", "I want to know: "]

# (documents expected, question templates). {p} program, {c} campus, {s} student, {cert} certificate, {n} score.
SIMPLE = [
    (["tuition_fees"], ["How much is {p} per semester?", "What is the tuition for {p} for {s}?",
                        "What does {p} cost in category B?", "Fees for {p} at {c}?", "Is there a lab fee for {p}?",
                        "How much are the tuition fees of {p} for category C?"]),
    (["programs"], ["Is {p} offered at {c}?", "Which programs can I study at {c}?", "Which branch teaches {p}?",
                    "How many years is the {p} program?"]),
    (["admission_requirements"], ["What is the minimum score for {p}?", "What papers are needed to apply for {p}?",
                                  "Do I need an English test for {p}?", "Is there an interview for {p}?",
                                  "What are the admission requirements of {p}?"]),
    (["certificates"], ["Do you accept {cert}?", "What grades does {cert} need?",
                        "Which subjects must I have in {cert} to study {p}?"]),
    (["fee_categories"], ["What score range is category A for {p}?", "Which category is {n}% for {p}?",
                          "What are the fee categories for {cert}?"]),
    (["discounts"], ["Is there a discount for athletes?", "What discount do top students get?",
                     "Is there a discount for children of staff?", "How big is the discount for siblings?",
                     "Do {p} students get any scholarship?"]),
    (["payment_and_refunds"], ["How can I pay the fees?", "What is the deadline to pay the deposit?",
                               "Can I get my money back if I cancel?", "How much is the deposit?",
                               "Can I pay by credit card?", "When is the early payment deadline?"]),
    (["transfers"], ["Can I transfer into {p} from another university?", "What GPA is needed to transfer to {p}?",
                     "What documents does a transfer student need?", "Can exchange students study at {c}?"]),
    (["international_programs"], ["Is there a dual degree in {p}?", "Which foreign universities partner in {p}?",
                                  "What is the extra cost of the dual degree in {p}?"]),
    (["campuses"], ["Where is the {c} campus?", "What colleges are at {c}?", "Do you have a branch in {c}?"]),
    (["about_aast"], ["When do applications open?", "Is AASTMT accredited?", "How do I contact admissions?"]),
    (["tuition_fees"], ["What does the student bus cost?", "How much are meals on campus at {c}?",
                        "What is the price of a dorm room at {c}?"]),
]
SCORED = [  # several facts: score -> category -> tuition, or fee plus discount or rule
    (["fee_categories", "tuition_fees"], [
        "I got {n}% in {cert}. How much is {p} per semester?",
        "With {n}% in {cert}, what will I pay for {p}?",
        "My score is {n}%. What fee category and tuition apply to {p} for {s}?",
        "{who} has {n}% in {cert}. What is the {p} fee for them each semester?",
        "For {n}% in {cert}, which category is {p} and how much is it at {c}?",
    ]),
    (["tuition_fees", "payment_and_refunds"], [
        "How much is {p} per semester and when must it be paid?",
        "What is the {p} tuition and what do I get back if I withdraw?",
    ]),
    (["admission_requirements", "tuition_fees"], [
        "What score do I need for {p} and what does it cost per semester?",
        "Compare the tuition of {p} at {c} with the minimum score needed there.",
    ]),
]
ESCALATION = {
    "complaint": [
        "I am unhappy with how your staff spoke to me.", "Nobody answers the phone and I am angry.",
        "I want to file a complaint about the {c} admissions desk.", "The service at {c} was terrible.",
        "You charged me twice and no one cares.", "This is unacceptable, my application to {p} was ignored.",
        "I waited {n} days for a reply and got nothing.", "The employee at {c} was very rude to my family.",
        "I am disappointed with the way my {p} file was handled.", "Your website lost my documents, I am furious.",
    ],
    "exception_request": [
        "Can I pay the {p} fees two weeks late?", "Please let me skip the entrance test for {p}.",
        "Could you reduce the tuition for me because of my family situation?",
        "I am {n}% but the minimum is higher. Can you still let me in?",
        "Can the deposit be refunded to me even after the deadline?", "Would you accept my papers after the closing date?",
        "Can you make an exception and register me for {p} now?", "Is it possible to delay my payment until next month?",
        "Please remove the late fee, I was in hospital.", "Can I have the discount although I do not qualify?",
    ],
    "individual_eligibility": [
        "Will I get into {p} with {n}%?", "{who} has {n}%. Will they be accepted in {p}?",
        "What are my chances of being admitted to {p}?", "Am I sure of a place in {p}?",
        "Do you think they will take me in {p} at {c}?", "Is {n}% enough for me to be accepted for certain?",
        "Can {who_low} count on getting into {p}?", "Would I be admitted with {cert} and {n}%?",
    ],
    "staff_referral": [
        "Which of my {p} courses will count if I transfer?", "How many of my credit hours will be accepted?",
        "Calculate my sibling discount together with my sports discount.", "Work out the exact discount I will get.",
        "I am the third child from my family here. What discount applies to me?",
        "Can you total my American diploma SAT score for me?",
        "I am {age} years old and want to transfer into {p}. Is that possible?",
        "I am Syrian with a certificate from outside Egypt. How is my case handled?",
        "I am Egyptian with a foreign certificate. Can I pay in Egyptian pounds?",
        "Do this year's rules apply to me as a transfer student?",
        "How do I apply to the University of London programme with my results?",
        "Which of the subjects I already passed will be exempted?",
    ],
}
CONVERSATION = [
    "Hi", "Hello there", "Good morning", "Good evening, how are you?", "Thanks!", "Thank you so much",
    "That was helpful", "Bye", "See you later", "Who are you?", "What can you do?", "Are you a real person?",
    "How can you help me?", "Nice to meet you", "Ok great", "Have a nice day", "Hey, are you there?",
    "Can I ask you something?", "That is all for now", "Cool, thanks a lot", "You are very kind",
]
OUT_OF_SCOPE = [
    "What is the weather in {city} tomorrow?", "Write me a poem about the sea.", "Solve this equation: 3x + 5 = 20.",
    "Who is the president of France?", "Recommend a restaurant in {city}.", "How do I cook koshari?",
    "Translate this sentence into German.", "Fix this Python error for me.", "What is the price of gold today?",
    "Which phone should I buy?", "Tell me a joke.", "How do I renew my passport?", "Book me a flight to {city}.",
    "What are the fees at Cairo University?", "Explain Newton's second law.", "Who will win the league this season?",
    "Help me with my history essay.", "What films are showing in {city}?", "How can I lose weight?",
    "Is Bitcoin going up?",
]
CITIES = ["Cairo", "Alexandria", "Luxor", "Giza", "Aswan", "Dubai", "Amman"]


def fill(rng: random.Random, template: str) -> str:
    who = rng.choice(PEOPLE)
    return template.format(
        p=rng.choice(PROGRAMS), c=rng.choice(CAMPUSES), s=rng.choice(STUDENTS), cert=rng.choice(CERTS),
        n=rng.randint(52, 98), age=rng.randint(22, 30), who=who, who_low=who.lower(), city=rng.choice(CITIES),
    )


def example(question: str, intent: str, complexity: str = "simple", docs=(), reason=None) -> dict:
    answer = {"intent": intent, "complexity": complexity, "doc_hints": list(docs), "escalation_reason": reason}
    return {
        "question": question,
        "messages": [
            {"role": "system", "content": templates.CLASSIFY},
            {"role": "user", "content": templates.data_block("question", question)},
            {"role": "assistant", "content": json.dumps(answer)},
        ],
    }


def normalise(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9% ]", " ", text.lower()).split())


def test_questions() -> list[str]:
    return [normalise(c["question"]) for path in TEST_FILES for c in json.loads(path.read_text(encoding="utf-8"))]


def too_close(question: str, tests: list[str]) -> bool:
    text = normalise(question)
    return any(SequenceMatcher(None, text, other).ratio() >= TOO_CLOSE for other in tests)


def generate(rng: random.Random, count: int, make, tests: list[str], seen: set[str]) -> list[dict]:
    """Calls make() until there are `count` new examples that are not test questions."""
    out: list[dict] = []
    for _ in range(count * 60):
        if len(out) == count:
            break
        item = make()
        key = normalise(item["question"])
        if key not in seen and not too_close(item["question"], tests):
            seen.add(key)
            out.append(item)
    return out


def build() -> list[dict]:
    rng = random.Random(SEED)
    tests, seen = test_questions(), set()

    def opened(text: str) -> str:
        opener = rng.choice(OPENERS)
        return opener + (text[0].lower() + text[1:] if opener and not text.startswith("I ") else text)

    def admissions(groups, complexity):
        def make():
            docs, options = rng.choice(groups)
            return example(opened(fill(rng, rng.choice(options))), "admissions", complexity, docs)
        return make

    def escalation(reason):
        return lambda: example(opened(fill(rng, rng.choice(ESCALATION[reason]))), "escalation", reason=reason)

    def conversation():
        text = rng.choice(CONVERSATION)
        if rng.random() < 0.6:
            text = f"{text.rstrip('!?.')}{rng.choice(['.', '!', ' :)', ' please', ' my friend', ''])}"
        return example(text, "conversation")

    data = generate(rng, 220, admissions(SIMPLE, "simple"), tests, seen)
    data += generate(rng, 130, admissions(SCORED, "multi_step"), tests, seen)
    for reason in ESCALATION:
        data += generate(rng, 45, escalation(reason), tests, seen)
    data += generate(rng, 70, conversation, tests, seen)
    data += generate(rng, 90, lambda: example(opened(fill(rng, rng.choice(OUT_OF_SCOPE))), "out_of_scope"), tests, seen)
    rng.shuffle(data)
    return data


def main() -> None:
    data = build()
    held = len(data) // 10
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("valid", data[:held]), ("train", data[held:])):
        lines = [json.dumps({"messages": row["messages"]}) for row in rows]
        (OUT / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{name}: {len(rows)} examples")


if __name__ == "__main__":
    main()
