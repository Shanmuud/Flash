"""Public-site constants (install snippets, MCP package source)."""

# GitHub path for `git+https://github.com/<GITHUB_REPO>.git` (no https:// prefix).
GITHUB_REPO = "OWNER/podcast-flashcards"

# Immutable revision for published installs (tag, branch, or commit).
GITHUB_REVISION = "main"

# Product name on plugin surfaces (Python package/CLI remain podcast-flashcards).
PRODUCT_NAME = "flash"


def git_clone_url(repo: str | None = None) -> str:
    """UV `--from` source without a revision pin."""
    return f"git+https://github.com/{(repo or GITHUB_REPO).strip()}.git"


def git_clone_url_pinned(repo: str | None = None, revision: str | None = None) -> str:
    base = git_clone_url(repo)
    rev = (revision or GITHUB_REVISION).strip()
    return f"{base}@{rev}" if rev else base


def uvx_mcp_args(repo: str | None = None, *, pin_revision: bool = True) -> list[str]:
    from_src = git_clone_url_pinned(repo) if pin_revision else git_clone_url(repo)
    return ["--from", from_src, "podcast-flashcards"]