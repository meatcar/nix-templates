# Nix templates

`flake-modules` is the default Bun/TypeScript template with flake-parts and
treefmt. `flake-basic` provides a smaller Bun development shell. Both target
x86_64 Linux.

```sh
# In an empty project directory:
nix flake init --template github:meatcar/nix-templates#flake-modules
# Or: nix flake init --template github:meatcar/nix-templates#flake-basic
nix develop
```

For disposable environments, add the optional [sandbox overlay](templates/sandbox/.agents/sandbox/AGENTS.md):

```sh
nix flake init --template github:meatcar/nix-templates#sandbox
chmod +x .agents/setup .agents/resume
```

Customize `.agents/Taskfile.yml` before running setup. The overlay replaces the
older embedded Amp scripts; existing projects must remove their old
`.agents/setup` and `.agents/resume` before applying it.

Nix uses its Linux sandbox default. Setup removes the exact `sandbox = false`
line written by older overlays from `~/.config/nix/nix.conf`; resume does not
perform this migration. Existing orbs can remove that line directly without
rerunning project setup. Providers that require unsandboxed builds can set
`sandbox = false` through `NIX_CONFIG`.

The `flake-modules` formatting and project checks ignore system Git configuration
so host commit-signing rules do not affect temporary test repositories, even in
unsandboxed builds. Signing in the working checkout is unchanged.

Commit generated lockfiles and lifecycle scripts. Run `nix flake check -L` to
validate this repository; see [tests/README.md](tests/README.md) for targeted and
cold-bootstrap checks.

## Shared nixpkgs pin

Each `release-YY.MM` branch pins `nixpkgs` (that NixOS release) and
`nixpkgs-unstable`; Renovate refreshes its `flake.lock` daily. `main` is the
template development line. Generated projects already follow the current
release branch; other flakes can do the same:

```nix
nix-templates.url = "github:meatcar/nix-templates/release-26.11";
nixpkgs.follows = "nix-templates/nixpkgs";
nixpkgs-unstable.follows = "nix-templates/nixpkgs-unstable";
```

`nix flake update` stays on the named release. To move to the next one, change
the branch in the URL.

## Shared Nix setup for CI

[`setup-nix`](setup-nix/README.md) installs Nix and caches its store in GitHub
Actions. Other repositories use it as `meatcar/nix-templates/setup-nix`, pinned
to the `v1` tag's commit.

## Project-owned CI and auto-merge

Templates copy their CI into each repository; the project owns it from then on.
The `flake-modules` workflow runs `nix flake check -L`, covering formatting,
linting, typechecking, unit tests, and Playwright browser tests in Nix sandboxes.
Bun dependencies use bun2nix and integrity hashes from the committed `bun.lock`,
so Renovate does not need to maintain a separate dependency-cache hash.

Consumers must require **`check`** from GitHub Actions. A repository admin can run
the template's `scripts/bootstrap-automerge.sh` to install that ruleset before
enabling auto-merge. See the [consumer setup guide](templates/flake-modules/README.md#ci-and-safe-auto-merge)
for permissions, migration, dependency updates, and the opt-in Renovate preset.
