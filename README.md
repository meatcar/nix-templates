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

`setup-nix` is a composite action that installs Nix with
`cachix/install-nix-action` and restores a snapshot of its store from the GitHub
Actions cache. Each job, OS, and architecture gets its own cache; a job with no
cache yet starts from another job's.

```yaml
steps:
  - uses: actions/checkout@<sha> # vN
  - uses: meatcar/nix-templates/setup-nix@<sha> # v1
    with:
      key-files: "**/bun.lock" # optional
  - run: nix flake check -L
```

| Input            | Default | Purpose                                                                                                                                          |
| ---------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `key-files`      | none    | Newline-separated globs of extra files that change the store, such as `packages/**` or `**/go.sum`. `**/*.nix` and `**/flake.lock` always count. |
| `max-store-size` | `5G`    | Store size cap before saving, such as `8G`.                                                                                                      |
| `purge`          | `false` | Delete the job's superseded caches after saving. Needs `actions: write`; without it, a warning replaces the purge.                               |
| `extra-conf`     | none    | Lines appended to `nix.conf`.                                                                                                                    |
| `allow-userns`   | `false` | Let AppArmor allow unprivileged user namespaces.                                                                                                 |

Only runs on the default branch save, such as pushes, manual runs, and
schedules; pull request caches serve only re-runs of that pull request. Trigger
CI on your default branch, whether it is `main`, `master`, or `dev`. A key is
saved once, when no cache has it yet. Without `purge`, GitHub deletes caches
unused for 7 days and evicts the least recently used past 10 GB.

Before saving, `nix store gc --max` deletes unrooted paths in arbitrary order
until the store fits `max-store-size`. Set the cap above your full build, or
root what you want kept, such as `nix build .#checks.<system>.<name> -o gcroots/<name>`.

Remove your own Nix installer step when adopting the action.
`DeterminateSystems/nix-installer-action` is unsupported: cache-nix-action
misreads Determinate Nix 3.x and deletes every unrooted path before saving.

A binary cache can replace or join the snapshot later. Reading from one needs no
caller changes; pushing to one will add an optional credential input.

Releases move the major tag `v1` to a commit already on `main`; template commits
do not move it. Callers pin its commit SHA with the tag in a comment, as
Renovate's `helpers:pinGitHubActionDigests` writes it. Renovate opens a digest
PR when `v1` moves, after `meatcar/renovate-config`'s 7-day minimum release age,
and a major PR when `v2` appears. Breaking input changes need `v2`.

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
