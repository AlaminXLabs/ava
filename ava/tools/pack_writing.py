"""15 Bangla letter and message drafts, filled with your own details."""
import datetime as dt

from ..packbase import pack


def draft(body, keys):
    def fill(a):
        missing = [k for k in keys if not str(a.get(k, "")).strip()]
        if missing:
            raise ValueError("missing: " + ", ".join(missing))
        values = {k: str(a[k])[:1000] for k in keys}
        values["today"] = dt.date.today().strftime("%d-%m-%Y")
        return body % values
    return fill, ", ".join(keys), {k: "ক" for k in keys}


HEAD = "তারিখ: %(today)s\nবরাবর,\n%(to)s\n\n"
TEXTS = {
    "leave_application": (HEAD + "বিষয়: ছুটির আবেদন\n\nজনাব,\n%(reason)s কারণে আমার %(days)s দিনের ছুটি প্রয়োজন।\n\n"
                          "বিনীত,\n%(name)s", "to reason days name"),
    "job_application": (HEAD + "বিষয়: %(post)s পদে আবেদন\n\nজনাব,\nআমি %(post)s পদে কাজ করতে আগ্রহী। আমার যোগ্যতা: "
                        "%(skills)s।\n\nবিনীত,\n%(name)s\nমোবাইল: %(phone)s", "to post skills name phone"),
    "resignation_letter": (HEAD + "বিষয়: পদত্যাগপত্র\n\nজনাব,\n%(last_day)s তারিখ থেকে আমি পদত্যাগ করছি। সহযোগিতার জন্য "
                           "ধন্যবাদ।\n\nবিনীত,\n%(name)s", "to last_day name"),
    "complaint_letter": (HEAD + "বিষয়: অভিযোগ\n\nজনাব,\n%(problem)s। দ্রুত ব্যবস্থা নেওয়ার অনুরোধ করছি।\n\n"
                         "বিনীত,\n%(name)s", "to problem name"),
    "fee_waiver": (HEAD + "বিষয়: বেতন মওকুফের আবেদন\n\nজনাব,\n%(reason)s। তাই বেতন মওকুফের অনুরোধ করছি।\n\n"
                   "বিনীত,\n%(name)s\nশ্রেণি: %(class_name)s", "to reason name class_name"),
    "certificate_request": (HEAD + "বিষয়: %(certificate)s এর আবেদন\n\nজনাব,\n%(reason)s জন্য আমার %(certificate)s "
                            "প্রয়োজন।\n\nবিনীত,\n%(name)s", "to certificate reason name"),
    "notice": ("নোটিশ\nতারিখ: %(today)s\n\nবিষয়: %(subject)s\n\n%(details)s\n\n%(from_name)s",
               "subject details from_name"),
    "invitation": ("প্রিয় %(guest)s,\n%(event)s উপলক্ষে আপনাকে আমন্ত্রণ।\nতারিখ: %(date)s\nস্থান: %(place)s\n\n"
                   "শুভেচ্ছান্তে,\n%(host)s", "guest event date place host"),
    "thank_you_note": ("প্রিয় %(person)s,\n%(reason)s জন্য আন্তরিক ধন্যবাদ।\n\n%(name)s", "person reason name"),
    "apology_note": ("প্রিয় %(person)s,\n%(mistake)s জন্য আমি দুঃখিত। %(fix)s\n\n%(name)s", "person mistake fix name"),
    "payment_reminder": ("প্রিয় %(person)s,\nআপনার কাছে %(amount)s টাকা বাকি আছে (%(for_what)s)। সুবিধামতো %(date)s এর "
                         "মধ্যে দিলে ভালো হয়।\n\nধন্যবাদ,\n%(name)s", "person amount for_what date name"),
    "meeting_invite": ("সবাইকে জানানো যাচ্ছে, %(date)s তারিখ %(time)s টায় %(place)s এ %(subject)s নিয়ে সভা হবে।\n"
                       "%(name)s", "date time place subject name"),
    "eid_greeting": ("প্রিয় %(person)s,\nঈদ মোবারক! আপনার ও পরিবারের আনন্দ কামনা করি।\n%(name)s", "person name"),
    "birthday_greeting": ("শুভ জন্মদিন %(person)s! %(wish)s\n%(name)s", "person wish name"),
    "rent_notice": ("প্রিয় %(tenant)s,\n%(month)s মাসের ভাড়া %(amount)s টাকা %(date)s তারিখের মধ্যে দেওয়ার অনুরোধ।\n"
                    "%(owner)s", "tenant month amount date owner"),
}

TOOLS = {k: draft(body, keys.split()) for k, (body, keys) in TEXTS.items()}

pack(globals(), "pack_writing", "Bangla letters and messages",
     "application|letter|notice|invitation|আবেদন|দরখাস্ত|চিঠি|নোটিশ|দাওয়াত|শুভেচ্ছা", TOOLS)
