import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


NIX_TEMPLATES = "/work/nix-templates"


class Sandbox:
    def __init__(self, path, config, template, *, cold_root=None, nix_dir=True):
        self.path = path
        self.config = config
        self.template = template
        self.cold_root = cold_root
        self.nix_dir = nix_dir
        self.home = path / "home"
        self.project = path / "project"
        assert nix_dir or cold_root, "Only cold bootstrap may start without /nix"
        directories = [self.home, self.project]
        if nix_dir:
            directories.append(path / "nix")
        if cold_root:
            directories.extend([path / "root", path / "overlay-work"])
        for directory in directories:
            directory.mkdir()
        self.guest_project = "/work/project with spaces"
        self.guest_home = "/root" if cold_root else "/home/user with spaces ' $HOME"

    def make_writable(self):
        """Let pytest remove private store files without following their symlinks."""
        # NOTE: u+rX also opens the overlay's work dir, which overlayfs leaves at 000.
        subprocess.run(["chmod", "-R", "u+rwX", str(self.path)], check=True)

    def run(self, *args, env=None, check=True, stdin=None, network=False, timeout=120):
        config = self.config
        command = [
            "bwrap",
            "--unshare-all",
            "--uid",
            "0",
            "--gid",
            "0",
            "--die-with-parent",
            "--new-session",
            "--clearenv",
        ]
        if network:
            assert self.cold_root, "Only cold bootstrap may use the network"
            command.extend(["--share-net"])
        if self.cold_root:
            # NOTE: Nix as uid 0 assumes root capabilities; bwrap drops them.
            command.extend(["--cap-add", "ALL"])
            # NOTE: A writable root, as in a container, kept across runs.
            command.extend(["--overlay-src", self.cold_root])
            command.extend(["--overlay", str(self.path / "root")])
            command.extend([str(self.path / "overlay-work"), "/"])
            command.extend(["--ro-bind", "/etc/resolv.conf", "/etc/resolv.conf"])
        if self.nix_dir:
            command.extend(["--bind", str(self.path / "nix"), "/nix"])
        if not self.cold_root:
            for store_path in (
                (Path(config["closure"]) / "store-paths").read_text().splitlines()
            ):
                command.extend(["--ro-bind", store_path, store_path])
            command.extend(
                [
                    "--symlink",
                    config["tools"] + "/bin",
                    "/bin",
                    "--dir",
                    "/usr",
                    "--symlink",
                    config["tools"] + "/bin",
                    "/usr/bin",
                ]
            )
        command.extend(
            [
                "--proc",
                "/proc",
                "--dev",
                "/dev",
                "--tmpfs",
                "/tmp",
                "--tmpfs",
                "/work",
                "--ro-bind",
                config["source"],
                NIX_TEMPLATES,
                "--bind",
                str(self.home),
                self.guest_home,
                "--bind",
                str(self.project),
                self.guest_project,
                "--ro-bind",
                config["certificates"],
                "/etc/ssl/certs/ca-certificates.crt",
                "--chdir",
                self.guest_project,
            ]
        )
        environment = {
            "HOME": self.guest_home,
            "USER": "root",
            "PATH": config["tools"] + "/bin",
            "NIX_REMOTE": "local",
            "NIX_CONFIG": "experimental-features = nix-command flakes\nbuild-users-group =\nsandbox = false\nsubstituters =\nflake-registry =",
            "NIX_SSL_CERT_FILE": "/etc/ssl/certs/ca-certificates.crt",
        }
        if self.cold_root:
            environment["PATH"] = "/bin:/usr/bin"
            environment["CURL_CA_BUNDLE"] = environment["NIX_SSL_CERT_FILE"]
            # NOTE: Bubblewrap owns isolation; nested Nix sandboxing needs privileges.
            environment["NIX_CONFIG"] = (
                "sandbox = false\nrequire-drop-supplementary-groups = false"
            )
        for name, value in (environment | (env or {})).items():
            command.extend(["--setenv", name, value])
        result = subprocess.run(
            [*command, "--", *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if check:
            assert result.returncode == 0, result.stdout + result.stderr
        return result


@pytest.fixture(scope="session")
def config():
    return json.loads(Path(os.environ["SANDBOX_TEST_CONFIG"]).read_text())


def lock_template(sandbox):
    """Lock the template as a consumer of this checkout's flake.lock, offline."""
    config = sandbox.config
    lock = json.loads((Path(config["source"]) / "flake.lock").read_text())
    nodes = lock["nodes"]

    def nest(edge):
        return ["nix-templates", *edge] if isinstance(edge, list) else edge

    for node in nodes.values():
        if "inputs" in node:
            node["inputs"] = {k: nest(v) for k, v in node["inputs"].items()}
    owner, repo, ref = re.search(
        r'nix-templates\.url = "github:([^/"]+)/([^/"]+)/([^"]+)"',
        (sandbox.project / "flake.nix").read_text(),
    ).groups()
    nar_hash = sandbox.run("nix", "hash", "path", NIX_TEMPLATES).stdout.strip()
    nodes["nix-templates"] = {
        "inputs": nodes.pop("root")["inputs"],
        "locked": {"narHash": nar_hash, "path": NIX_TEMPLATES, "type": "path"},
        "original": {"owner": owner, "ref": ref, "repo": repo, "type": "github"},
    }
    shared = nodes["nix-templates"]["inputs"]
    nodes["root"] = {
        "inputs": {
            name: shared[name]
            for name in config["templateInputs"][sandbox.template]
            if name in shared
        }
        | {"nix-templates": "nix-templates"}
    }
    (sandbox.project / "flake.lock").write_text(json.dumps(lock))
    sandbox.run("nix", "flake", "lock", "--offline")


@pytest.fixture(
    scope="session",
    params=[
        pytest.param(name, marks=pytest.mark.xdist_group(name))
        for name in ("flake-basic", "flake-modules")
    ],
)
def prepared_sandbox(tmp_path_factory, config, request):
    sandbox = Sandbox(tmp_path_factory.mktemp(request.param), config, request.param)
    request.addfinalizer(sandbox.make_writable)
    registration = (Path(config["closure"]) / "registration").read_text()
    sandbox.run("nix-store", "--load-db", stdin=registration)
    sandbox.run(
        "nix", "flake", "init", "-t", f"path:{config['source']}#{request.param}"
    )
    lock_template(sandbox)
    sandbox.run("git", "init", "--quiet")
    sandbox.run("git", "add", ".")
    sandbox.run("nix", "develop", "--offline", "--command", "true")
    return sandbox


@pytest.fixture
def sandbox(tmp_path, config, prepared_sandbox, request):
    sandbox = Sandbox(tmp_path, config, prepared_sandbox.template)
    request.addfinalizer(sandbox.make_writable)
    subprocess.run(
        [
            "cp",
            "-a",
            "--reflink=auto",
            str(prepared_sandbox.path) + "/.",
            str(tmp_path),
        ],
        check=True,
    )
    return sandbox


@pytest.fixture(scope="session")
def task_version(config):
    sums = Path(config["source"]) / "templates/sandbox/.agents/sandbox/task.sha256"
    versions = {line.split()[1].split("/")[0] for line in sums.read_text().splitlines()}
    assert len(versions) == 1, f"Task pins disagree: {versions}"
    return versions.pop()


@pytest.fixture
def sandbox_project(sandbox, task_version):
    sandbox.run(
        "nix", "flake", "init", "-t", f"path:{sandbox.config['source']}#sandbox"
    )
    sandbox.run("nix", "profile", "install", "--offline", sandbox.config["nix"])
    sandbox.task = sandbox.home / f".local/share/sandbox/task-{task_version}/task"
    sandbox.task.parent.mkdir(parents=True)
    sandbox.task.symlink_to(sandbox.config["task"])
    for name in ("setup", "resume"):
        (sandbox.project / ".agents" / name).chmod(0o755)
    return sandbox


@pytest.fixture
def configured_project(sandbox_project):
    sandbox = sandbox_project
    taskfile_path = sandbox.project / ".agents/Taskfile.yml"
    taskfile = yaml.safe_load(taskfile_path.read_text())
    taskfile["includes"] = {"project": "./project.yml"}
    for name, task in taskfile["tasks"].items():
        if name != "work":
            task["cmds"] = [{"task": f"project:{name}"}]
    work = taskfile["tasks"]["work"]["cmds"]
    deps_index = work.index({"task": "deps"})
    work.insert(deps_index + 1, {"task": "project:post_deps"})
    work.insert(deps_index, {"task": "project:pre_deps"})
    taskfile_path.write_text(yaml.safe_dump(taskfile))
    shutil.copyfile(
        Path(__file__).parent / "fixtures/project.yml",
        sandbox.project / ".agents/project.yml",
    )
    (sandbox.project / ".env").write_text(
        "SANDBOX_TEST_DOTENV=stale\nSANDBOX_TEST_REMOVED=old\n"
    )
    sandbox.run("direnv", "allow", ".")
    return sandbox


@pytest.fixture
def download_probe(sandbox_project):
    sandbox = sandbox_project
    binaries = sandbox.project / "host-bin"
    binaries.mkdir()
    for command in (Path(sandbox.config["tools"]) / "bin").iterdir():
        if command.name != "curl":
            (binaries / command.name).symlink_to(command)
    curl = binaries / "curl"
    curl.write_text(
        '#!/bin/bash\ntouch "$HOME/download-attempted"\n'
        'printf "corrupt archive" > "${@: -1}"\n'
    )
    curl.chmod(0o755)
    return {"PATH": sandbox.guest_project + "/host-bin"}


def pytest_addoption(parser):
    parser.addoption(
        "--cold-root", help="Static root filesystem for live bootstrap tests"
    )
