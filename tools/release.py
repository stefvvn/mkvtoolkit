"""Builds and publishes an MKV Toolkit release.

    python tools/release.py VERSION [--skip-build] [--publish] [--yes] [--notes FILE]

Without --publish this checks the repository and the files in dist/VERSION/release,
builds them if needed, and prints what --publish would do. Nothing in git changes
and nothing is sent over the network. Only --publish tags, pushes and uses GitHub.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import posixpath
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "stefvvn/mkvtoolkit"
GITHUB_HOST = "github.com"
API_HOST = "api.github.com"
UPLOAD_HOST = "uploads.github.com"
TOKEN_HOSTS = frozenset({API_HOST, UPLOAD_HOST})
API_ROOT = f"https://api.github.com/repos/{REPO}"
UPLOAD_ROOT = f"https://uploads.github.com/repos/{REPO}"
RELEASE_PAGE = f"https://github.com/{REPO}/releases"
UNSIGNED_LINE = "This update is unsigned."
GIT_BASH = pathlib.Path(r"C:\Program Files\Git\bin\bash.exe")
VERSION_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)+$")
GIT_LOG_FORMAT = "%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e"

README_VERSION_PATTERNS = (
    re.compile(r'python\s+tools/finish\.py\s+out/mkvtoolkit\.exe\s+"MKV Toolkit"\s+"([^"]+)"'),
    re.compile(r"python\s+tools/release\.py\s+([0-9][0-9A-Za-z.+-]*)"),
    re.compile(r"bash\s+tools/pack\.sh\s+([0-9][0-9A-Za-z.+-]*)\s+dist/([0-9][0-9A-Za-z.+-]*)"),
    re.compile(r"dist/([0-9][0-9A-Za-z.+-]*)/release"),
    re.compile(r"MKVToolkit-([0-9][0-9A-Za-z.+-]*)-full\.nupkg"),
)


class ReleaseError(Exception):
    pass


def configure_streams() -> None:
    """Printing a non-ASCII path or message must not fail on a cp1252 console."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def redact(text: str, token: str | None) -> str:
    if not token:
        return text
    text = text.replace(token, "***")
    quoted = urllib.parse.quote(token, safe="")
    if quoted != token:
        text = text.replace(quoted, "***")
    return text


def fail(step: str, reason: str, done: list[str] | tuple[str, ...], how: str) -> ReleaseError:
    done_text = "; ".join(done) if done else "nothing"
    return ReleaseError(f"{step} failed: {reason}\nAlready done: {done_text}.\nHow to go on: {how}")


def version_problem(version: str) -> str:
    if not VERSION_RE.fullmatch(version or ""):
        return f"{version!r} is not a numeric dotted version such as 0.3.0"
    return ""


def require_version(version: str) -> None:
    problem = version_problem(version)
    if problem:
        raise fail("Version check", problem, [], "pass a version such as 0.3.0 and run again.")


def app_version(source: str) -> str | None:
    match = re.search(r'^pub const APP_VERSION: str = "([^"]*)"$', source, re.M)
    return match.group(1) if match else None


def readme_versions(text: str) -> list[str]:
    found: list[str] = []
    for pattern in README_VERSION_PATTERNS:
        for match in pattern.finditer(text):
            for group in match.groups():
                if group not in found:
                    found.append(group)
    return found


def readme_problem(text: str, version: str) -> str:
    found = readme_versions(text)
    if not found:
        return "README.md has no release version in its build or release instructions"
    bad = [v for v in found if v != version]
    if bad:
        return f"README.md names {', '.join(bad)} instead of {version}"
    return ""


@dataclass(frozen=True)
class Commit:
    hash: str
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str
    message: str


def parse_commits(text: str) -> list[Commit]:
    commits: list[Commit] = []
    for record in text.split("\x1e"):
        record = record.strip("\r\n")
        if not record:
            continue
        parts = record.split("\x1f", 5)
        if len(parts) != 6:
            raise ReleaseError("git log returned an unexpected record")
        hash_, an, ae, cn, ce, message = parts
        commits.append(Commit(hash_.strip(), an, ae, cn, ce, message))
    return commits


def no_reply(email: str) -> bool:
    if not email or email.count("@") != 1 or any(c.isspace() for c in email):
        return False
    local, domain = email.split("@")
    labels = domain.lower().split(".")
    return (
        any(label in ("noreply", "no-reply") for label in labels)
        or local.lower() in ("noreply", "no-reply")
    )


def git_config_problems(name: str, email: str) -> list[str]:
    problems: list[str] = []
    if not name:
        problems.append("git config user.name is empty")
    if not email:
        problems.append("git config user.email is empty")
    elif not no_reply(email):
        problems.append(f"git config user.email {email} is not a no-reply address")
    return problems


def commit_problems(commits: list[Commit], name: str, email: str) -> list[str]:
    problems: list[str] = []
    for commit in commits:
        short = commit.hash[:12] or "<unknown>"
        if commit.author_name != name or commit.author_email != email:
            problems.append(
                f"{short}: author {commit.author_name} <{commit.author_email}> "
                f"is not {name} <{email}>"
            )
        if commit.committer_name != name or commit.committer_email != email:
            problems.append(
                f"{short}: committer {commit.committer_name} <{commit.committer_email}> "
                f"is not {name} <{email}>"
            )
        if not no_reply(commit.author_email):
            problems.append(f"{short}: author email {commit.author_email} is not a no-reply address")
        if not no_reply(commit.committer_email):
            problems.append(f"{short}: committer email {commit.committer_email} is not a no-reply address")
        if re.search(r"(?im)^\s*co-authored-by\s*:", commit.message):
            problems.append(f"{short}: has a Co-Authored-By line")
    return problems


def compose_notes(notes: str | None) -> str:
    body = (notes or "").strip()
    if body:
        return body + "\n\n" + UNSIGNED_LINE + "\n"
    return UNSIGNED_LINE + "\n"


def release_file_names(version: str) -> list[str]:
    return [
        "MKVToolkit-Setup.exe",
        f"MKVToolkit-{version}-full.nupkg",
        "releases.win.json",
    ]


def release_names_problems(names: list[str], version: str) -> list[str]:
    expected = set(release_file_names(version))
    have = set(names)
    problems: list[str] = []
    missing = sorted(expected - have)
    extra = sorted(have - expected)
    if missing:
        problems.append("missing " + ", ".join(missing))
    if extra:
        problems.append("unexpected " + ", ".join(extra))
    return problems


def licence_problems(names: list[str]) -> list[str]:
    needed = ["LICENSE", "LICENSE-THIRD-PARTY.md"]
    have = {
        posixpath.basename(name.replace("\\", "/").rstrip("/"))
        for name in names
        if not name.endswith("/")
    }
    return [f"missing {name}" for name in needed if name not in have]


def feed_problems(
    feed: object,
    version: str,
    package_name: str,
    size: int,
    sha256: str,
    sha1: str,
) -> list[str]:
    if not isinstance(feed, dict):
        return ["feed is not a JSON object"]
    assets = feed.get("Assets")
    if not isinstance(assets, list):
        return ["feed has no Assets list"]
    match = None
    for asset in assets:
        if (
            isinstance(asset, dict)
            and asset.get("Type") == "Full"
            and asset.get("FileName") == package_name
        ):
            match = asset
            break
    if match is None:
        return [f"feed has no Full package named {package_name}"]
    problems: list[str] = []
    if match.get("Version") != version:
        problems.append(f"feed names version {match.get('Version')!r} instead of {version}")
    if isinstance(match.get("Size"), bool) or match.get("Size") != size:
        problems.append(f"feed names size {match.get('Size')!r} instead of {size}")
    got_sha256 = match.get("SHA256")
    if not isinstance(got_sha256, str) or got_sha256.lower() != sha256.lower():
        problems.append("feed SHA256 does not match the package")
    if "SHA1" in match and match.get("SHA1") is not None:
        got_sha1 = match.get("SHA1")
        if not isinstance(got_sha1, str) or got_sha1.lower() != sha1.lower():
            problems.append("feed SHA1 does not match the package")
    return problems


@dataclass(frozen=True)
class ReleaseFile:
    name: str
    path: pathlib.Path
    size: int
    sha256: str
    sha1: str = ""


def file_digests(path: pathlib.Path) -> tuple[int, str, str]:
    size = 0
    sha256 = hashlib.sha256()
    sha1 = hashlib.sha1()
    with open(path, "rb") as source:
        while True:
            chunk = source.read(1 << 20)
            if not chunk:
                break
            size += len(chunk)
            sha256.update(chunk)
            sha1.update(chunk)
    return size, sha256.hexdigest(), sha1.hexdigest()


def inspect_release_dir(release_dir: pathlib.Path, version: str) -> list[ReleaseFile]:
    release_dir = pathlib.Path(release_dir)
    if not release_dir.is_dir():
        raise ReleaseError(f"{release_dir} does not exist")
    names = sorted(os.listdir(release_dir))
    problems = release_names_problems(names, version)
    if problems:
        raise ReleaseError(f"{release_dir}: " + "; ".join(problems))
    files: list[ReleaseFile] = []
    for name in release_file_names(version):
        path = release_dir / name
        if not path.is_file():
            raise ReleaseError(f"{path} is not a file")
        size, sha256, sha1 = file_digests(path)
        files.append(ReleaseFile(name, path, size, sha256, sha1))
    by_name = {f.name: f for f in files}
    package = by_name[f"MKVToolkit-{version}-full.nupkg"]
    feed_path = release_dir / "releases.win.json"
    try:
        feed = json.loads(feed_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseError(f"could not read {feed_path.name}: {error}")
    problems = feed_problems(feed, version, package.name, package.size, package.sha256, package.sha1)
    if problems:
        raise ReleaseError(f"{feed_path.name}: " + "; ".join(problems))
    try:
        with zipfile.ZipFile(package.path) as archive:
            archive_names = archive.namelist()
    except (OSError, zipfile.BadZipFile) as error:
        raise ReleaseError(f"{package.name} is not a readable package: {error}")
    problems = licence_problems(archive_names)
    if problems:
        raise ReleaseError(f"{package.name}: " + "; ".join(problems))
    return files


class Git:
    def __init__(self, root: pathlib.Path = ROOT):
        self.root = pathlib.Path(root)

    def run(
        self,
        args: list[str],
        *,
        check: bool = True,
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        try:
            proc = subprocess.run(
                ["git", *args],
                cwd=str(self.root),
                input=input_text,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except OSError as error:
            raise ReleaseError(f"could not run git: {error}")
        if check and proc.returncode != 0:
            detail = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
            raise ReleaseError(f"git {' '.join(args)} failed: {detail}")
        return proc

    def status_porcelain(self) -> str:
        return self.run(["status", "--porcelain"]).stdout

    def current_branch(self) -> str:
        return self.run(["branch", "--show-current"]).stdout.strip()

    def config_value(self, key: str) -> str | None:
        proc = self.run(["config", "--get", key], check=False)
        if proc.returncode != 0:
            return None
        return proc.stdout.strip()

    def head(self) -> str:
        return self.run(["rev-parse", "HEAD"]).stdout.strip()

    def tag_exists(self, tag: str) -> bool:
        proc = self.run(["rev-parse", "-q", "--verify", f"refs/tags/{tag}"], check=False)
        return proc.returncode == 0

    def tag_commit(self, tag: str) -> str:
        return self.run(["rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"]).stdout.strip()

    def last_tag(self, exclude: str | None = None) -> str | None:
        args = ["describe", "--tags", "--abbrev=0"]
        if exclude:
            args.append(f"--exclude={exclude}")
        args.append("HEAD")
        proc = self.run(args, check=False)
        if proc.returncode != 0:
            return None
        return proc.stdout.strip() or None

    def commits_since(self, ref: str | None) -> list[Commit]:
        args = ["log", f"--format={GIT_LOG_FORMAT}"]
        args.append(f"{ref}..HEAD" if ref else "HEAD")
        return parse_commits(self.run(args).stdout)

    def is_ancestor(self, ancestor: str, descendant: str) -> bool:
        proc = self.run(["merge-base", "--is-ancestor", ancestor, descendant], check=False)
        if proc.returncode == 0:
            return True
        if proc.returncode == 1:
            return False
        detail = proc.stderr.strip() or f"exit {proc.returncode}"
        raise ReleaseError(
            f"git merge-base --is-ancestor {ancestor} {descendant} failed: {detail}"
        )

    def create_tag(self, tag: str) -> None:
        self.run(["tag", tag, "HEAD"])

    def push_atomic(self, tag: str) -> None:
        self.run(["push", "--atomic", "origin", "main", f"refs/tags/{tag}"])

    def credential_fill(self, host: str = GITHUB_HOST) -> str:
        proc = self.run(
            ["credential", "fill"],
            check=False,
            input_text=f"protocol=https\nhost={host}\n\n",
        )
        if proc.returncode != 0:
            raise ReleaseError(f"git credential fill failed for https://{host}")
        token = None
        for line in proc.stdout.splitlines():
            if line.startswith("password="):
                token = line[len("password="):]
        if not token:
            raise ReleaseError(f"git credential fill gave no password for https://{host}")
        return token


def check_preflight(
    root: pathlib.Path,
    version: str,
    git: Git,
    *,
    for_publish: bool,
) -> None:
    require_version(version)
    dirty = git.status_porcelain()
    if dirty.strip():
        first = dirty.strip().splitlines()[0]
        count = len(dirty.strip().splitlines())
        more = f" and {count - 1} more" if count > 1 else ""
        raise fail(
            "Working tree check",
            f"the working tree is not clean: {first}{more}",
            [],
            "commit or stash the changes and run the command again.",
        )
    branch = git.current_branch()
    if branch != "main":
        raise fail(
            "Branch check",
            f"the current branch is {branch or '<detached>'} instead of main",
            [],
            "switch to main and run the command again.",
        )
    update_path = root / "app" / "update.blood"
    try:
        update_source = update_path.read_text(encoding="utf-8")
    except OSError as error:
        raise fail(
            "Version check",
            f"cannot read app/update.blood: {error}",
            [],
            "restore app/update.blood and run the command again.",
        )
    have = app_version(update_source)
    if have != version:
        raise fail(
            "Version check",
            f"APP_VERSION in app/update.blood is {have or '<missing>'} instead of {version}",
            [],
            "set APP_VERSION in app/update.blood to the release version and commit it, then run again.",
        )
    readme_path = root / "README.md"
    try:
        readme_text = readme_path.read_text(encoding="utf-8")
    except OSError as error:
        raise fail(
            "Version check",
            f"cannot read README.md: {error}",
            [],
            "restore README.md and run the command again.",
        )
    problem = readme_problem(readme_text, version)
    if problem:
        raise fail(
            "Version check",
            problem,
            [],
            "update the version in README.md and commit it, then run again.",
        )
    name = git.config_value("user.name") or ""
    email = git.config_value("user.email") or ""
    problems = git_config_problems(name, email)
    if problems:
        raise fail(
            "Git config check",
            "; ".join(problems),
            [],
            "set git config user.name and a no-reply user.email, then run again.",
        )
    tag = f"v{version}"
    tag_present = git.tag_exists(tag)
    if tag_present:
        where = git.tag_commit(tag)
        if not for_publish:
            raise fail(
                "Tag check",
                f"tag {tag} already exists",
                [],
                "choose the next version and update APP_VERSION and README.md, then run again.",
            )
        head = git.head()
        if where.lower() != head.lower():
            raise fail(
                "Tag check",
                f"tag {tag} exists on {where[:12]} instead of HEAD {head[:12]}",
                [],
                f"delete the wrong tag with 'git tag -d {tag}', then run again.",
            )
    previous = git.last_tag(exclude=tag if tag_present else None)
    commits = git.commits_since(previous)
    problems = commit_problems(commits, name, email)
    if problems:
        raise fail(
            "Commit check",
            f"commits since {previous or 'the start'} do not meet the release rules:\n  "
            + "\n  ".join(problems),
            [],
            "rewrite those commits so author and committer use the configured no-reply address "
            "and no commit has a Co-Authored-By line, then run again.",
        )


def find_git_bash() -> str:
    path = GIT_BASH if os.name == "nt" else pathlib.Path("/bin/bash")
    if not path.is_file():
        raise ReleaseError(f"Git's bash was not found at {path}")
    return str(path)


def build_release(root: pathlib.Path, version: str, skip_build: bool) -> list[str]:
    work = root / "dist" / version
    if skip_build:
        print(f"Using the files already in dist/{version} (--skip-build).")
        return [f"the existing dist/{version} was used (--skip-build)"]
    try:
        bash = find_git_bash()
    except ReleaseError as error:
        raise fail(
            "tools/check.sh",
            str(error),
            [],
            "install Git for Windows so its bash is at "
            r"C:\Program Files\Git\bin\bash.exe, then run the command again.",
        )
    done: list[str] = []
    print(f"Running {bash} tools/check.sh")
    try:
        code = subprocess.run([bash, "tools/check.sh"], cwd=str(root)).returncode
    except OSError as error:
        raise fail(
            "tools/check.sh",
            f"could not start: {error}",
            done,
            "fix the bash or checkout problem and run the command again.",
        )
    if code != 0:
        raise fail(
            "tools/check.sh",
            f"exited with status {code}",
            done,
            "fix the failure shown above and run the command again.",
        )
    done.append("tools/check.sh passed")
    if work.exists() or work.is_symlink():
        if work.is_dir() and not work.is_symlink():
            shutil.rmtree(work)
        else:
            work.unlink()
        print(f"Removed the old dist/{version} before building.")
    print(f"Running {bash} tools/pack.sh {version} dist/{version}")
    try:
        code = subprocess.run(
            [bash, "tools/pack.sh", version, f"dist/{version}"],
            cwd=str(root),
        ).returncode
    except OSError as error:
        raise fail(
            "tools/pack.sh",
            f"could not start: {error}",
            done,
            "fix the bash or checkout problem and run the command again.",
        )
    if code != 0:
        raise fail(
            "tools/pack.sh",
            f"exited with status {code}",
            done,
            "fix the failure shown above and run the command again.",
        )
    done.append(f"tools/pack.sh built dist/{version}")
    return done


def ask_confirmation(version: str, input_fn=input, out=sys.stdout) -> None:
    out.write(f"Type {version} to publish: ")
    out.flush()
    try:
        typed = input_fn()
    except EOFError:
        raise ReleaseError("nothing was typed")
    if typed.strip() != version:
        raise ReleaseError(f"typed {typed.strip() or 'nothing'} instead of {version}")


def print_dry_run(
    version: str,
    files: list[ReleaseFile],
    notes_path: str | None,
    *,
    out=sys.stdout,
) -> None:
    tag = f"v{version}"
    notes_description = (
        f"the notes from {notes_path} plus the line \"{UNSIGNED_LINE}\""
        if notes_path
        else f"the line \"{UNSIGNED_LINE}\""
    )
    out.write(f"Release {version} is ready in dist/{version}/release:\n")
    for item in files:
        out.write(f"  {item.name} ({item.size} bytes, SHA-256 {item.sha256})\n")
    out.write("What `--publish` would do:\n")
    out.write(f"  1. Ask you to type {version} again (unless --yes is given).\n")
    out.write("  2. Check that origin/main is an ancestor of HEAD.\n")
    out.write(f"  3. Tag the commit {tag} (or reuse {tag} if it is already on HEAD).\n")
    out.write(f"  4. Push main and {tag} together with git push --atomic.\n")
    out.write(
        f"  5. Find or create the draft GitHub release {tag} for {REPO} with "
        f"{notes_description}.\n"
    )
    out.write("  6. Upload the three files (existing matching files are kept).\n")
    out.write("  7. Compare the size and SHA-256 GitHub reports for each file.\n")
    out.write("  8. Publish the release as the latest.\n")
    out.write("  9. Download the three files without credentials and compare their SHA-256.\n")
    out.write("Nothing was tagged, pushed, uploaded or published. To publish, run:\n")
    suffix = " --publish" + (f" --notes \"{notes_path}\"" if notes_path else "")
    out.write(f"  python tools/release.py {version}{suffix}\n")
    out.flush()


def token_url_problem(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https":
        return f"refusing to send the GitHub token over a non-https URL: {url}"
    if parts.hostname not in TOKEN_HOSTS:
        return f"refusing to send the GitHub token to {parts.hostname or 'that host'}"
    if parts.username is not None or parts.password is not None:
        return f"refusing to send the GitHub token to a URL with a user name: {url}"
    if parts.port not in (None, 443):
        return f"refusing to send the GitHub token to a non-standard port: {url}"
    return ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _github_message(body: bytes) -> str:
    try:
        parsed = json.loads(body.decode("utf-8", "replace"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        parsed = None
    if isinstance(parsed, dict) and isinstance(parsed.get("message"), str) and parsed["message"]:
        return parsed["message"][:300]
    text = body.decode("utf-8", "replace").strip()
    return text[:200] if text else "no message"


class Http:
    def __init__(self, timeout: float = 120.0):
        self.timeout = timeout

    def _send(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        data: bytes | None,
        *,
        allow_redirects: bool,
        secret: str | None = None,
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        if allow_redirects:
            opener = urllib.request.build_opener()
        else:
            opener = urllib.request.build_opener(_NoRedirect())
        try:
            with opener.open(request, timeout=self.timeout) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            body = b""
            try:
                body = error.read(4096)
            except Exception:
                pass
            if 300 <= error.code < 400:
                location = error.headers.get("Location", "") if error.headers else ""
                message = (
                    f"GitHub answered with a redirect (HTTP {error.code}) to "
                    f"{location or 'another address'}; release.py does not follow "
                    "redirects with the token."
                )
                raise ReleaseError(redact(message, secret))
            message = (
                f"GitHub {method} {url} failed with HTTP {error.code}: "
                f"{_github_message(body)}"
            )
            raise ReleaseError(redact(message, secret))
        except urllib.error.URLError as error:
            message = f"Could not reach GitHub for {method} {url}: {error.reason}"
            raise ReleaseError(redact(message, secret))
        except (TimeoutError, OSError) as error:
            message = f"GitHub request {method} {url} failed: {error}"
            raise ReleaseError(redact(message, secret))

    def request_json(
        self,
        method: str,
        url: str,
        token: str,
        payload: object | None = None,
        expect: tuple[int, ...] = (200, 201),
    ) -> object | None:
        problem = token_url_problem(url)
        if problem:
            raise ReleaseError(problem)
        if not token:
            raise ReleaseError("No GitHub token was provided.")
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "MKVToolkit-release",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        data: bytes | None = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        try:
            status, body = self._send(
                method,
                url,
                headers,
                data,
                allow_redirects=False,
                secret=token,
            )
        except ReleaseError as error:
            raise ReleaseError(redact(str(error), token))
        if status not in expect:
            raise ReleaseError(
                redact(f"GitHub {method} {url} answered with unexpected HTTP {status}", token)
            )
        if not body:
            return None
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ReleaseError(redact(f"GitHub returned invalid JSON from {url}", token))

    def upload_asset(self, url: str, token: str, path: str) -> object | None:
        problem = token_url_problem(url)
        if problem:
            raise ReleaseError(problem)
        if not token:
            raise ReleaseError("No GitHub token was provided.")
        try:
            data = pathlib.Path(path).read_bytes()
        except OSError as error:
            raise ReleaseError(f"Could not read {path}: {error}")
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(data)),
            "User-Agent": "MKVToolkit-release",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        try:
            status, body = self._send(
                "POST",
                url,
                headers,
                data,
                allow_redirects=False,
                secret=token,
            )
        except ReleaseError as error:
            raise ReleaseError(redact(str(error), token))
        if status not in (200, 201):
            raise ReleaseError(
                redact(f"GitHub upload {url} answered with unexpected HTTP {status}", token)
            )
        if not body:
            return None
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ReleaseError(redact(f"GitHub returned invalid JSON for upload {url}", token))

    def download_digest(self, url: str) -> tuple[int, str]:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or parts.hostname != GITHUB_HOST:
            raise ReleaseError(
                f"Refusing to download from {parts.hostname or 'that address'}; "
                f"expected https://{GITHUB_HOST}."
            )
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/octet-stream", "User-Agent": "MKVToolkit-release"},
            method="GET",
        )
        opener = urllib.request.build_opener()
        try:
            with opener.open(request, timeout=self.timeout) as response:
                final = urllib.parse.urlsplit(response.geturl())
                if final.scheme != "https":
                    raise ReleaseError(f"Download redirected to a non-https address: {response.geturl()}")
                digest = hashlib.sha256()
                total = 0
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    total += len(chunk)
                    digest.update(chunk)
                return total, digest.hexdigest()
        except urllib.error.HTTPError as error:
            if 300 <= error.code < 400:
                location = error.headers.get("Location", "") if error.headers else ""
                raise ReleaseError(
                    f"Download of {url} redirected to {location or 'another address'} too often"
                )
            raise ReleaseError(f"Downloading {url} failed with HTTP {error.code}")
        except urllib.error.URLError as error:
            raise ReleaseError(f"Could not reach GitHub to download {url}: {error.reason}")
        except (TimeoutError, OSError) as error:
            raise ReleaseError(f"Download of {url} failed: {error}")


def _find_release(http: Http, token: str, tag: str) -> dict | None:
    page = 1
    while page <= 50:
        releases = http.request_json(
            "GET", f"{API_ROOT}/releases?per_page=100&page={page}", token
        )
        if not isinstance(releases, list):
            raise ReleaseError("GitHub returned an unexpected list of releases")
        for release in releases:
            if isinstance(release, dict) and release.get("tag_name") == tag:
                return release
        if len(releases) < 100:
            return None
        page += 1
    raise ReleaseError("GitHub returned too many pages of releases")


def _release_assets(http: Http, token: str, release_id: int) -> list[dict]:
    assets: list[dict] = []
    page = 1
    while page <= 50:
        part = http.request_json(
            "GET",
            f"{API_ROOT}/releases/{release_id}/assets?per_page=100&page={page}",
            token,
        )
        if not isinstance(part, list):
            raise ReleaseError("GitHub returned an unexpected list of release files")
        assets.extend(item for item in part if isinstance(item, dict))
        if len(part) < 100:
            return assets
        page += 1
    raise ReleaseError("GitHub returned too many pages of release files")


def _asset_sha256(asset: dict) -> str | None:
    digest = asset.get("digest")
    if not isinstance(digest, str) or not digest:
        return None
    if digest.lower().startswith("sha256:"):
        value = digest[7:].lower()
    elif len(digest) == 64 and all(c in "0123456789abcdefABCDEF" for c in digest):
        value = digest.lower()
    else:
        return None
    return value


def _asset_matches(asset: dict, item: ReleaseFile) -> tuple[bool, str]:
    size = asset.get("size")
    if isinstance(size, bool) or size != item.size:
        return False, f"GitHub reports size {size!r} instead of {item.size}"
    digest = _asset_sha256(asset)
    if digest is None:
        return False, "GitHub did not report a SHA-256 digest"
    if digest != item.sha256.lower():
        return False, f"GitHub reports SHA-256 {digest} instead of {item.sha256}"
    return True, ""


def publish_release(
    version: str,
    files: list[ReleaseFile],
    notes_text: str | None,
    token: str,
    git: Git,
    http: Http,
    *,
    already_done: list[str] | tuple[str, ...] = (),
) -> None:
    progress = list(already_done)

    def die(step: str, reason: str, how: str) -> None:
        raise fail(step, redact(reason, token), progress, how)

    try:
        ancestor = git.is_ancestor("origin/main", "HEAD")
    except ReleaseError as error:
        die(
            "Checking origin/main",
            str(error),
            "fetch or fix origin/main, then run the same command with --publish again.",
        )
    if not ancestor:
        die(
            "Checking origin/main",
            "origin/main is not an ancestor of HEAD",
            "fetch origin/main and merge or rebase it into main, then run the same command again.",
        )

    tag = f"v{version}"
    body = compose_notes(notes_text)
    continue_publish = (
        f"fix the problem and run the same command with --publish "
        f"(and --skip-build if dist/{version} is already built) again; "
        "the existing tag, draft release and uploaded files are reused."
    )

    try:
        head = git.head()
    except ReleaseError as error:
        die("Reading HEAD", str(error), "fix the git repository and run again.")
    try:
        tag_present = git.tag_exists(tag)
        tag_at = git.tag_commit(tag) if tag_present else None
    except ReleaseError as error:
        die("Reading the tag", str(error), continue_publish)
    if tag_present:
        if tag_at.lower() != head.lower():
            die(
                "Tagging",
                f"tag {tag} already points at {tag_at[:12]} instead of HEAD {head[:12]}",
                f"delete the wrong tag with 'git tag -d {tag}' (and remove it from the "
                "remote if needed), then run again.",
            )
        progress.append(f"tag {tag} already exists on {head[:12]}")
    else:
        try:
            git.create_tag(tag)
        except ReleaseError as error:
            die("Tagging", str(error), continue_publish)
        progress.append(f"created tag {tag} on {head[:12]}")

    try:
        git.push_atomic(tag)
    except ReleaseError as error:
        die(
            "Pushing",
            str(error),
            "fix the push problem and run the same command again; the local tag is kept "
            "and main and the tag are pushed together atomically.",
        )
    progress.append(f"pushed main and {tag} together atomically")

    try:
        release = _find_release(http, token, tag)
    except ReleaseError as error:
        die("Looking for a GitHub release", str(error), continue_publish)
    if release is None:
        payload = {
            "tag_name": tag,
            "name": f"MKV Toolkit {version}",
            "body": body,
            "draft": True,
            "prerelease": False,
            "generate_release_notes": False,
        }
        try:
            release = http.request_json("POST", f"{API_ROOT}/releases", token, payload)
        except ReleaseError as error:
            die("Creating the draft release", str(error), continue_publish)
        if not isinstance(release, dict) or not isinstance(release.get("id"), int):
            die(
                "Creating the draft release",
                "GitHub did not return a release id",
                continue_publish,
            )
        progress.append(f"created draft release {tag} on GitHub")
    else:
        rid = release.get("id")
        if not isinstance(rid, int) or isinstance(rid, bool):
            die(
                "Reading the GitHub release",
                "GitHub did not return a release id",
                continue_publish,
            )
        if release.get("draft"):
            if release.get("body") != body:
                try:
                    updated = http.request_json(
                        "PATCH", f"{API_ROOT}/releases/{rid}", token, {"body": body}
                    )
                except ReleaseError as error:
                    die("Updating the draft release notes", str(error), continue_publish)
                if isinstance(updated, dict) and isinstance(updated.get("id"), int):
                    release = updated
            progress.append(f"reused draft release {tag} on GitHub")
        else:
            progress.append(f"release {tag} already exists and is published")

    release_id = release["id"]
    try:
        assets = _release_assets(http, token, release_id)
    except ReleaseError as error:
        die("Listing the release files", str(error), continue_publish)
    existing: dict[str, dict] = {}
    for asset in assets:
        name = asset.get("name")
        if isinstance(name, str):
            existing[name] = asset

    upload_base = f"{UPLOAD_ROOT}/releases/{release_id}/assets"
    for item in files:
        if item.name in existing:
            ok, reason = _asset_matches(existing[item.name], item)
            if not ok:
                die(
                    "Uploading files",
                    f"{item.name} is already on the release but {reason}",
                    f"delete the wrong {item.name} asset from the release at {RELEASE_PAGE} "
                    "and run the same command again; existing matching files are skipped.",
                )
            progress.append(f"{item.name} was already uploaded and matches")
            continue
        url = f"{upload_base}?name={urllib.parse.quote(item.name, safe='')}"
        try:
            uploaded = http.upload_asset(url, token, str(item.path))
        except ReleaseError as error:
            die("Uploading files", f"{item.name}: {error}", continue_publish)
        if isinstance(uploaded, dict):
            existing[item.name] = uploaded
        progress.append(f"uploaded {item.name}")

    try:
        assets = _release_assets(http, token, release_id)
    except ReleaseError as error:
        die("Checking GitHub's file reports", str(error), continue_publish)
    by_name = {
        asset["name"]: asset
        for asset in assets
        if isinstance(asset.get("name"), str)
    }
    problems: list[str] = []
    for item in files:
        asset = by_name.get(item.name)
        if asset is None:
            problems.append(f"{item.name} is missing")
            continue
        ok, reason = _asset_matches(asset, item)
        if not ok:
            problems.append(f"{item.name}: {reason}")
    if problems:
        die(
            "Checking GitHub's file reports",
            "; ".join(problems),
            f"look at the release at {RELEASE_PAGE}, delete any wrong asset and run the "
            "same command again to upload anything missing; existing matching files are skipped.",
        )
    progress.append("GitHub reported the right size and SHA-256 for all three files")

    try:
        published = http.request_json(
            "PATCH",
            f"{API_ROOT}/releases/{release_id}",
            token,
            {"draft": False, "prerelease": False, "make_latest": "true"},
        )
    except ReleaseError as error:
        die(
            "Publishing the release",
            str(error),
            "fix the problem and run the same command again; the draft release and its "
            "files are kept and it will be published as the latest release.",
        )
    if isinstance(published, dict) and published.get("draft") is True:
        die(
            "Publishing the release",
            "GitHub reported the release is still a draft",
            "run the same command again; the draft release and its files are kept.",
        )
    progress.append(f"published release {tag} as the latest")

    for item in files:
        url = (
            f"https://github.com/{REPO}/releases/download/"
            f"{urllib.parse.quote(tag, safe='')}/{urllib.parse.quote(item.name, safe='')}"
        )
        try:
            size, sha256 = http.download_digest(url)
        except ReleaseError as error:
            die(
                "Checking the published downloads",
                f"{item.name}: {error}",
                f"the release {tag} is published. Check {RELEASE_PAGE}, or run the same "
                "command again to verify the downloads again.",
            )
        if size != item.size or sha256.lower() != item.sha256.lower():
            die(
                "Checking the published downloads",
                f"{item.name} differs: got {size} bytes and SHA-256 {sha256}, "
                f"expected {item.size} bytes and {item.sha256}",
                f"the release {tag} is published. Check or delete the release at "
                f"{RELEASE_PAGE}, then publish again or run the same command to verify again.",
            )
    progress.append("the three downloads match their local SHA-256 values")


def run(argv: list[str] | None = None, *, root: pathlib.Path = ROOT) -> int:
    configure_streams()
    parser = argparse.ArgumentParser(
        prog="release.py",
        description="Build and check an MKV Toolkit release → publish it only with --publish.",
    )
    parser.add_argument("version", help="release version, for example 0.3.0")
    parser.add_argument("--skip-build", action="store_true", help="use dist/VERSION already built")
    parser.add_argument("--publish", action="store_true", help="tag, push and publish on GitHub")
    parser.add_argument("--yes", action="store_true", help="do not ask to type the version again")
    parser.add_argument("--notes", metavar="FILE", help="UTF-8 release notes file for --publish")
    args = parser.parse_args(argv)
    version = args.version
    token: str | None = None
    try:
        require_version(version)
        git = Git(root)
        notes_text: str | None = None
        if args.notes:
            try:
                notes_text = pathlib.Path(args.notes).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as error:
                raise fail(
                    "Reading the notes file",
                    str(error),
                    [],
                    f"fix the notes file {args.notes} and run the command again.",
                )
        try:
            check_preflight(root, version, git, for_publish=args.publish)
        except ReleaseError as error:
            if "Already done:" in str(error):
                raise
            raise fail(
                "Preflight check",
                str(error),
                [],
                "fix the repository problem shown above and run the command again.",
            )
        done = build_release(root, version, args.skip_build)
        release_dir = root / "dist" / version / "release"
        try:
            files = inspect_release_dir(release_dir, version)
        except ReleaseError as error:
            raise fail(
                "Checking the release files",
                str(error),
                done,
                "fix the build or the files in dist/VERSION/release and run again "
                "(with --skip-build to keep the existing dist).",
            )
        if not args.publish:
            print_dry_run(version, files, args.notes)
            return 0
        if not args.yes:
            try:
                ask_confirmation(version)
            except ReleaseError as error:
                raise fail(
                    "Publishing confirmation",
                    str(error),
                    done,
                    f"run the command again with --publish and type {version}, or use --yes.",
                )
        try:
            token = git.credential_fill(GITHUB_HOST)
        except ReleaseError as error:
            raise fail(
                "Reading the GitHub token",
                str(error),
                done
                + [
                    f"dist/{version}/release is built and checked; "
                    "nothing was tagged, pushed or published"
                ],
                "configure git credentials for https://github.com (git credential fill must "
                "return a token as the password), then run the same command with --publish again.",
            )
        publish_release(
            version,
            files,
            notes_text,
            token,
            git,
            Http(),
            already_done=done + [f"checked dist/{version}/release"],
        )
        return 0
    except ReleaseError as error:
        text = redact(str(error), token)
        if "Already done:" not in text:
            text = str(
                fail(
                    "Release check",
                    text,
                    [],
                    "fix the problem shown above and run the command again.",
                )
            )
        sys.stderr.write(f"release.py: {text}\n")
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("release.py: interrupted; see the steps above for what was already done.\n")
        return 130
    except Exception as error:
        sys.stderr.write(
            f"release.py: unexpected error: {redact(f'{type(error).__name__}: {error}', token)}\n"
        )
        return 1


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
