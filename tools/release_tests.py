"""Tests for tools/release.py.  Run with: python tools/release_tests.py"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import zipfile

import release


class VersionTests(unittest.TestCase):
    def test_version_must_be_numeric_and_dotted(self):
        self.assertEqual(release.version_problem("0.3.0"), "")
        self.assertEqual(release.version_problem("1.2"), "")
        for bad in ("", "v0.3.0", "0.3.0-beta", "0.3.0/../x", "0.3.0 beta", "abc"):
            self.assertNotEqual(release.version_problem(bad), "", bad)

    def test_app_version_reads_the_constant(self):
        source = 'namespace app\npub const APP_VERSION: str = "0.3.0"\n'
        self.assertEqual(release.app_version(source), "0.3.0")
        self.assertIsNone(release.app_version("pub const OTHER: str = \"0.3.0\"\n"))


class ReadmeVersionTests(unittest.TestCase):
    SAMPLE = (
        'python tools/finish.py out/mkvtoolkit.exe "MKV Toolkit" "0.3.0"\n'
        "python tools/release.py 0.3.0\n"
        "bash tools/pack.sh 0.3.0 dist/0.3.0\n"
        "`dist/0.3.0/release` holds `MKVToolkit-0.3.0-full.nupkg`.\n"
        "A file written by version 0.1.0 is still read.\n"
    )

    def test_readme_versions_extracts_only_release_versions(self):
        self.assertEqual(release.readme_versions(self.SAMPLE), ["0.3.0"])
        self.assertEqual(release.readme_problem(self.SAMPLE, "0.3.0"), "")

    def test_readme_version_mismatch_is_reported(self):
        problem = release.readme_problem(self.SAMPLE, "0.4.0")
        self.assertIn("0.3.0", problem)
        self.assertIn("0.4.0", problem)
        self.assertNotEqual(release.readme_problem("no versions here", "0.3.0"), "")

    def test_repository_readme_and_update_blood_agree(self):
        # The release script checks this before every build.
        root = pathlib.Path(release.__file__).resolve().parent.parent
        update = (root / "app" / "update.blood").read_text(encoding="utf-8")
        readme = (root / "README.md").read_text(encoding="utf-8")
        version = release.app_version(update)
        self.assertIsNotNone(version)
        self.assertEqual(release.readme_problem(readme, version), "")


class CommitRuleTests(unittest.TestCase):
    def test_no_reply_addresses(self):
        self.assertTrue(release.no_reply("31373923+stefvvn@users.noreply.github.com"))
        self.assertTrue(release.no_reply("noreply@github.com"))
        self.assertFalse(release.no_reply("someone@gmail.com"))
        self.assertFalse(release.no_reply("x@notnoreply.com"))
        self.assertFalse(release.no_reply(""))
        self.assertFalse(release.no_reply("a b@users.noreply.github.com"))

    def test_git_config_problems(self):
        self.assertEqual(
            release.git_config_problems("Stefan", "31373923+stefvvn@users.noreply.github.com"),
            [],
        )
        self.assertTrue(release.git_config_problems("", "a@users.noreply.github.com"))
        self.assertTrue(release.git_config_problems("Stefan", ""))
        self.assertTrue(release.git_config_problems("Stefan", "a@gmail.com"))

    def test_parse_commits_keeps_multiline_messages(self):
        record = "\x1f".join([
            "a" * 40,
            "Name",
            "1+name@users.noreply.github.com",
            "Name",
            "1+name@users.noreply.github.com",
            "Title\n\nBody line\nCo-Authored-By: Bot <bot@example.com>",
        ]) + "\x1e"
        commits = release.parse_commits(record + "\n" + record.replace("a" * 40, "b" * 40))
        self.assertEqual(len(commits), 2)
        self.assertEqual(commits[0].hash, "a" * 40)
        self.assertIn("Body line", commits[0].message)
        self.assertEqual(commits[1].hash, "b" * 40)

    def test_commit_problems_finds_identity_and_coauthor(self):
        good = release.Commit(
            "a" * 40,
            "Stefan",
            "1+stef@users.noreply.github.com",
            "Stefan",
            "1+stef@users.noreply.github.com",
            "A plain message\n",
        )
        self.assertEqual(
            release.commit_problems([good], "Stefan", "1+stef@users.noreply.github.com"),
            [],
        )
        wrong_author = release.Commit(
            good.hash, "Other", "o@example.com", good.committer_name,
            good.committer_email, "msg",
        )
        wrong_committer = release.Commit(
            good.hash, good.author_name, good.author_email, "Other",
            "o@example.com", "msg",
        )
        coauthor = release.Commit(
            good.hash, good.author_name, good.author_email, good.committer_name,
            good.committer_email, "msg\n\n  co-authored-by: Tool <tool@example.com>\n",
        )
        problems = release.commit_problems(
            [wrong_author, wrong_committer, coauthor],
            "Stefan",
            "1+stef@users.noreply.github.com",
        )
        text = "\n".join(problems)
        self.assertIn("author Other", text)
        self.assertIn("committer Other", text)
        self.assertIn("Co-Authored-By", text)
        self.assertTrue(release.commit_problems([good], "Stefan", "a@gmail.com"))


class NotesTests(unittest.TestCase):
    def test_compose_notes_adds_unsigned_line(self):
        self.assertEqual(
            release.compose_notes(" Fix the sound.\n\nKeep focus. \n"),
            "Fix the sound.\n\nKeep focus.\n\nThis update is unsigned.\n",
        )
        self.assertEqual(release.compose_notes(None), "This update is unsigned.\n")
        self.assertEqual(release.compose_notes("  \n"), "This update is unsigned.\n")


class FeedAndPackageTests(unittest.TestCase):
    def setUp(self):
        self.version = "0.3.0"
        self.package = "MKVToolkit-0.3.0-full.nupkg"
        self.feed = {
            "Assets": [{
                "PackageId": "MKVToolkit",
                "Version": self.version,
                "Type": "Full",
                "FileName": self.package,
                "SHA1": "1" * 40,
                "SHA256": "a" * 64,
                "Size": 1234,
            }]
        }

    def test_feed_problems_accepts_a_good_feed(self):
        self.assertEqual(
            release.feed_problems(self.feed, self.version, self.package, 1234, "a" * 64, "1" * 40),
            [],
        )
        no_sha1 = copy.deepcopy(self.feed)
        del no_sha1["Assets"][0]["SHA1"]
        self.assertEqual(
            release.feed_problems(no_sha1, self.version, self.package, 1234, "a" * 64, "1" * 40),
            [],
        )

    def test_feed_problems_finds_version_size_and_hashes(self):
        wrong = copy.deepcopy(self.feed)
        wrong["Assets"][0].update({
            "Version": "0.2.9", "Size": 999, "SHA256": "b" * 64, "SHA1": "2" * 40,
        })
        problems = release.feed_problems(
            wrong, self.version, self.package, 1234, "a" * 64, "1" * 40
        )
        text = " ".join(problems)
        self.assertIn("version", text)
        self.assertIn("size", text)
        self.assertIn("SHA256", text)
        self.assertIn("SHA1", text)
        self.assertTrue(
            release.feed_problems({}, self.version, self.package, 1234, "a" * 64, "1" * 40)
        )
        self.assertTrue(
            release.feed_problems(
                {"Assets": []}, self.version, self.package, 1234, "a" * 64, "1" * 40
            )
        )

    def test_licence_problems_looks_in_any_folder(self):
        self.assertEqual(
            release.licence_problems(["mkvtoolkit.exe", "LICENSE", "sub/LICENSE-THIRD-PARTY.md"]),
            [],
        )
        problems = release.licence_problems(["mkvtoolkit.exe", "LICENSE/"])
        self.assertEqual(len(problems), 2)
        self.assertIn("LICENSE-THIRD-PARTY.md", " ".join(problems))

    def test_release_names_are_exact(self):
        names = release.release_file_names(self.version)
        self.assertEqual(
            release.release_names_problems(names, self.version),
            [],
        )
        self.assertTrue(release.release_names_problems(names[:-1], self.version))
        self.assertTrue(
            release.release_names_problems(names + ["extra.txt"], self.version)
        )


class InspectReleaseTests(unittest.TestCase):
    def _make(self, root, *, feed_version="0.3.0", licences=("LICENSE", "LICENSE-THIRD-PARTY.md"),
              extra=False, feed_sha=None):
        version = "0.3.0"
        release_dir = pathlib.Path(root) / "release"
        release_dir.mkdir()
        (release_dir / "MKVToolkit-Setup.exe").write_bytes(b"installer")
        package = release_dir / f"MKVToolkit-{version}-full.nupkg"
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("mkvtoolkit.exe", b"program")
            for licence in licences:
                archive.writestr(licence, b"licence text")
        if extra:
            (release_dir / "extra.txt").write_text("x", encoding="utf-8")
        data = package.read_bytes()
        feed = {
            "Assets": [{
                "PackageId": "MKVToolkit",
                "Version": feed_version,
                "Type": "Full",
                "FileName": package.name,
                "SHA1": hashlib.sha1(data).hexdigest(),
                "SHA256": feed_sha or hashlib.sha256(data).hexdigest(),
                "Size": len(data),
            }]
        }
        (release_dir / "releases.win.json").write_text(json.dumps(feed), encoding="utf-8")
        return release_dir

    def test_inspect_accepts_the_three_files(self):
        with tempfile.TemporaryDirectory() as temp:
            release_dir = self._make(temp)
            files = release.inspect_release_dir(release_dir, "0.3.0")
            self.assertEqual([f.name for f in files], release.release_file_names("0.3.0"))
            package = next(f for f in files if f.name.endswith(".nupkg"))
            self.assertEqual(
                package.sha256,
                hashlib.sha256((release_dir / package.name).read_bytes()).hexdigest(),
            )

    def test_inspect_rejects_bad_feed_or_licences_or_extras(self):
        cases = [
            ({"feed_version": "0.2.9"}, "version"),
            ({"feed_sha": "0" * 64}, "SHA256"),
            ({"licences": ("LICENSE",)}, "LICENSE-THIRD-PARTY.md"),
            ({"extra": True}, "unexpected extra.txt"),
        ]
        for options, wanted in cases:
            with self.subTest(options=options), tempfile.TemporaryDirectory() as temp:
                release_dir = self._make(temp, **options)
                with self.assertRaises(release.ReleaseError) as caught:
                    release.inspect_release_dir(release_dir, "0.3.0")
                self.assertIn(wanted, str(caught.exception))


class HttpSafetyTests(unittest.TestCase):
    TOKEN = "ghp_secret_token_value"

    def test_token_url_only_allows_github_api_and_uploads(self):
        self.assertEqual(
            release.token_url_problem("https://api.github.com/repos/a/b/releases"), ""
        )
        self.assertEqual(
            release.token_url_problem("https://uploads.github.com/repos/a/b/releases/1/assets"),
            "",
        )
        for bad in (
            "http://api.github.com/repos/a/b",
            "https://api.github.com.evil.example/repos/a/b",
            "https://github.com/stefvvn/mkvtoolkit",
            "https://user:pass@api.github.com/repos/a/b",
            "https://api.github.com:8443/repos/a/b",
        ):
            self.assertNotEqual(release.token_url_problem(bad), "", bad)

    def test_redirect_request_is_not_followed(self):
        handler = release._NoRedirect()
        self.assertIsNone(
            handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere/")
        )

    def test_redact_removes_token_and_quoted_form(self):
        self.assertEqual(release.redact(f"bad {self.TOKEN}", self.TOKEN), "bad ***")
        self.assertEqual(release.redact("bad abc%2Fdef", "abc/def"), "bad ***")
        self.assertEqual(release.redact("nothing", None), "nothing")


class FakeGit:
    def __init__(self, head="a" * 40):
        self._head = head
        self.tags = {}
        self.create_tag_calls = 0
        self.create_tag_error = None
        self.push_calls = []
        self.push_error = None
        self.push_fail_times = 0
        self.ancestor_result = True
        self.ancestor_error = None
        self.head_error = None
        self.credential = "secret-token"

    def head(self):
        if self.head_error:
            raise release.ReleaseError(self.head_error)
        return self._head

    def tag_exists(self, tag):
        return tag in self.tags

    def tag_commit(self, tag):
        if tag not in self.tags:
            raise release.ReleaseError(f"no tag {tag}")
        return self.tags[tag]

    def create_tag(self, tag):
        if self.create_tag_error:
            raise release.ReleaseError(self.create_tag_error)
        self.create_tag_calls += 1
        self.tags[tag] = self._head

    def is_ancestor(self, ancestor, descendant):
        if self.ancestor_error:
            raise release.ReleaseError(self.ancestor_error)
        return self.ancestor_result

    def push_atomic(self, tag):
        if self.push_fail_times > 0:
            self.push_fail_times -= 1
            raise release.ReleaseError("simulated push failure")
        if self.push_error:
            raise release.ReleaseError(self.push_error)
        self.push_calls.append(tag)

    def credential_fill(self, host=release.GITHUB_HOST):
        return self.credential


class FakePreflightGit:
    def __init__(self):
        self.dirty = ""
        self.branch = "main"
        self.config = {
            "user.name": "Stefan",
            "user.email": "31373923+stefvvn@users.noreply.github.com",
        }
        self.head_hash = "a" * 40
        self.tags = {}
        self.last = "v0.2.2"
        self.commits = []
        self.exclude_seen = None

    def status_porcelain(self):
        return self.dirty

    def current_branch(self):
        return self.branch

    def config_value(self, key):
        return self.config.get(key)

    def head(self):
        return self.head_hash

    def tag_exists(self, tag):
        return tag in self.tags

    def tag_commit(self, tag):
        return self.tags[tag]

    def last_tag(self, exclude=None):
        self.exclude_seen = exclude
        return self.last

    def commits_since(self, ref):
        return list(self.commits)


class PreflightTests(unittest.TestCase):
    VERSION = "0.3.0"

    def make_root(self, temp, version=None):
        version = version or self.VERSION
        root = pathlib.Path(temp)
        (root / "app").mkdir()
        (root / "app" / "update.blood").write_text(
            f'pub const APP_VERSION: str = "{version}"\n', encoding="utf-8"
        )
        (root / "README.md").write_text(
            'python tools/finish.py out/mkvtoolkit.exe "MKV Toolkit" '
            f'"{version}"\n',
            encoding="utf-8",
        )
        return root

    def good_commit(self):
        return release.Commit(
            "a" * 40,
            "Stefan",
            "31373923+stefvvn@users.noreply.github.com",
            "Stefan",
            "31373923+stefvvn@users.noreply.github.com",
            "A change without tool credits.\n",
        )

    def test_preflight_accepts_good_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_root(temp)
            git = FakePreflightGit()
            git.commits = [self.good_commit()]
            release.check_preflight(root, self.VERSION, git, for_publish=False)
            self.assertIsNone(git.exclude_seen)

    def test_preflight_reports_each_rule(self):
        cases = [
            ("dirty", "?? stray.txt", "not clean"),
            ("branch", "feature", "instead of main"),
            ("update", None, "APP_VERSION"),
            ("readme", None, "README.md"),
            ("config", "someone@example.com", "no-reply"),
        ]
        for name, value, wanted in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                root = self.make_root(temp, "0.2.9" if name == "readme" else None)
                if name == "readme":
                    (root / "app" / "update.blood").write_text(
                        'pub const APP_VERSION: str = "0.3.0"\n', encoding="utf-8"
                    )
                git = FakePreflightGit()
                git.commits = [self.good_commit()]
                if name == "dirty":
                    git.dirty = value
                elif name == "branch":
                    git.branch = value
                elif name == "update":
                    (root / "app" / "update.blood").write_text(
                        'pub const APP_VERSION: str = "0.2.9"\n', encoding="utf-8"
                    )
                elif name == "config":
                    git.config["user.email"] = value
                with self.assertRaises(release.ReleaseError) as caught:
                    release.check_preflight(root, self.VERSION, git, for_publish=False)
                text = str(caught.exception)
                self.assertIn(wanted, text)
                self.assertIn("Already done:", text)
                self.assertIn("How to go on:", text)

    def test_preflight_tag_rules_for_dry_run_and_publish(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_root(temp)
            git = FakePreflightGit()
            git.tags["v0.3.0"] = git.head_hash
            with self.assertRaises(release.ReleaseError) as caught:
                release.check_preflight(root, self.VERSION, git, for_publish=False)
            self.assertIn("already exists", str(caught.exception))
            git.commits = [self.good_commit()]
            release.check_preflight(root, self.VERSION, git, for_publish=True)
            self.assertEqual(git.exclude_seen, "v0.3.0")
            git.tags["v0.3.0"] = "b" * 40
            with self.assertRaises(release.ReleaseError) as caught:
                release.check_preflight(root, self.VERSION, git, for_publish=True)
            self.assertIn("instead of HEAD", str(caught.exception))

    def test_preflight_rejects_bad_commits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_root(temp)
            git = FakePreflightGit()
            bad = release.Commit(
                "c" * 40,
                "Other",
                "other@example.com",
                "Other",
                "other@example.com",
                "Body\nCo-Authored-By: Tool <tool@example.com>\n",
            )
            git.commits = [bad]
            with self.assertRaises(release.ReleaseError) as caught:
                release.check_preflight(root, self.VERSION, git, for_publish=False)
            text = str(caught.exception)
            self.assertIn("Commit check", text)
            self.assertIn("Co-Authored-By", text)
            self.assertIn("Already done:", text)


class FakeHttp:
    def __init__(self, local):
        self.local = dict(local)
        self.releases = []
        self.next_release_id = 1
        self.next_asset_id = 1
        self.request_log = []
        self.upload_log = []
        self.download_log = []
        self.create_calls = 0
        self.publish_calls = 0
        self.fail_create_times = 0
        self.fail_publish_times = 0
        self.fail_upload_times = {}
        self.fail_upload_messages = {}
        self.fail_download_times = {}
        self.report_wrong_digest = set()
        self.report_wrong_size = set()
        self.report_no_digest = set()
        self.download_wrong = set()

    @staticmethod
    def _repo_path(url):
        parts = urllib.parse.urlsplit(url)
        prefix = f"/repos/{release.REPO}"
        if not parts.path.startswith(prefix):
            raise AssertionError(url)
        return parts.path[len(prefix):], urllib.parse.parse_qs(parts.query)

    def _find(self, release_id):
        for item in self.releases:
            if item["id"] == release_id:
                return item
        raise AssertionError(f"no release {release_id}")

    def _asset_view(self, asset):
        view = copy.deepcopy(asset)
        name = view.get("name")
        if name in self.report_wrong_digest:
            view["digest"] = "sha256:" + "0" * 64
        if name in self.report_wrong_size:
            view["size"] = int(view.get("size", 0)) + 1
        if name in self.report_no_digest:
            view.pop("digest", None)
        return view

    def request_json(self, method, url, token, payload=None):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or parts.hostname != release.API_HOST:
            raise AssertionError(f"token request went to {url}")
        if not token:
            raise AssertionError("missing token")
        self.request_log.append((method, url, token, copy.deepcopy(payload)))
        rest, query = self._repo_path(url)
        if method == "GET" and rest == "/releases":
            return copy.deepcopy(self.releases)
        if method == "POST" and rest == "/releases":
            self.create_calls += 1
            if self.fail_create_times > 0:
                self.fail_create_times -= 1
                raise release.ReleaseError("simulated draft create failure")
            item = {
                "id": self.next_release_id,
                "tag_name": payload["tag_name"],
                "name": payload["name"],
                "body": payload["body"],
                "draft": payload["draft"],
                "prerelease": payload["prerelease"],
                "assets": [],
            }
            self.next_release_id += 1
            self.releases.append(item)
            return copy.deepcopy(item)
        if method == "GET" and rest.endswith("/assets"):
            release_id = int(rest.split("/")[2])
            item = self._find(release_id)
            return [self._asset_view(a) for a in item["assets"]]
        if method == "PATCH" and rest.startswith("/releases/"):
            release_id = int(rest.split("/")[2])
            item = self._find(release_id)
            if payload.get("draft") is False:
                self.publish_calls += 1
                if self.fail_publish_times > 0:
                    self.fail_publish_times -= 1
                    raise release.ReleaseError("simulated publish failure")
            item.update(copy.deepcopy(payload))
            return copy.deepcopy(item)
        raise AssertionError(f"unexpected {method} {url}")

    def upload_asset(self, url, token, path):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or parts.hostname != release.UPLOAD_HOST:
            raise AssertionError(f"upload went to {url}")
        if not token:
            raise AssertionError("missing token")
        self.upload_log.append((url, token, path))
        rest, query = self._repo_path(url)
        if not rest.endswith("/assets"):
            raise AssertionError(url)
        release_id = int(rest.split("/")[2])
        item = self._find(release_id)
        name = query["name"][0]
        if self.fail_upload_times.get(name, 0) > 0:
            self.fail_upload_times[name] -= 1
            message = self.fail_upload_messages.get(name, f"simulated upload failure for {name}")
            raise release.ReleaseError(message)
        if any(asset["name"] == name for asset in item["assets"]):
            raise AssertionError(f"duplicate upload of {name}")
        size, sha256 = self.local[name]
        asset = {
            "id": self.next_asset_id,
            "name": name,
            "size": size,
            "digest": "sha256:" + sha256,
            "browser_download_url": (
                f"https://github.com/{release.REPO}/releases/download/"
                f"{item['tag_name']}/{name}"
            ),
        }
        self.next_asset_id += 1
        item["assets"].append(asset)
        return self._asset_view(asset)

    def download_digest(self, url):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or parts.hostname != release.GITHUB_HOST:
            raise AssertionError(f"download went to {url}")
        self.download_log.append(url)
        name = urllib.parse.unquote(parts.path.rsplit("/", 1)[-1])
        for item in self.releases:
            if item.get("draft") is False:
                for asset in item["assets"]:
                    if asset["name"] == name:
                        if self.fail_download_times.get(name, 0) > 0:
                            self.fail_download_times[name] -= 1
                            raise release.ReleaseError(f"simulated download failure for {name}")
                        if name in self.download_wrong:
                            return asset["size"], "f" * 64
                        return asset["size"], asset["digest"][7:]
        raise release.ReleaseError(f"simulated: no published asset called {name}")


def fixtures(version="0.3.0"):
    files = []
    local = {}
    for index, name in enumerate(release.release_file_names(version)):
        data = f"{name}-payload-{index}".encode("utf-8")
        sha256 = hashlib.sha256(data).hexdigest()
        files.append(
            release.ReleaseFile(name, pathlib.Path("fake-dist") / name, len(data), sha256)
        )
        local[name] = (len(data), sha256)
    return files, local


class PublishFlowTests(unittest.TestCase):
    TOKEN = "ghp_very_secret_token"
    VERSION = "0.3.0"
    TAG = "v0.3.0"
    NOTES = "Fix the sound.\n\nKeep focus."

    def setUp(self):
        self.files, local = fixtures(self.VERSION)
        self.git = FakeGit()
        self.http = FakeHttp(local)

    def publish(self):
        release.publish_release(
            self.VERSION, self.files, self.NOTES, self.TOKEN, self.git, self.http
        )

    def test_publish_success_creates_draft_uploads_verifies_publishes_and_downloads(self):
        self.publish()
        expected_body = release.compose_notes(self.NOTES)
        self.assertEqual(self.git.tags, {self.TAG: self.git.head()})
        self.assertEqual(self.git.create_tag_calls, 1)
        self.assertEqual(self.git.push_calls, [self.TAG])
        self.assertEqual(len(self.http.releases), 1)
        created = self.http.releases[0]
        self.assertEqual(created["tag_name"], self.TAG)
        self.assertEqual(created["name"], "MKV Toolkit 0.3.0")
        self.assertEqual(created["body"], expected_body)
        self.assertFalse(created["draft"])
        self.assertEqual(
            sorted(asset["name"] for asset in created["assets"]),
            sorted(item.name for item in self.files),
        )
        self.assertEqual(self.http.create_calls, 1)
        self.assertEqual(self.http.publish_calls, 1)
        self.assertEqual(len(self.http.upload_log), 3)
        self.assertEqual(len(self.http.download_log), 3)
        self.assertTrue(all(item[2] == self.TOKEN for item in self.http.request_log))
        self.assertTrue(all(item[1] == self.TOKEN for item in self.http.upload_log))
        self.assertTrue(
            all("api.github.com" in item[1] for item in self.http.request_log)
        )
        self.assertTrue(all("uploads.github.com" in item[0] for item in self.http.upload_log))
        self.assertTrue(
            all(url.startswith("https://github.com/stefvvn/mkvtoolkit/releases/download/v0.3.0/")
                for url in self.http.download_log)
        )
        patch = [entry for entry in self.http.request_log if entry[0] == "PATCH"][-1]
        self.assertEqual(patch[3]["draft"], False)
        self.assertEqual(patch[3]["make_latest"], "true")

    def test_existing_tag_on_same_commit_is_reused(self):
        self.git.tags[self.TAG] = self.git.head()
        self.publish()
        self.assertEqual(self.git.create_tag_calls, 0)
        self.assertEqual(self.git.push_calls, [self.TAG])
        self.assertTrue(self.git.tags[self.TAG] == self.git.head())

    def test_tag_on_another_commit_fails_before_push_or_network(self):
        self.git.tags[self.TAG] = "b" * 40
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("instead of HEAD", text)
        self.assertIn("Already done:", text)
        self.assertIn("git tag -d v0.3.0", text)
        self.assertEqual(self.git.push_calls, [])
        self.assertEqual(self.http.request_log, [])

    def test_origin_main_not_ancestor_fails_before_tag(self):
        self.git.ancestor_result = False
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("origin/main is not an ancestor of HEAD", text)
        self.assertIn("Already done: nothing", text)
        self.assertEqual(self.git.tags, {})
        self.assertEqual(self.git.push_calls, [])
        self.assertEqual(self.http.request_log, [])

    def test_missing_origin_main_error_fails_before_tag(self):
        self.git.ancestor_error = "origin/main does not exist"
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        self.assertIn("origin/main does not exist", str(caught.exception))
        self.assertEqual(self.git.tags, {})
        self.assertEqual(self.http.request_log, [])

    def test_draft_failure_then_rerun_continues_without_doubles(self):
        self.http.fail_create_times = 1
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("Already done:", text)
        self.assertIn("created tag v0.3.0", text)
        self.assertIn("pushed main and v0.3.0", text)
        self.assertEqual(self.git.create_tag_calls, 1)
        self.assertEqual(self.git.tags, {self.TAG: self.git.head()})
        self.assertEqual(self.http.releases, [])
        self.publish()
        self.assertEqual(self.git.create_tag_calls, 1)
        self.assertEqual(len(self.http.releases), 1)
        self.assertEqual(len(self.http.releases[0]["assets"]), 3)
        self.assertFalse(self.http.releases[0]["draft"])

    def test_upload_failure_then_rerun_skips_uploaded_file(self):
        failed_name = f"MKVToolkit-{self.VERSION}-full.nupkg"
        self.http.fail_upload_times[failed_name] = 1
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("Already done:", text)
        self.assertIn("uploaded MKVToolkit-Setup.exe", text)
        self.assertIn(failed_name, text)
        self.assertEqual(
            [a["name"] for a in self.http.releases[0]["assets"]],
            ["MKVToolkit-Setup.exe"],
        )
        self.publish()
        self.assertEqual(self.git.create_tag_calls, 1)
        self.assertEqual(len(self.http.releases), 1)
        self.assertEqual(len(self.http.releases[0]["assets"]), 3)
        self.assertEqual(
            [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["name"][0]
             for url, _, _ in self.http.upload_log],
            ["MKVToolkit-Setup.exe", failed_name, failed_name, "releases.win.json"],
        )
        self.assertFalse(self.http.releases[0]["draft"])

    def test_publish_failure_then_rerun_reuses_draft_and_assets(self):
        self.http.fail_publish_times = 1
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        self.assertIn("draft release", str(caught.exception))
        self.assertTrue(self.http.releases[0]["draft"])
        self.assertEqual(len(self.http.releases[0]["assets"]), 3)
        self.assertEqual(len(self.http.upload_log), 3)
        self.publish()
        self.assertEqual(self.http.create_calls, 1)
        self.assertEqual(len(self.http.upload_log), 3)
        self.assertEqual(len(self.http.releases), 1)
        self.assertFalse(self.http.releases[0]["draft"])
        self.assertEqual(len(self.http.download_log), 3)

    def test_download_failure_then_rerun_verifies_again(self):
        self.http.fail_download_times["releases.win.json"] = 1
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("is published", text)
        self.assertIn("releases.win.json", text)
        self.assertFalse(self.http.releases[0]["draft"])
        self.publish()
        self.assertEqual(self.http.create_calls, 1)
        self.assertEqual(len(self.http.upload_log), 3)
        self.assertEqual(len(self.http.releases), 1)
        self.assertFalse(self.http.releases[0]["draft"])
        self.assertEqual(len(self.http.download_log), 6)

    def test_wrong_reported_digest_stops_before_publishing(self):
        self.http.report_wrong_digest.add(f"MKVToolkit-{self.VERSION}-full.nupkg")
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("SHA-256", text)
        self.assertIn("Already done:", text)
        self.assertIn("delete any wrong asset", text)
        self.assertTrue(self.http.releases[0]["draft"])
        self.assertEqual(self.http.publish_calls, 0)
        self.assertEqual(self.http.download_log, [])

    def test_wrong_published_download_after_publishing_is_reported(self):
        self.http.download_wrong.add("MKVToolkit-Setup.exe")
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("is published", text)
        self.assertIn("MKVToolkit-Setup.exe", text)
        self.assertFalse(self.http.releases[0]["draft"])

    def test_existing_wrong_asset_is_not_overwritten(self):
        self.http.releases.append({
            "id": 7,
            "tag_name": self.TAG,
            "name": "MKV Toolkit 0.3.0",
            "body": release.compose_notes(self.NOTES),
            "draft": True,
            "prerelease": False,
            "assets": [{
                "id": 1,
                "name": "MKVToolkit-Setup.exe",
                "size": 1,
                "digest": "sha256:" + "0" * 64,
            }],
        })
        self.http.next_release_id = 8
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertIn("already on the release", text)
        self.assertIn("delete the wrong", text)
        self.assertEqual(self.http.upload_log, [])
        self.assertEqual(self.http.publish_calls, 0)

    def test_existing_draft_body_is_updated(self):
        self.http.releases.append({
            "id": 3,
            "tag_name": self.TAG,
            "name": "MKV Toolkit 0.3.0",
            "body": "old body",
            "draft": True,
            "prerelease": False,
            "assets": [],
        })
        self.http.next_release_id = 4
        self.publish()
        self.assertEqual(self.http.create_calls, 0)
        self.assertEqual(len(self.http.releases), 1)
        self.assertEqual(
            self.http.releases[0]["body"], release.compose_notes(self.NOTES)
        )
        self.assertFalse(self.http.releases[0]["draft"])
        self.assertEqual(len(self.http.upload_log), 3)

    def test_token_is_redacted_from_upload_errors(self):
        name = "releases.win.json"
        self.http.fail_upload_times[name] = 1
        self.http.fail_upload_messages[name] = f"server echoed {self.TOKEN}"
        with self.assertRaises(release.ReleaseError) as caught:
            self.publish()
        text = str(caught.exception)
        self.assertNotIn(self.TOKEN, text)
        self.assertIn("***", text)
        self.assertIn("Already done:", text)

    def test_build_steps_are_listed_as_already_done(self):
        self.git.ancestor_result = False
        with self.assertRaises(release.ReleaseError) as caught:
            release.publish_release(
                self.VERSION, self.files, self.NOTES, self.TOKEN, self.git, self.http,
                already_done=["tools/check.sh passed", "tools/pack.sh built dist/0.3.0"],
            )
        self.assertIn("tools/check.sh passed", str(caught.exception))


class ConfirmationAndDryRunTests(unittest.TestCase):
    def test_confirmation_requires_exact_version(self):
        output = io.StringIO()
        release.ask_confirmation("0.3.0", input_fn=lambda: "0.3.0", out=output)
        self.assertIn("0.3.0", output.getvalue())
        with self.assertRaises(release.ReleaseError):
            release.ask_confirmation("0.3.0", input_fn=lambda: "0.4.0", out=io.StringIO())

        def no_input():
            raise EOFError

        with self.assertRaises(release.ReleaseError):
            release.ask_confirmation("0.3.0", input_fn=no_input, out=io.StringIO())

    def test_dry_run_lists_the_publish_steps_and_changes_nothing(self):
        files, _ = fixtures()
        output = io.StringIO()
        release.print_dry_run("0.3.0", files, r"E:\notes\版本.txt", out=output)
        text = output.getvalue()
        self.assertIn("would do", text)
        self.assertIn("git push --atomic", text)
        self.assertIn("This update is unsigned.", text)
        self.assertIn(r"E:\notes\版本.txt", text)
        self.assertIn("Nothing was tagged, pushed, uploaded or published", text)
        self.assertIn("--publish", text)


class ConsoleEncodingTests(unittest.TestCase):
    def test_help_prints_non_ascii_on_a_cp1252_console(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252"
        env.pop("PYTHONUTF8", None)
        script = pathlib.Path(release.__file__).resolve()
        proc = subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        output = proc.stdout.decode("utf-8")
        self.assertIn("release.py", output)
        self.assertIn("\u2192", output)


if __name__ == "__main__":
    unittest.main()
