import getpass

from . import config
from .providers import github as gh


def cmd_github(args):
    cfg = config.load()
    g = cfg["github"]
    if "--remove" in args:
        g["token"] = ""
        g["user"] = ""
        config.save(cfg)
        print("GitHub token removed.")
        return 0
    if g["token"] and "--reset" not in args:
        try:
            u = gh.whoami(g["token"])
            print("GitHub connected as:", u.get("login"))
            print("Change: ava github --reset | Remove: ava github --remove")
            return 0
        except gh.GitHubError as e:
            print("Saved token no longer works:", e)
    print("Classic token: GitHub > Settings > Developer settings >")
    print("Personal access tokens > Tokens (classic). Tick ONLY 'repo'. Set an expiry.")
    for _ in range(3):
        tok = getpass.getpass("GitHub token (hidden, paste then press Enter): ").strip().strip("\"'")
        if not tok:
            print("Nothing pasted, try again.")
            continue
        try:
            u = gh.whoami(tok)
        except gh.GitHubError as e:
            print("Token rejected:", e)
            continue
        g["token"] = tok
        g["user"] = u.get("login", "")
        config.save(cfg)
        print("Connected as:", g["user"])
        return 0
    print("Setup stopped. Run again: ava github")
    return 1
