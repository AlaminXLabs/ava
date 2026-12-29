"""Bangla + English text handling shared by the whole engine."""
import re
import unicodedata

WORD = re.compile(r"(?:[^\W_]|[\u0980-\u0983\u09bc-\u09d7\u09e2\u09e3\u200c\u200d])+(?:[+#]+)?")
BN = re.compile(r"[\u0980-\u09ff]")
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
STOP = set(
    "কি কী কে কেন কিভাবে কীভাবে কোথায় কখন কত কোন আমি আমার আমাকে তুমি তোমার আপনি আপনার এটা ওটা এই সেই "
    "হলো হয় হয়ে করে করো করা করতে বলো বলুন দাও দিন আর এবং থেকে সম্পর্কে নিয়ে জন্য যে তা এর তার আছে "
    "খোঁজো খুঁজে সার্চ জানাও জানতে চাই দেখাও একটি একটা ও বা না কিনা "
    "the a an is are was were be of to in on for and or with what who how why when where which "
    "tell me about please search find show give do does can i you my it this that".split())
SUFFIXES = ("গুলোর", "গুলোতে", "গুলোকে", "গুলো", "গুলি", "দেরকে", "দের", "টির", "টার", "ের", "টি", "টা",
            "কে", "তে", "য়", "র", "ে")


def normalize(text):
    text = unicodedata.normalize("NFC", str(text or ""))
    return text.replace("\u200c", "").replace("\u200d", "").translate(DIGITS).casefold()


def tokens(text):
    return WORD.findall(normalize(text))


def terms(query):
    """Meaningful words of a query (all words if only common ones were typed)."""
    words = tokens(query)
    useful = [w for w in words if w not in STOP and (len(w) > 1 or w.isdigit())]
    return list(dict.fromkeys(useful or words))[:12]


def stem(word):
    if BN.search(word):
        for end in SUFFIXES:
            if word.endswith(end) and len(word) - len(end) >= 2:
                return word[:-len(end)]
        return word
    for end in ("ing", "es", "ed", "s"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[:-len(end)]
    return word


def is_bangla(text):
    return bool(BN.search(str(text or "")))


def tidy(text):
    """Remove junk characters, reference marks and repeated symbols from page text."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\ufffd\ue000-\uf8ff]", " ", str(text or ""))
    text = re.sub(r"\[(?:\d{1,3}|edit|citation needed|সম্পাদনা)\]", "", text)
    text = re.sub(r"([^\w\s\u0980-\u09ff.])\1{3,}", " ", text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r" ?\n\s*", "\n", text).strip()
