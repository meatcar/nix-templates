# TODO: drop once bun2nix accepts bun.lock lockfileVersion 2, written by fresh `bun install`.
# see https://github.com/nix-community/bun2nix/pull/110
final: prev: {
  bun2nix = prev.bun2nix.overrideAttrs (old: {
    patches = old.patches or [ ] ++ [
      (final.fetchpatch {
        url = "https://github.com/nix-community/bun2nix/commit/0456acb1b7394fc14c414b056aa889df5124943a.patch";
        relative = "programs/bun2nix";
        hash = "sha256-lpCN5FNPp56UhV4dnQsj3geRsnom2KGN+1kCVt1WsO4=";
      })
    ];
  });
}
