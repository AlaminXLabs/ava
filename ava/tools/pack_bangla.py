"""15 Bangladesh tools: digits, taka, weights, Bangla date, phone numbers."""
import datetime as dt
import re

from ..packbase import date, items, num, pack, text, whole

BN = "০১২৩৪৫৬৭৮৯"
TO_BN = str.maketrans("0123456789", BN)
TO_EN = str.maketrans(BN, "0123456789")
UP_TO_99 = (
    "শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ "
    "বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ ঊনত্রিশ ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ "
    "পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ "
    "ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ পঞ্চাশ একান্ন বায়ান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন "
    "আটান্ন ঊনষাট ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর সত্তর একাত্তর "
    "বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি আশি একাশি বিরাশি তিরাশি চুরাশি "
    "পঁচাশি ছিয়াশি সাতাশি আটাশি ঊননব্বই নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই "
    "সাতানব্বই আটানব্বই নিরানব্বই").split()
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
        "sixteen seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
MONTHS = "বৈশাখ জ্যৈষ্ঠ আষাঢ় শ্রাবণ ভাদ্র আশ্বিন কার্তিক অগ্রহায়ণ পৌষ মাঘ ফাল্গুন চৈত্র".split()
DAYS = "সোমবার মঙ্গলবার বুধবার বৃহস্পতিবার শুক্রবার শনিবার রবিবার".split()
EN_MONTHS = "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর".split()


def words_bn(n):
    if n >= 10 ** 7:
        rest = n % 10 ** 7
        return words_bn(n // 10 ** 7) + " কোটি" + (" " + words_bn(rest) if rest else "")
    out = []
    for size, name in ((100000, " লাখ"), (1000, " হাজার"), (100, "শো")):
        if n >= size:
            out.append(UP_TO_99[n // size] + name)
            n %= size
    if n or not out:
        out.append(UP_TO_99[n])
    return " ".join(out)


def words_en(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            return words_en(n // size) + " " + name + (" " + words_en(n % size) if n % size else "")


def commas(n):
    s = str(n)
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return head + "," + tail if head else tail


def bangla_date(a):
    """Bangladesh calendar (2019 revision): 1 Boishakh is 14 April."""
    d = date(a)
    start_year = d.year if d >= dt.date(d.year, 4, 14) else d.year - 1
    left = (d - dt.date(start_year, 4, 14)).days
    leap = (dt.date(start_year + 1, 3, 1) - dt.timedelta(1)).day == 29
    lengths = [31] * 6 + [30] * 4 + [30 if leap else 29, 30]
    month = 0
    while left >= lengths[month]:
        left -= lengths[month]
        month += 1
    return "%s %s %s" % (str(left + 1).translate(TO_BN), MONTHS[month],
                         str(start_year - 593).translate(TO_BN))


def bd_phone(a):
    digits = re.sub(r"\D", "", text(a, "number").translate(TO_EN))
    if digits.startswith("880"):
        digits = digits[2:]
    operators = {"013": "Grameenphone", "017": "Grameenphone", "014": "Banglalink", "019": "Banglalink",
                 "015": "Teletalk", "016": "Robi/Airtel", "018": "Robi"}
    if len(digits) != 11 or digits[:3] not in operators:
        return "not a valid Bangladeshi mobile number"
    return "+88%s, prefix of %s (the number may have been moved to another operator)" % (
        digits, operators[digits[:3]])


TOOLS = {
    "bn_digits": (lambda a: text(a).translate(TO_BN), "text", {"text": "2026"}),
    "en_digits": (lambda a: text(a).translate(TO_EN), "text", {"text": "২০২৬"}),
    "taka_commas": (lambda a: "৳" + commas(whole(a, "amount", 0, 10 ** 15)), "amount", {"amount": 12345678}),
    "taka_words": (lambda a: words_bn(whole(a, "amount", 0, 10 ** 12)) + " টাকা মাত্র", "amount",
                   {"amount": 125050}),
    "english_words": (lambda a: words_en(whole(a, "n", 0, 10 ** 12)), "n", {"n": 1205}),
    "tola_gram": (lambda a: {"gram": num(a, "tola") * 11.664}, "tola", {"tola": 1}),
    "gram_tola": (lambda a: {"tola": num(a, "gram") / 11.664}, "gram", {"gram": 11.664}),
    "maund_kg": (lambda a: {"kg": num(a, "maund") * 37.3242}, "maund", {"maund": 1}),
    "seer_kg": (lambda a: {"kg": num(a, "seer") * 0.93310}, "seer", {"seer": 1}),
    "lakh_million": (lambda a: {"million": num(a, "lakh") / 10}, "lakh", {"lakh": 25}),
    "bangla_date": (bangla_date, "date YYYY-MM-DD", {"date": "2026-04-14"}),
    "bn_weekday": (lambda a: DAYS[date(a).weekday()], "date", {"date": "2026-12-29"}),
    "bn_date_words": (lambda a: (lambda d: "%s %s %s" % (str(d.day).translate(TO_BN), EN_MONTHS[d.month - 1],
                                 str(d.year).translate(TO_BN)))(date(a)), "date", {"date": "2026-12-29"}),
    "bd_mobile_check": (bd_phone, "number", {"number": "01712345678"}),
    "bn_sort": (lambda a: sorted(items(a)), "items", {"items": ["খ", "ক"]}),
}
pack(globals(), "pack_bangla", "Bangladesh tools",
     r"taka|টাকা|কথায়|বাংলা তারিখ|তোলা|মণ|সের|লাখ|তারিখ|নম্বর", TOOLS)
