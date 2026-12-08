{
  description = "meatcar's nix flake templates";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-26.11";
    nixpkgs-unstable.url = "github:nixos/nixpkgs/nixos-unstable";
    # NOTE: template inputs for callTemplate. Not path inputs: consumers relock those from HEAD.
    flake-parts.url = "github:hercules-ci/flake-parts";
    bun2nix = {
      url = "github:nix-community/bun2nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    flake-root.url = "github:srid/flake-root";
    treefmt-nix = {
      url = "github:numtide/treefmt-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    inputs@{ self, nixpkgs, ... }:
    let
      callTemplate =
        dir:
        let
          flake = import (dir + "/flake.nix");
          templateInputs = builtins.intersectAttrs flake.inputs inputs // {
            self = template;
            nix-templates = self;
          };
          template = flake.outputs templateInputs // {
            _type = "flake";
            outPath = dir;
            inputs = templateInputs;
          };
        in
        template;
      basic = callTemplate ./templates/flake-basic;
      modules = callTemplate ./templates/flake-modules;
      pkgs = nixpkgs.legacyPackages.x86_64-linux;
      sandboxTests = import ./tests {
        inherit
          pkgs
          self
          basic
          modules
          ;
      };
    in
    {
      devShells.x86_64-linux.default = nixpkgs.legacyPackages.x86_64-linux.mkShell {
        packages = with nixpkgs.legacyPackages.x86_64-linux; [
          modules.legacyPackages.x86_64-linux.bun
          shellcheck
        ];
      };

      checks.x86_64-linux =
        nixpkgs.lib.mapAttrs' (name: value: {
          name = "flake-basic-${name}";
          inherit value;
        }) basic.checks.x86_64-linux
        // nixpkgs.lib.mapAttrs' (name: value: {
          name = "flake-modules-${name}";
          inherit value;
        }) modules.checks.x86_64-linux
        // {
          sandbox = sandboxTests.check;
          treefmt =
            pkgs.runCommand "root-treefmt-check"
              {
                nativeBuildInputs = [
                  self.formatter.x86_64-linux
                  pkgs.git
                ];
                GIT_CONFIG_NOSYSTEM = "1";
              }
              ''
                export HOME="$TMPDIR"
                cp -r --no-preserve=mode ${self} project
                cd project
                git init --quiet
                git add --all
                treefmt --ci
                touch "$out"
              '';
          # NOTE: GitHub's runner cannot stage an action tarball with a dangling symlink.
          symlinks = pkgs.runCommand "symlinks-check" { } ''
            broken=$(find ${self} -xtype l)
            if [ -n "$broken" ]; then
              echo "dangling symlinks:"
              echo "$broken"
              exit 1
            fi
            touch "$out"
          '';
          renovate = pkgs.runCommand "renovate-config-check" { nativeBuildInputs = [ pkgs.renovate ]; } ''
            export HOME="$TMPDIR"
            cd ${self}
            renovate-config-validator --strict --no-global \
              .renovaterc.jsonc \
              templates/flake-modules/.renovaterc.jsonc \
              templates/sandbox/.agents/sandbox/renovate.jsonc
            touch "$out"
          '';
          devshell = self.devShells.x86_64-linux.default.overrideAttrs {
            name = "root-devshell-check";
            buildPhase = ''
              bun ${./tests/fixtures/brotli-cve-2026-111497.js}
              touch "$out"
            '';
          };
        };

      packages.x86_64-linux.test-sandbox = sandboxTests.runner;
      apps.x86_64-linux.test-sandbox = {
        type = "app";
        program = "${sandboxTests.runner}/bin/test-sandbox";
        meta.description = "Run offline template integration tests";
      };
      packages.x86_64-linux.test-sandbox-cold = sandboxTests.coldRunner;
      apps.x86_64-linux.test-sandbox-cold = {
        type = "app";
        program = "${sandboxTests.coldRunner}/bin/test-sandbox-cold";
        meta.description = "Test live sandbox bootstrap with an empty Nix store";
      };

      formatter.x86_64-linux = modules.formatter.x86_64-linux;

      templates = {
        flake-basic = {
          path = ./templates/flake-basic;
          description = "A basic project structure";
        };
        flake-modules = {
          path = ./templates/flake-modules;
          description = "A project structure that uses flake modules";
        };
        sandbox = {
          path = ./templates/sandbox;
          description = "Task-based sandbox setup layered onto a Nix and direnv project";
          welcomeText = ''
            Follow the Install section of `.agents/sandbox/AGENTS.md`.
          '';
        };
      };

      defaultTemplate = self.templates.flake-modules;
    };
}
