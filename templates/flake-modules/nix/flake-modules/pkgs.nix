{ inputs, ... }:
{
  perSystem =
    { system, ... }:
    {
      _module.args.pkgs = import inputs.nixpkgs {
        inherit system;
        overlays = [
          inputs.bun2nix.overlays.default
          (import ../overlays/bun2nix-lockfile-v2.nix)
        ];
      };
    };
}
