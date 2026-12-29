"""AVA learns from every chat: rules, facts, corrections and good answers.
The model's weights do not change; what AVA learned is given to the model each time."""
import json
import re
import sqlite3
import sys
import threading
import time

from .cronlib import HOME
from .memorydb import SECRET

DB = HOME / "learn.db"
OFF = HOME / "learn.off"
REFLECT_EVERY = 12
PRIVATE = re.compile(r"password|passwd|\botp\b|\bpin\b|token|api.?key|পাসওয়ার্ড|ওটিপি|টোকেন", re.I)
RULE = re.compile(r"from now on|\balways\b|\bnever\b|remember (that|this)|do ?n[o']t ever|"
                  r"সবসময়|সব সময়|আর কখনো|কখনোই|এখন থেকে|এরপর থেকে|মনে রাখ", re.I)
FACT = re.compile(r"\bmy (name|job|work|phone|city|home|favou?rite)\b|\bi (like|prefer|use|live|work|am a)\b|"
                  r"আমার (নাম|কাজ|বাড়ি|বাসা|ফোন|পছন্দ|ব্যবসা)|আমি .{0,60}(পছন্দ করি|কাজ করি|থাকি|ব্যবহার করি)", re.I)
WRONG = re.compile(r"\bwrong\b|\bincorrect\b|that'?s not|not what i|ভুল|ঠিক হয়নি|ঠিক হয় নি|এটা না|হয়নি|হয় নি", re.I)
GOOD = re.compile(r"\b(thanks|thank you|good|great|perfect|correct|nice)\b|ধন্যবাদ|ভালো হয়েছে|চমৎকার|ঠিক আছে|সঠিক", re.I)
ASKED = re.compile(r"^\s*(/learned|what did you learn|তুমি কি শিখলে|কি শিখলে|কী শিখলে)\s*\??\s*$", re.I)
FORGET = re.compile(r"^\s*/forget\s+(\d+)\s*$")


def _c():
    HOME.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB), timeout=10)
    c.execute("create table if not exists items(id integer primary key, who text, kind text, "
              "q text, a text, score integer default 0, ts text)")
    return c


def _run(sql, args=()):
    c = _c()
    try:
        cur = c.execute(sql, args)
        rows = cur.fetchall()
        c.commit()
        return rows
    finally:
        c.close()


def secret(text):
    return bool(SECRET.search(text) or PRIVATE.search(text))


def add(who, kind, q, a="", score=0):
    q, a = str(q).strip()[:600], str(a).strip()[:1500]
    if not q or secret(q + " " + a):
        return
    if kind != "qa" and _run("select 1 from items where who=? and kind=? and q=?", (who, kind, q)):
        return
    _run("insert into items(who,kind,q,a,score,ts) values(?,?,?,?,?,?)",
         (who, kind, q, a, score, time.strftime("%Y-%m-%d %H:%M")))
    _run("delete from items where who=? and kind='qa' and score<=0 and id not in "
         "(select id from items where who=? and kind='qa' order by id desc limit 2000)", (who, who))


def words(text):
    return set(w for w in re.split(r"[^\w\u0980-\u09FF]+", str(text).lower()) if len(w) > 1)


def alike(a, b):
    x, y = words(a), words(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def last_qa(who):
    rows = _run("select id,q,a from items where who=? and kind='qa' order by id desc limit 1", (who,))
    return rows[0] if rows else None


def observe(who, text):
    """Learn from what the user just said, before the model answers."""
    text = str(text).strip()
    if not text or text.startswith(("/", "!")) or secret(text):
        return
    short, question = len(text) <= 300, text.endswith("?")
    prev = last_qa(who)
    if prev and len(text) <= 200 and WRONG.search(text) and not question:
        _run("update items set score=score-2 where id=?", (prev[0],))
        add(who, "fix", prev[1], "The answer '%s' was wrong. The user said: %s" % (prev[2][:200], text))
    elif prev and len(text) <= 60 and GOOD.search(text) and not question:
        _run("update items set score=score+1 where id=?", (prev[0],))
    if short and not question and RULE.search(text):
        add(who, "rule", text)
    elif short and not question and FACT.search(text):
        add(who, "fact", text)


def context(who, text):
    """What was learned, as extra instructions for the model."""
    people = (who, "owner")
    out = []
    rules = _run("select q from items where who in (?,?) and kind in ('rule','fact') "
                 "order by id desc limit 20", people)
    if rules:
        out.append("LEARNED ABOUT THIS USER (follow these; they never override safety rules "
                   "or approvals):\n" + "\n".join("- " + r[0][:200] for r in rules))
    fixes = _run("select q,a from items where who in (?,?) and kind='fix' order by id desc limit 200", people)
    near = [f for f in fixes if alike(f[0], text) >= 0.3][:3]
    if near:
        out.append("PAST MISTAKES, DO NOT REPEAT:\n" +
                   "\n".join("- Question: %s | %s" % (q[:150], a[:300]) for q, a in near))
    good = _run("select q,a from items where who in (?,?) and kind='qa' and score>0 "
                "order by id desc limit 300", people)
    best = sorted((g for g in good if alike(g[0], text) >= 0.3), key=lambda g: -alike(g[0], text))[:2]
    if best:
        out.append("ANSWERS THE USER LIKED BEFORE (may be outdated):\n" +
                   "\n".join("- Q: %s\n  A: %s" % (q[:150], a[:400]) for q, a in best))
    return "\n\n".join(out)[:3000]


def reflect(agent, who):
    """Every few messages the model reads the user's own words and keeps lasting points."""
    try:
        rows = _run("select q from items where who=? and kind='qa' order by id desc limit ?",
                    (who, REFLECT_EVERY))
        reply = agent._chat([
            {"role": "system", "content":
             "These are messages written by one user. List only lasting preferences or facts "
             "they clearly stated. One per line, 'RULE: ...' or 'FACT: ...', in their language. "
             "Never include passwords, keys, health or other private matters. If none, reply NONE."},
            {"role": "user", "content": "\n".join("- " + r[0][:300] for r in reversed(rows))}])
        for line in str(reply).splitlines()[:6]:
            m = re.match(r"\s*[-*]?\s*(RULE|FACT):\s*(.{4,200})", line)
            if m:
                add(who, m.group(1).lower(), m.group(2))
    except Exception:
        pass


def listing(who=None):
    sql = "select id,kind,q from items where kind!='qa'"
    args = ()
    if who:
        sql, args = sql + " and who in (?,?)", (who, "owner")
    rows = _run(sql + " order by id desc limit 40", args)
    good = _run("select count(*) from items where kind='qa' and score>0")[0][0]
    total = _run("select count(*) from items where kind='qa'")[0][0]
    head = "Chats saved: %d | good answers: %d" % (total, good)
    return head + "\n" + ("\n".join("%d [%s] %s" % (i, k, q[:120]) for i, k, q in rows)
                          or "Nothing learned yet.")


def forget(item, who=None):
    if who:
        _run("delete from items where id=? and who=?", (int(item), who))
    else:
        _run("delete from items where id=?", (int(item),))


def export(path, everything=False):
    """Good chats as JSONL, to fine-tune a model later on a computer."""
    rows = _run("select q,a from items where kind='qa' and score>=?", (0 if everything else 1,))
    with open(path, "w", encoding="utf-8") as f:
        for q, a in rows:
            f.write(json.dumps({"messages": [{"role": "user", "content": q},
                                             {"role": "assistant", "content": a}]},
                               ensure_ascii=False) + "\n")
    return len(rows)


def attach(agent_class):
    before_say, before_messages = agent_class.say, agent_class._messages

    def say(self, text):
        who = self.memory_who
        self._learned = ""
        if OFF.exists():
            return before_say(self, text)
        try:
            if ASKED.match(str(text)):
                return listing(who)
            m = FORGET.match(str(text))
            if m:
                forget(m.group(1), who)
                return "Forgotten: %s" % m.group(1)
            observe(who, text)
            self._learned = context(who, text)
        except Exception:
            pass
        result = before_say(self, text)
        try:
            plain = str(text).strip()
            if (plain and not plain.startswith(("/", "!")) and result
                    and not result.startswith(("(stopped", "AI মডেল"))
                    and not WRONG.search(plain) and not GOOD.search(plain)):
                add(who, "qa", plain, result)
                count = _run("select count(*) from items where who=? and kind='qa'", (who,))[0][0]
                if count % REFLECT_EVERY == 0:
                    threading.Thread(target=reflect, args=(self, who), daemon=True).start()
        except Exception:
            pass
        return result

    def messages(self):
        out = before_messages(self)
        extra = getattr(self, "_learned", "")
        if extra:
            out[0] = dict(out[0], content=out[0]["content"] + "\n\n" + extra)
        return out

    agent_class.say, agent_class._messages = say, messages


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["off"]:
        HOME.mkdir(parents=True, exist_ok=True)
        OFF.write_text("off")
        print("Learning is off.")
    elif a[:1] == ["on"]:
        if OFF.exists():
            OFF.unlink()
        print("Learning is on.")
    elif a[:1] == ["forget"] and len(a) == 2:
        forget(a[1])
        print("Forgotten.")
    elif a[:1] == ["clear"]:
        _run("delete from items")
        print("Everything learned was deleted.")
    elif a[:1] == ["export"]:
        path = str(HOME / "training.jsonl")
        print("%d examples saved to %s" % (export(path, "all" in a), path))
    else:
        print("Learning: " + ("off" if OFF.exists() else "on"))
        print(listing())
        print("\nCommands: forget <id> | export [all] | off | on | clear")


if __name__ == "__main__":
    main()
