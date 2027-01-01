"""Tool: use a saved GitHub account by its name. Tokens are never shown."""
from .. import ghvault

NAME = "github_vault"
DESCRIPTION = ('Several GitHub accounts saved by name, each with a purpose. Pick the one whose purpose fits, '
               'or the one the user names. args: {"do": "list|repos|read|write|use", "name": "...", '
               '"repo": "owner/name", "path": "...", "content": "...", "message": "..."}')


def check(args):
    do = args.get("do")
    if do == "list":
        return "safe", "only reads names and purposes"
    if do in ("repos", "read"):
        return "ask", "reads from a GitHub account"
    if do in ("write", "use"):
        return "danger", "uploads to GitHub or changes the main account"
    return "deny", "do is list, repos, read, write or use"


def summarize(args):
    return "github %s account=%s %s %s" % (args.get("do"), args.get("name", ""), args.get("repo", ""),
                                           args.get("path", ""))


def run(args, cwd=None):
    do, name = args.get("do"), args.get("name", "")
    try:
        if do == "list":
            return ghvault.listing()
        if do == "repos":
            return ghvault.repos(name)
        if do == "read":
            return ghvault.read_file(name, args.get("repo"), args.get("path", ""))
        if do == "write":
            return ghvault.write_file(name, args.get("repo"), args.get("path"), args["content"],
                                      args.get("message") or "update by AVA")
        if do == "use":
            return ghvault.use(name)
    except (OSError, ValueError, KeyError) as error:
        return "ERROR: %s" % error
    return "ERROR: do is list, repos, read, write or use"


try:
    from .. import fast2
    fast2.WORDS[NAME] = "github|repo|token|account|গিটহাব|টোকেন|একাউন্ট"
except (ImportError, AttributeError):
    pass
