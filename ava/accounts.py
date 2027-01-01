"""Several GitHub accounts, each with the job the owner gave it.

  python -m ava.accounts add NAME        (the token is typed hidden)
  python -m ava.accounts list | remove NAME | role NAME "what it is for"
  python -m ava.accounts push-source NAME REPO     copy AVA's source code to a PRIVATE repo
"""
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from .cronlib import HOME
from .providers import github as gh

FILE = HOME / "accounts.json"
NAME = re.compile(r"^[A-Za-z0-9_-]{1,30}$")
REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
SECRET = re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9_-]{32,}|"
                    r"AIza[A-Za-z0-9_-]{33}|gsk_[A-Za-z0-9]{40,}|\d{8,10}:AA[A-Za-z0-9_-]{32,}")


def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = str(FILE) + ".tmp"
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f)
    os.replace(temp, str(FILE))


def add(name, token, role=""):
    if not NAME.match(name):
        raise ValueError("name: only letters, numbers, - and _")
    user = gh.whoami(token.strip())
    data = load()
    data[name] = {"token": token.strip(), "role": role.strip(), "login": user.get("login", "?")}
    save(data)
    return data[name]["login"]


def get(name):
    item = load().get(name)
    if not item:
        raise ValueError("no account named '%s'. Accounts: %s" % (name, ", ".join(load()) or "none"))
    return item


def listing():
    rows = ["%s (github: %s) - %s" % (n, v.get("login"), v.get("role") or "কাজ বলা হয়নি")
            for n, v in load().items()]
    return "\n".join(rows) or "কোনো GitHub অ্যাকাউন্ট যোগ করা হয়নি। python -m ava.accounts add NAME"


def private_repo(account, repo):
    """-> full name of a private repo, creating it if it does not exist."""
    item = get(account)
    if not REPO.match(repo):
        raise ValueError("bad repo name")
    full = "%s/%s" % (item["login"], repo)
    try:
        info = gh._request(item["token"], "GET", "/repos/" + full)
    except Exception as error:
        if "404" not in str(error) and "Not Found" not in str(error):
            raise
        gh.create_repo(item["token"], repo, True, "AVA")
        return full
    if isinstance(info, tuple):
        info = info[-1]
    if not info.get("private"):
        raise ValueError("%s is public. AVA only writes its data and source to a private repo." % full)
    return full


def source_files(top):
    keep = []
    for base in ("ava", "tests"):
        for folder, dirs, files in os.walk(os.path.join(top, base)):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "node_modules", ".git")]
            keep += [os.path.join(folder, f) for f in files
                     if f.endswith((".py", ".mjs", ".md", ".txt", ".toml", ".sh")) and not f.startswith(".")]
    for name in ("pyproject.toml", "README.md"):
        if os.path.isfile(os.path.join(top, name)):
            keep.append(os.path.join(top, name))
    return keep


def secrets_in(files):
    bad = []
    for path in files:
        with open(path, encoding="utf-8", errors="ignore") as f:
            if SECRET.search(f.read()):
                bad.append(path)
    return bad


def push_source(account, repo, top=None):
    top = top or os.path.expanduser("~/ava")
    files = source_files(top)
    bad = [p for p in secrets_in(files) if os.sep + "tests" + os.sep not in p]
    if bad:
        raise ValueError("a key or token seems to be written in: %s. Nothing was uploaded."
                         % ", ".join(os.path.relpath(p, top) for p in bad))
    files = [p for p in files if not secrets_in([p])]
    item = get(account)
    full = private_repo(account, repo)
    with tempfile.TemporaryDirectory() as tmp:
        ask = os.path.join(tmp, "ask.sh")
        with open(ask, "w") as f:
            f.write('#!%s\ncase "$1" in Username*) echo x-access-token;; *) echo "$AVA_GH";; esac\n'
                    % (shutil.which("sh") or "/bin/sh"))
        os.chmod(ask, 0o700)
        env = dict(os.environ, GIT_ASKPASS=ask, AVA_GH=item["token"], GIT_TERMINAL_PROMPT="0")

        def git(*args, cwd):
            done = subprocess.run(["git", "-c", "credential.helper="] + list(args), cwd=cwd, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
            if done.returncode:
                raise ValueError("git %s failed: %s" % (args[0], done.stdout.decode("utf-8", "replace")
                                                        .replace(item["token"], "***")[-300:]))
            return done.stdout.decode("utf-8", "replace")

        work = os.path.join(tmp, "repo")
        git("clone", "--quiet", "https://github.com/%s.git" % full, work, cwd=tmp)
        for name in ("ava", "tests"):
            shutil.rmtree(os.path.join(work, name), ignore_errors=True)
        for path in files:
            target = os.path.join(work, os.path.relpath(path, top))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy(path, target)
        git("add", "-A", cwd=work)
        if not git("status", "--porcelain", cwd=work).strip():
            return "%s: নতুন কোনো বদল নেই।" % full
        from . import version
        git("-c", "user.name=AVA", "-c", "user.email=ava@localhost", "commit", "-qm",
            version.FULL + " source", cwd=work)
        git("push", "--quiet", "origin", "HEAD:main", cwd=work)
    return "%d টি ফাইল %s (private) এ আপলোড হয়েছে।" % (len(files), full)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if a[:1] == ["add"] and len(a) >= 2:
            token = getpass.getpass("GitHub token (দেখা যাবে না): ")
            role = input("এই অ্যাকাউন্ট কোন কাজের জন্য: ")
            print("যোগ হয়েছে:", add(a[1], token, role))
        elif a[:1] == ["remove"] and len(a) == 2:
            data = load()
            get(a[1])
            del data[a[1]]
            save(data)
            print("সরানো হয়েছে।")
        elif a[:1] == ["role"] and len(a) >= 3:
            data = load()
            get(a[1])
            data[a[1]]["role"] = " ".join(a[2:])
            save(data)
            print("ঠিক আছে।")
        elif a[:1] == ["push-source"] and len(a) == 3:
            print(push_source(a[1], a[2]))
        else:
            print(listing())
            print(__doc__)
    except Exception as error:
        print("হয়নি:", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
