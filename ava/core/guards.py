"""Honesty and initiative guards for the agent loop."""
import re

CLAIM_RE = re.compile(
    r"\bI(?:'ve| have)?\s+(?:just\s+)?(?:created|saved|sent|deleted|removed|installed|uploaded|written|wrote|"
    r"updated|scheduled|ran|executed|fixed|built|added|started|stopped|downloaded|published|posted|finished|completed)\b"
    r"|(?:করেছি|পাঠিয়েছি|মুছে ফেলেছি|সেভ করেছি|ইনস্টল করেছি|আপলোড করেছি|যোগ করেছি|বানিয়েছি|"
    r"লিখেছি|চালিয়েছি|সম্পন্ন হয়েছে|হয়ে গেছে|পাঠানো হয়েছে|তৈরি হয়েছে)",
    re.I)
ASK_RE = re.compile(
    r"\bplease\s+(?:provide|tell|send|share|give|specify|confirm|clarify|let me know)\b"
    r"|\b(?:could|can|would)\s+you\s+(?:please\s+)?(?:provide|tell|share|send|give|clarify|specify|confirm)\b"
    r"|\bI\s+need\s+(?:you\s+to|more\s+(?:information|details))\b"
    r"|\bplease\s+(?:run|check|open|paste|copy)\b|\bwhat\s+do\s+you\s+mean\b|\bcould\s+you\s+explain\b"
    r"|(?:আপনি\s+(?:কি|কী)\s+(?:বলতে|চান)|বিস্তারিত\s+বলুন|দয়া\s+করে|বলবেন কি|জানাবেন|জানাতে\s+পারেন|"
    r"পাঠিয়ে\s+দিন|পাঠান\b|আপনি\s+বলুন|স্পষ্ট\s+করে\s+বলুন|কোনটা\s+চান)",
    re.I)
UNVERIFIED = {
    "en": "[WARNING: no tool actually ran successfully, so this claim is NOT verified] ",
    "bn": "[সতর্কতা: কোনো টুল সত্যিই সফলভাবে চালানো হয়নি, তাই এই দাবি যাচাই করা যায়নি] ",
}
NUDGE_CLAIM = ("TOOL RESULT:\nNOTE: You said an action was done, but no tool call has succeeded yet. "
               "Do NOT claim it. Either run the right tool now and check its result, or tell the user "
               "plainly that it was not done and why.")
NUDGE_ASK = ("TOOL RESULT:\nNOTE: Do not hand the work back to the user. Work out what they mean from "
             "their words, the earlier chat and the memory shown to you. Get missing facts yourself with "
             "tools (memory recall, files, shell, web) or make the most reasonable assumption, do the task, "
             "and say what you assumed. Ask the user ONLY for a secret, a real choice only they can make, "
             "or a physical action; then ask ONE clear question and show exactly what to do (exact command, "
             "link or steps).")


def claims_action(text):
    return bool(CLAIM_RE.search(text or ""))


def asks_back(text):
    return bool(ASK_RE.search(text or ""))
