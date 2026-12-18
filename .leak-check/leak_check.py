"""The leak check, which ``staged.sh``, ``checkout.sh`` and ``text.sh`` run.

The rules, the home and the scripts' outputs are described in the skill's ``SKILL.md``; this
module is their one implementation. Each rule is an allowlist built from the home's facts: a
search finds candidates, and whatever they don't cover is refused.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

HOME_FILE = "leak-check.toml"
ENV_VAR = "LEAK_CHECK_HOME"
KAIZEN_FILE = "kaizen.toml"
KAIZEN_ENV_VAR = "KAIZEN_HOME"
REGISTRY = "projects"

INSTALL_FIX = (
    f"run the leak-check skill's install step in the home: it creates {HOME_FILE}, from the"
    f" [leak] table of {KAIZEN_FILE} when there is one, and sets {ENV_VAR}"
)
GITHUB_REPO = re.compile(r"[\w.-]+/[\w.-]+")
_FIX_BY_ALLOWING = f"add it to leak.allow in the home's {HOME_FILE}"
_MALFORMED_ALLOW = (
    "is malformed: 'leak.allow' must be a list of local paths (~/… or /…) and owner/repo"
)


class Rule(NamedTuple):
    """A leak rule: its name in a refusal, and the fix the refusal gives."""

    label: str
    fix: str


OWN_REFERENCE = Rule("own reference", "remove it (name skills instead of linking the home's files)")
OUTSIDE_PATH = Rule(
    "outside path",
    f"remove it, write it as a placeholder such as ~/<dir>/<name>, or {_FIX_BY_ALLOWING}",
)
PRIVATE_REPO = Rule("private repo", f"remove it, or {_FIX_BY_ALLOWING}")

# What may come just before a ``/home/`` or ``~<user>`` path: the start of a word in prose,
# markup, code or a setting, a shell operator, or an ``@`` it is glued to; and before a ``~/``
# path, a ``/`` too, as in a ``file://`` URL. A path after anything else, such as ``/~(.*?)~/g``
# in a regex, ``src/home/x`` or a URL's ``/~user/``, names no home. ``$HOME`` and the user's home
# directory are specific enough to be found after anything, and the latter in any case. Nor is
# ``~<user>/`` before a digit, as in ``~mask/2``, a path. What ends a path; in a binary file, a
# byte that is not text ends it too, so noise there is not a path:
_PATH_START = r"""\s'"`(\[{<>=:,;|!@"""
_TILDE_START = _PATH_START + "/"
_PATH_END = r"""\s'"`<>()\[\]{},;:*|\\"""
_NOT_TEXT = r"\x00-\x1f\x7f\ufffd"
_HOME_VARIABLES = ("$HOME", "${HOME}")
# The home directories that container images and CI create, which hold no one's private files,
# unless one is the user's own.
_CONTAINER_HOMES = tuple(Path("/home", user) for user in ("node", "runner", "vscode"))
# A placeholder: ``~/`` or ``$HOME/``, at most one word, then only ``<...>`` or ``$variable``
# folders. A ``${...}`` folder holds no word beyond its variable's name, such as a default.
_PLACEHOLDER_FOLDER = rf"<[^/{_PATH_END}]+>|\$\{{\w+[^}}A-Za-z\s]*\}}|\$\w+"
# In a binary file, a ``~`` path counts only with two folders of two or more such characters,
# since a shorter one is likely noise.
_BINARY_TILDE_PATH = re.compile(r"~[\w.-]*(?:/[\w.-]{2,}){2}")
_PLACEHOLDER = re.compile(
    rf"(?:~|\$HOME|\$\{{HOME\}})(?:/[A-Za-z]*)?(?:/(?:{_PLACEHOLDER_FOLDER}))*"
)


class Line(NamedTuple):
    """A line to check: where it is, its text, and whether it is from a file git calls binary."""

    where: str
    text: str
    binary: bool = False


class Refusal(Exception):
    """A check failed. Names the check and how to fix it."""

    def __init__(self, check: str, fix: str) -> None:
        super().__init__(f"{check}\n  fix: {fix}")


@dataclass(frozen=True)
class Home:
    root: Path
    leak_own: tuple[str, ...]
    leak_allow_paths: tuple[str, ...]
    leak_allow_repos: tuple[str, ...]

    @property
    def registry(self) -> Path:
        return self.root / REGISTRY


@dataclass(frozen=True)
class Project:
    name: str
    path: Path
    github: str
    public: bool


# Home discovery


def find_home(start: Path, env: Mapping[str, str]) -> Home:
    """The home ``LEAK_CHECK_HOME`` in *env* names, or the nearest one upward from *start*.

    Inside a linked git worktree of the named home, the worktree is the home. Refuses when the
    variable names a folder with no home file, when neither finds a home, when they find
    different homes, or when the home file is malformed. kaizen's ``kaizen.toml`` and
    ``KAIZEN_HOME`` are never the home; they only choose the fix a refusal gives.
    """
    value = env.get(ENV_VAR)
    named = _variable_root(ENV_VAR, value) if value else None
    found = _search_upward(start.resolve(), HOME_FILE)
    if named:
        if not (named / HOME_FILE).is_file():
            if (named / KAIZEN_FILE).is_file():
                raise Refusal(f"home: {ENV_VAR} is {value}, which has only {KAIZEN_FILE}", INSTALL_FIX)
            raise Refusal(
                f"home: {ENV_VAR} is {value}, which has no {HOME_FILE}",
                f"set {ENV_VAR} to the root of the home that holds {HOME_FILE}",
            )
        if found and found != named and not _is_worktree_of(found, named):
            # Only the variable's root is named: the other home's path must not reach the output.
            raise Refusal(
                f"home: {ENV_VAR} names {named}, but the leak check runs inside the tree"
                f" of a different {HOME_FILE}",
                f"run it from inside {named} or one of its registered projects",
            )
    root = named or found
    if named and found and found != named:
        print(f"warning: home: using the worktree {found}; {ENV_VAR} names {named}", file=sys.stderr)
        root = found
    if root is None:
        kaizen_home = env.get(KAIZEN_ENV_VAR)
        if kaizen_home and (_variable_root(KAIZEN_ENV_VAR, kaizen_home) / HOME_FILE).is_file():
            raise Refusal(
                f"home: {ENV_VAR} is unset, but {KAIZEN_ENV_VAR}'s {kaizen_home} holds {HOME_FILE}",
                f"set {ENV_VAR} as the leak-check skill's install step says, and restart the"
                " session so it reads the variable",
            )
        if _search_upward(start.resolve(), KAIZEN_FILE) or kaizen_home:
            raise Refusal(
                f"home: no {HOME_FILE} found: {ENV_VAR} is unset and no {HOME_FILE} is in"
                f" {start} or above it; the home has only kaizen's {KAIZEN_FILE}",
                INSTALL_FIX,
            )
        raise Refusal(
            f"home: no home found: {ENV_VAR} is unset and no {HOME_FILE} is in {start} or"
            " above it",
            f"run inside a home, or set {ENV_VAR} to the root of the home that holds {HOME_FILE};"
            f" a new home gets {HOME_FILE} from the leak-check skill's install step",
        )
    return _read_home_file(root)


def _variable_root(variable: str, value: str) -> Path:
    try:
        return _absolute(value, Path.home())
    except RuntimeError as exc:
        raise Refusal(
            f"home: {variable} is {value}, whose user has no home directory here",
            f"set {variable} to the home's root, written from / or ~/",
        ) from exc


def _search_upward(start: Path, name: str) -> Path | None:
    return next((d for d in (start, *start.parents) if (d / name).is_file()), None)


def _is_worktree_of(path: Path, main: Path) -> bool:
    """Whether *path* is a linked git worktree of the repo whose main checkout is *main*."""
    dot_git = path / ".git"
    if not dot_git.is_file():
        return False
    prefix = "gitdir:"
    text = dot_git.read_text().strip()
    if not text.startswith(prefix):
        return False
    git_dir = Path(text.removeprefix(prefix).strip())
    return git_dir.resolve().is_relative_to((main / ".git" / "worktrees").resolve())


def _read_home_file(root: Path) -> Home:
    import tomllib

    file = root / HOME_FILE

    def refuse(problem: str) -> Refusal:
        return Refusal(f"home: {file} {problem}", f"fix {file}")

    try:
        data = tomllib.loads(file.read_text())
    except tomllib.TOMLDecodeError as exc:
        raise refuse(f"is not valid TOML: {exc}") from exc
    leak = data.get("leak")
    if leak is None or (isinstance(leak, dict) and "own" not in leak):
        raise refuse("is missing 'leak.own'")
    if not isinstance(leak, dict):
        raise refuse("is malformed: 'leak' must be a table")
    own = leak["own"]
    if not isinstance(own, list) or not all(isinstance(p, str) and p for p in own):
        raise refuse("is malformed: 'leak.own' must be a list of non-empty strings")
    allow = leak.get("allow", [])
    if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
        raise refuse(_MALFORMED_ALLOW)
    paths = tuple(a for a in allow if a.startswith(("~/", "/")))
    repos = tuple(a for a in allow if a not in paths)
    if not all(GITHUB_REPO.fullmatch(repo) for repo in repos):
        raise refuse(_MALFORMED_ALLOW)
    if broad := [p for p in paths if root.is_relative_to(Path(p).expanduser().resolve())]:
        raise refuse(
            f"is malformed: 'leak.allow' entry {broad[0]} holds the home itself, so it would "
            "allow every path"
        )
    if not (root / REGISTRY).is_dir():
        raise Refusal(
            f"home: {root} has no registry folder, {REGISTRY}/",
            f"create {root / REGISTRY}, with one page per project",
        )
    return Home(root, tuple(own), paths, repos)


# The project registry


def all_projects(registry: Path) -> list[Project]:
    """Every project with a page in *registry*, in name order."""
    pages = [page for page in sorted(registry.glob("*.md")) if page.name != "README.md"]
    return [_project(page.stem, page, _fields(page)) for page in pages]


def _fields(page: Path) -> dict[str, str | bool]:
    lines = page.read_text().splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise Refusal(
            f"{page}: no registry frontmatter",
            "start the page with a '---' block holding path, github and public",
        )
    fields: dict[str, str | bool] = {}
    for line in lines[1 : lines.index("---", 1)]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise Refusal(f"{page}: frontmatter line {line!r} is not 'key: value'", "fix the line")
        fields[key.strip()] = _scalar(value.strip())
    return fields


def _scalar(value: str) -> str | bool:
    if value in ("true", "false"):
        return value == "true"
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _project(name: str, page: Path, fields: dict[str, str | bool]) -> Project:
    path = _path_field(page, fields, "path")
    github = _str_field(page, fields, "github")
    if not GITHUB_REPO.fullmatch(github):
        raise Refusal(
            f"{page}: field 'github' is {github!r}, not owner/repo",
            "set it to the GitHub repo, such as owner/example",
        )
    return Project(name, path, github, _bool_field(page, fields, "public"))


def _str_field(page: Path, fields: dict[str, str | bool], key: str) -> str:
    value = _value(page, fields, key)
    if not isinstance(value, str) or not value:
        raise _wrong_value(page, key, value, "a non-empty string")
    return value


def _bool_field(page: Path, fields: dict[str, str | bool], key: str) -> bool:
    value = _value(page, fields, key)
    if not isinstance(value, bool):
        raise _wrong_value(page, key, value, "true or false")
    return value


def _value(page: Path, fields: dict[str, str | bool], key: str) -> str | bool:
    if key not in fields:
        raise Refusal(f"{page}: missing field '{key}'", f"add '{key}:' to the page's frontmatter")
    return fields[key]


def _wrong_value(page: Path, key: str, value: str | bool, expected: str) -> Refusal:
    return Refusal(f"{page}: field '{key}' is {value!r}, not {expected}", f"set '{key}' to {expected}")


def _path_field(page: Path, fields: dict[str, str | bool], key: str) -> Path:
    """The page's *key* as a path, ``~`` expanded; refuses a relative one."""
    value = _str_field(page, fields, key)
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise Refusal(
            f"{page}: field '{key}' is {value!r}, not an absolute path or ~/…",
            f"set '{key}' to a full path, written from / or ~/",
        )
    return path


def resolve_checkout(path: Path | None, projects: list[Project]) -> tuple[Project, Path]:
    """The project in *projects*, and the checkout's root, for the git checkout at *path*
    (default: the current folder's): the project's main checkout, or a linked worktree of it,
    wherever it is."""
    root = _toplevel(path.expanduser() if path is not None else None)
    resolved = root.resolve()
    owner = next((p for p in projects if p.path.resolve() == resolved), None)
    owner = owner or _linked_worktree_owner(root, projects)
    if owner:
        return owner, root
    places = ", ".join(f"{p.path} (or a linked worktree of it)" for p in projects)
    action = "run from" if path is None else "run from, or pass,"
    raise Refusal(
        f"{root} is not the main checkout, or a worktree, of one of this home's projects",
        f"if it belongs to another home, run the leak check there, with {ENV_VAR} set to that"
        f" home's root; otherwise {action} the root of one of: {places}",
    )


def _linked_worktree_owner(root: Path, projects: list[Project]) -> Project | None:
    """The project whose main checkout shares its git directory with the checkout at *root*."""
    cmd = ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return None
    common = Path(result.stdout.strip()).resolve()
    return next((p for p in projects if (p.path / ".git").resolve() == common), None)


def _toplevel(path: Path | None) -> Path:
    """The root of the git checkout at *path*, or of the current folder's."""
    if path is None:
        cmd = ["git", "rev-parse", "--show-toplevel"]
        problem = "could not find the git checkout this script runs in"
        fix = "run inside a registered project's git checkout"
    else:
        cmd = ["git", "-C", str(path), "rev-parse", "--show-toplevel"]
        problem = f"could not find a git checkout at {path}"
        fix = "pass a project's main checkout or a ticket worktree"
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise Refusal(f"{problem}: {result.stderr.strip()}", fix)
    return Path(result.stdout.strip())


# The rules


@dataclass(frozen=True)
class Rules:
    """The rules a project runs, built from one home's facts."""

    own: tuple[str, ...]
    owners: tuple[str, ...]
    user_home: Path
    allowed_paths: tuple[Path, ...]
    allowed_repos: frozenset[str]

    @classmethod
    def for_project(
        cls, project: Project, projects: list[Project], home: Home, user_home: Path
    ) -> Rules:
        """The rules for *project*. Only its main checkout's path and the paths the home allows
        are inside it: a linked worktree's own path may lie in the home or another project."""
        paths = [project.path, *home.leak_allow_paths]
        public_repos = [p.github for p in projects if p.public]
        return cls(
            own=home.leak_own,
            owners=tuple(sorted({p.github.split("/")[0].lower() for p in projects})),
            user_home=user_home,
            allowed_paths=tuple(_absolute(str(path), user_home) for path in paths),
            allowed_repos=frozenset(
                repo.lower() for repo in [*public_repos, *home.leak_allow_repos]
            ),
        )

    @property
    def grep_literals(self) -> list[str]:
        """The fixed strings every candidate line holds one of, matched case-insensitively."""
        homes = ["~", *(f"{variable}/" for variable in _HOME_VARIABLES), "/home/"]
        return [*self.own, *homes, f"{self.user_home}/", *(f"{owner}/" for owner in self.owners)]

    @cached_property
    def _text_paths(self) -> re.Pattern[str]:
        return self._paths(_PATH_END)

    @cached_property
    def _binary_paths(self) -> re.Pattern[str]:
        return self._paths(_PATH_END + _NOT_TEXT)

    def _paths(self, end: str) -> re.Pattern[str]:
        """A local path, which a character in *end* ends: one under ``~``, ``~<user>``,
        ``$HOME``, ``/home/<user>`` or the user's home directory."""
        after_a_word_start = rf"(?:(?<![^{_PATH_START}])|(?<=file://))"
        home = (
            rf"(?<![^{_TILDE_START}])~"
            rf"|{after_a_word_start}~[A-Za-z_][\w.-]*(?=/(?!\d))"
            r"|\$HOME|\$\{HOME\}"
            rf"|(?i:{re.escape(str(self.user_home))})"
            rf"|{after_a_word_start}/home/[^/{end}]+"
        )
        # A ``<...>`` or ``${...}`` folder, whose brackets would otherwise end a path.
        bracketed = rf"(?<=/)(?:<[^/{end}]+>|\$\{{[^}}\s{end.removeprefix(_PATH_END)}]*\}})"
        return re.compile(rf"(?:{home})/(?:{bracketed}|[^{end}])*")

    def findings(self, text: str, binary: bool = False) -> list[tuple[Rule, str]]:
        """``(rule, match)`` for each reference in the line *text*, from a binary file when
        *binary*, the home doesn't cover."""
        folded = text.casefold()
        found = [(OWN_REFERENCE, pattern) for pattern in self.own if pattern.casefold() in folded]
        paths = self._binary_paths if binary else self._text_paths
        for path in map(_trim, paths.findall(text)):
            if binary and path.startswith("~") and not _BINARY_TILDE_PATH.match(path):
                continue
            if self._in_container_home(path):
                continue
            if not _placeholder(path) and not self._path_allowed(path):
                found.append((OUTSIDE_PATH, path))
        if self.owners:
            # A local path is judged by the path rule alone, never also as a repo.
            outside_paths = paths.sub(" ", text)
            owners = "|".join(map(re.escape, self.owners))
            for repo in re.findall(rf"(?<![\w.-])(?:{owners})/[\w.-]+", outside_paths, re.I):
                repo = _trim(repo).removesuffix(".git")
                if "/" in repo and repo.lower() not in self.allowed_repos:
                    found.append((PRIVATE_REPO, repo))
        return found

    def _in_container_home(self, path: str) -> bool:
        """Whether *path* is in a container user's home that is not the user's own, in any
        case."""
        normal = Path(os.path.normpath(path))
        own = str(self.user_home).casefold()
        homes = (home for home in _CONTAINER_HOMES if str(home).casefold() != own)
        return any(normal.is_relative_to(home) for home in homes)

    def _path_allowed(self, path: str) -> bool:
        first = path.partition("/")[0]
        if first.startswith("~") and first not in ("~", f"~{self.user_home.name}"):
            return False  # another user's home is never inside a project
        try:
            absolute = _absolute(path, self.user_home)
        except ValueError:  # a NUL byte, which no path holds
            return False
        return any(absolute.is_relative_to(allowed) for allowed in self.allowed_paths)


def _trim(match: str) -> str:
    """*match* without the full stop, slash or ellipsis (``...`` or ``…``) that ends it in prose."""
    return match.rstrip("./…")


def _placeholder(path: str) -> bool:
    """Whether *path* shows a path's shape rather than naming one."""
    return _PLACEHOLDER.fullmatch(path) is not None


def _absolute(path: str, user_home: Path) -> Path:
    """*path* resolved, with ``~``, ``~<the user's name>``, ``$HOME`` and ``${HOME}`` taken as
    *user_home*, and ``~<another user>`` as that user's home; ``RuntimeError`` when it has none."""
    first, slash, rest = path.partition("/")
    if first in ("~", f"~{user_home.name}", *_HOME_VARIABLES):
        path = f"{user_home}{slash}{rest}"
    return Path(path).expanduser().resolve()


def _refuse_findings(rules: Rules, lines: list[Line], kind: str, fix: str) -> None:
    findings = [
        f"{line.where}: {rule.label} {match} (fix: {rule.fix})"
        for line in lines
        for rule, match in rules.findings(line.text, line.binary)
    ]
    if findings:
        raise Refusal(
            f"leak check: {kind} points outside this project:\n"
            + "\n".join(f"  {finding}" for finding in findings),
            fix,
        )


def _candidates(checkout: Path, staged: bool, literals: list[str]) -> list[Line]:
    """Each tracked line holding one of *literals*, matched case-insensitively, since GitHub
    owners are; the rules decide which lines are refused. Every tracked file is searched, binary
    ones too. Bytes that are not UTF-8 are replaced; in a text file a path runs on through them,
    and in a binary file they end it."""
    matches = _git_grep(checkout, staged, literals, "-n", "-a")
    if not matches:
        return []
    text_files = set(_git_grep(checkout, staged, literals, "-l", "-I").split("\0"))
    lines = []
    for match in matches.removesuffix("\n").split("\n"):
        file, number, text = match.split("\0", 2)
        lines.append(Line(f"{file}:{number}", text, binary=file not in text_files))
    return lines


def _git_grep(checkout: Path, staged: bool, literals: list[str], *options: str) -> str:
    """``git grep -z`` with *options*, for *literals*, in the checkout or its index when
    *staged*; empty when nothing matches. Decoded only here, so a carriage return in a line is
    not taken as a line break."""
    patterns = [arg for literal in literals for arg in ("-e", literal)]
    source = ["--cached"] if staged else []
    cmd = ["git", "-C", str(checkout), "grep", "--no-color", *source, "-z", *options, "-F", "-i"]
    result = subprocess.run(cmd + patterns, capture_output=True)
    if result.returncode == 1:  # git grep exits 1 when nothing matches
        return ""
    if result.returncode != 0:
        stderr = result.stderr.decode(errors="replace").strip()
        raise Refusal(f"git grep failed in {checkout}: {stderr}", "rerun it")
    return result.stdout.decode(errors="replace")


# The three modes


def check_checkout(path: Path | None, staged: bool) -> str:
    """Refuses when the tracked files of the checkout at *path* (default: the current one), or
    its index when *staged*, point outside its project. Returns the outcome line."""

    def lines(checkout: Path, rules: Rules) -> list[Line]:
        return _candidates(checkout, staged, rules.grep_literals)

    return _check(
        path,
        where="staged in {project} at {checkout}" if staged else "in {project} at {checkout}",
        lines=lines,
        kind="committed text",
        fix="fix each line as it says, then commit",
    )


def check_text(files: list[str]) -> str:
    """Refuses when the text in *files* (``-`` or none: stdin), bound for the current checkout's
    project's GitHub repo, points outside it. Returns the outcome line."""

    def lines(_checkout: Path, _rules: Rules) -> list[Line]:
        return [
            Line(f"{'stdin' if name == '-' else name} line {number}", line)
            for name in files or ["-"]
            for number, line in enumerate(_read(name).splitlines(), 1)
        ]

    return _check(
        None,
        where="in the text for {project}",
        lines=lines,
        kind="text for GitHub",
        fix="fix each line as it says, then rerun",
    )


def _check(
    path: Path | None,
    *,
    where: str,
    lines: Callable[[Path, Rules], list[Line]],
    kind: str,
    fix: str,
) -> str:
    """Runs the rules on the *lines* for the project of the checkout at *path*,
    and returns the outcome line, *where* filled in; a private project is skipped. A refusal
    names the lines' *kind* and gives *fix*."""
    home = find_home(Path.cwd(), os.environ)
    projects = all_projects(home.registry)
    project, checkout = resolve_checkout(path, projects)
    where = where.format(project=project.name, checkout=checkout)
    if not project.public:
        return f"leak check skipped {where}: the project is private, so it has nothing to check"
    rules = Rules.for_project(project, projects, home, Path.home())
    _refuse_findings(rules, lines(checkout, rules), kind, fix)
    return f"leak check found nothing {where}"


def _read(name: str) -> str:
    if name == "-":
        return sys.stdin.read()
    try:
        return Path(name).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise Refusal(f"could not read {name}: {exc}", "pass a readable UTF-8 text file") from exc


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="leak_check.py")
    modes = parser.add_subparsers(dest="mode", required=True)
    staged = modes.add_parser("staged", help="check the index of the current checkout")
    staged.add_argument("files", nargs="*", help="ignored: the whole index is checked")
    checkout = modes.add_parser("checkout", help="check a checkout's tracked files")
    checkout.add_argument("checkout", nargs="?", type=Path)
    text = modes.add_parser("text", help="check text bound for GitHub")
    text.add_argument("files", nargs="*", help="files to check; none or - reads stdin")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        print("refused: the leak check needs Python 3.11 or later", file=sys.stderr)
        return 1
    try:
        if args.mode == "text":
            outcome = check_text(args.files)
        elif args.mode == "staged":
            outcome = check_checkout(None, staged=True)
        else:
            outcome = check_checkout(args.checkout, staged=False)
    except Refusal as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 1
    print(outcome)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
