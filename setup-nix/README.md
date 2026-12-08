# setup-nix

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
unused for 7 days and evicts the least recently used past 10 GB. On runners
that serve the cache from their own backend, such as Ubicloud, leave `purge`
off: it only sees GitHub's caches.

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

Ship fixes as a new commit on `main`, then move `v1` to it and repin the
`flake-modules` template in a follow-up commit. CI fails while the template pins
anything other than `v1`.
