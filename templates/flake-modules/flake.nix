{
  description = "change me";

  inputs = {
    # see docs at https://flake.parts/
    flake-parts.url = "github:hercules-ci/flake-parts";
    nix-templates.url = "github:meatcar/nix-templates/release-26.11";
    nixpkgs.follows = "nix-templates/nixpkgs";
    nixpkgs-unstable.follows = "nix-templates/nixpkgs-unstable";
    bun2nix = {
      url = "github:nix-community/bun2nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    flake-root.url = "github:srid/flake-root"; # needed by treefmt-nix
    treefmt-nix = {
      url = "github:numtide/treefmt-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    inputs@{ flake-parts, ... }:
    flake-parts.lib.mkFlake { inherit inputs; } {
      flake = { };
      imports = [
        inputs.flake-root.flakeModule
        inputs.treefmt-nix.flakeModule
        ./nix/flake-modules/pkgs.nix
        ./nix/flake-modules/devshell.nix
        ./nix/flake-modules/checks.nix
      ];
      systems = [ "x86_64-linux" ];
    };
}
