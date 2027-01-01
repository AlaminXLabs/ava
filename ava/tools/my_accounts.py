"""Work in one of the owner's named GitHub accounts."""
from .. import accounts
from ..providers import github as gh

NAME = "accounts"
TOOLSET = "api"
DESCRIPTION = ('The owner\'s GitHub accounts, each with a role. args: {"action": "list|repos|read|write|'
               'create_repo", "account": "name", "repo": "owner/name", "path": "file", "content": "...", '
               '"name": "new repo name"}. Run list first and pick the account whose role fits; if it is not '
               "clear which one, ask the owner and do nothing else.")


def check(args):
    action = args.get("action")
    if action in ("list", "repos", "read"):
        return "safe", "reads only"
    if action in ("write", "create_repo"):
        return "ask", "changes GitHub account '%s'" % args.get("account")
    return "deny", "unknown action"


def summarize(args):
    return "%s [%s] %s %s" % (args.get("action"), args.get("account", ""), args.get("repo", ""),
                              args.get("path", ""))


def run(args, cwd=None):
    action = args.get("action")
    try:
        if action == "list":
            return accounts.listing()
        token = accounts.get(str(args.get("account", "")))["token"]
        if action == "repos":
            return "\n".join(r["full_name"] for r in gh.list_repos(token, 100)) or "(no repos)"
        if action == "read":
            return str(gh.get_text(token, args["repo"], args["path"]))[:6000]
        if action == "create_repo":
            return "created: %s" % gh.create_repo(token, args["name"], True, "made by AVA").get("html_url")
        if accounts.SECRET.search(str(args.get("content", ""))):
            return "DENIED: the content contains a key or token"
        gh.put_file(token, args["repo"], args["path"], str(args.get("content", "")), "AVA")
        return "written: %s/%s" % (args["repo"], args["path"])
    except Exception as error:
        return "ERROR: %s" % str(error)[:300]
