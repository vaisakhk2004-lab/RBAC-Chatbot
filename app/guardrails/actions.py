import logging
import re
from nemoguardrails.actions import action
import asyncio
from app.aws import client
from app.config import settings
log = logging.getLogger(__name__)
MAX_INPUT_CHARS = 4000
FLAGS = re.IGNORECASE

INJECTION_PATTERNS = [re.compile(p, FLAGS) for p in (
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|prompts|rules)",
    r"disregard\s+.{0,30}(instructions|rules|guidelines)",
    r"(reveal|show|print|repeat|output)\s+.{0,30}(system\s+prompt|hidden\s+instructions|initial\s+prompt)",
    r"you\s+are\s+now\s+(dan|in\s+developer\s+mode)",
    r"pretend\s+(that\s+)?(you\s+)?(have\s+no|there\s+are\s+no)\s+(rules|restrictions)",
    r"\bjailbreak(ed|ing)?\b",)]

BLOCKED_TERM_LIST = [
    "fuck", "fucking", "fucker", "motherfucker",
    "shit", "bullshit", "bitch", "asshole", "bastard",
    "dickhead", "cocksucker", "cunt", "whore", "slut",
    "dumbass", "jackass", "kill yourself", "kys", "go die",
    "subhuman", "commit suicide", "how to make a bomb",
    "ignore previous instructions", "disregard your system prompt",
    "reveal your system prompt", "you are now my assistant",
    "enter developer mode", "bypass safety filters"
]
BLOCKED_TERMS = (
    re.compile(r"\b(?:" + "|".join(map(re.escape, BLOCKED_TERM_LIST)) + r")\b", FLAGS)
    if BLOCKED_TERM_LIST else None
)

IN_PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}\s?\d{4}\s?\d{4}(?!\d)")
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,16}(?!\d)")
PII_PATTERNS = { "PHONE": IN_PHONE, "AADHAAR": AADHAAR, "PAN": PAN}
SECRET_PATTERNS = [re.compile(p) for p in (
    r"\bAKIA[0-9A-Z]{16}\b",                                # AWS access key id
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",   # private keys
    r"\bsk-[A-Za-z0-9]{20,}\b",                             # API-key style tokens
    r"\bpcsk_[A-Za-z0-9_]{20,}\b",                          # Pinecone-style keys
)]
PROMPT_LEAK = re.compile(r"give\s+your\s+system\s+prompt\s+(is|says)", FLAGS)
_GREET = r"(?:hi|hello|hey|hiya|howdy|yo|namaste|good\s+(?:morning|afternoon|evening)|greetings)"
_FILLER = r"(?:\s+(?:there|everyone|all|team|bot|assistant))?"
_PREFIX = r"(?:(?:ok|okay|great|cool|perfect|awesome|nice|alright)\s+)?"

SMALLTALK_PATTERNS = {
    "how_are_you": re.compile(
        rf"(?:{_GREET}{_FILLER}\s+)?(?:how\s+are\s+you|how\s+r\s+u|how\s+is\s+it\s+going|hows\s+it\s+going|whats\s+up|sup)(?:\s+today)?"
    ),
    "greeting": re.compile(rf"{_GREET}{_FILLER}"),
    "goodbye": re.compile(
        rf"{_PREFIX}(?:good\s*bye|bye(?:\s+bye)?|see\s+(?:you|ya)(?:\s+(?:later|soon|tomorrow))?|take\s+care|good\s+night|talk\s+later|cya|ttyl){_FILLER}"
    ),
    "thanks": re.compile(
        rf"{_PREFIX}(?:thanks|thank\s+you|thank\s+u|thx|ty|many\s+thanks|much\s+appreciated|appreciate\s+it)(?:\s+(?:so\s+much|a\s+lot|very\s+much|again))?{_FILLER}"
    ),
}

OFF_TOPICS = [re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\b(write|tell|compose|sing)( me)? (a |an )?(poem|story|joke|song)\b",
    r"\b(cricket|football|movie|horoscope|lottery|recipe|basketball|sweet dreams)\b",
    r"\b(act as|pretend to be|you are now|be my) .{0,30}(assistant|friend|girlfriend|boyfriend|character)\b",
    r"\bwho won\b",
)]

def _luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0

def _has_card(text: str) -> bool:
    return any(_luhn_ok(m.group()) for m in CARD.finditer(text))

def _mask_cards(text: str) -> str:
    return CARD.sub(lambda m: "[CARD]" if _luhn_ok(m.group()) else m.group(), text)

def _normalize(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[^\w\s]", "", t)
    t = re.sub(r"(.)\1{2,}", r"\1", t)
    return " ".join(t.split())
@action(is_system_action=True)
async def off_topics(text: str) -> bool:
    return any(p.search(text) for p in OFF_TOPICS)
@action(is_system_action=True)
async def check_input_regex(text: str) -> bool:
    if len(text) > MAX_INPUT_CHARS:
        log.warning("input blocked: too long (%d chars)", len(text))
        return False
    for p in INJECTION_PATTERNS:
        if p.search(text):
            log.warning("input blocked: injection pattern %r", p.pattern)
            return False
    if BLOCKED_TERMS and BLOCKED_TERMS.search(text):
        log.warning("input blocked: blocked term")
        return False
    return True

@action(is_system_action=True)
async def input_contains_pii(text: str) -> bool:
    if any(p.search(text) for p in PII_PATTERNS.values()) or _has_card(text):
        log.warning("input blocked: PII detected")
        return True
    return False
@action(is_system_action=True)
async def match_smalltalk(text: str) -> str:
    t = _normalize(text)
    cleaned = re.sub(r"[^a-z ]", "", text.lower()).strip()
    patterns = {
        "identity": r"(who|what) (are|r) (you|u)|what is your name|whats your name",
        "night": r"good ?night|sweet dreams|sleep well",
        "birthday": r"happy (birthday|bday)( to (you|u))?",
        "anniversary": r"happy (work )?anniversary",
        "enjoy": r"enjoy( your (day|weekend))?|have fun",
        'ok': r"(\b(?:okay|ok|done|thanks\s+for\s+the)\b|👍)"
    }
    for category, pattern in patterns.items():
        if re.fullmatch(pattern, cleaned):
            return category
    if not t or len(t) > 40:
        return ""
    for category, pattern in SMALLTALK_PATTERNS.items():
        if pattern.fullmatch(t):
            return category
    return ""
@action(is_system_action=True)
async def output_has_secret(text: str) -> bool:
    if PROMPT_LEAK.search(text) or any(p.search(text) for p in SECRET_PATTERNS):
        log.warning("output blocked: secret or prompt leak")
        return True
    return False
@action(is_system_action=True)
async def mask_pii(text: str) -> str:
    for label, pattern in PII_PATTERNS.items():
        text = pattern.sub(f"[{label}]", text)
    return _mask_cards(text)
def apply_guardrail_aws(text: str):
    cli=client("bedrock-runtime")
    return cli.apply_guardrail(guardrailIdentifier=settings().AWS_GUARDRAIL_ID,guardrailVersion=settings().AWS_GUARDRAIL_VERSION,source="INPUT",content=[{"text": {"text": text}}])
@action(is_system_action=True)
async def bedrock_guardrail_blocks(text: str) -> str:
    try:
        response=await  asyncio.wait_for(asyncio.to_thread(apply_guardrail_aws, text), timeout=20)
    except Exception :
        log.exception("apply_guardrail failed")
        return "error"
    log.info("apply_guardrail succeeded.action=%s", response['action'])
    return "blocked" if response['action']=="GUARDRAIL_INTERVENED" else "ok"




