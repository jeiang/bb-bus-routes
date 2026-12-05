{
  description = "bbbr: Barbados bus routes, planner and site";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = {
    self,
    nixpkgs,
  }: let
    systems = ["aarch64-linux" "x86_64-linux" "aarch64-darwin" "x86_64-darwin"];
    forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    source = builtins.path {
      path = ./.;
      # Unnamed, it takes this flake's store path as its name, which lazy trees make differ between evaluators.
      name = "source";
      filter = path: type: let
        name = baseNameOf path;
      in
        !(builtins.elem name ["target" "node_modules" "build" ".svelte-kit" ".git" ".direnv" "prototype"]);
    };
  in {
    devShells = forAll (pkgs: {
      default = pkgs.mkShell {
        packages = with pkgs; [cargo rustc rustfmt clippy nodejs_22 python3];
      };
    });

    packages = forAll (pkgs: let
      inherit (pkgs) lib;
      data = ./data;
      dump = pkgs.rustPlatform.buildRustPackage {
        pname = "bbbr-dump";
        version = "0.1.0";
        src = source;
        cargoLock.lockFile = ./Cargo.lock;
        cargoBuildFlags = ["-p" "bbbr-core" "--bin" "dump"];
        doCheck = false;
      };
      web = pkgs.buildNpmPackage {
        pname = "bbbr-web";
        version = "0.1.0";
        src = ./web;
        npmDepsHash = "sha256-nUS7GH7QN0gLYjO/iRv+nzq/bdjYAdT0svwRfIoinTs=";
        preBuild = ''
          mkdir -p src/lib
          ${dump}/bin/dump ${data} src/lib/data.json
        '';
        installPhase = ''
          mkdir -p $out
          cp -r build/. $out/
        '';
      };
      bbbr = pkgs.rustPlatform.buildRustPackage {
        pname = "bbbr";
        version = "0.1.0";
        src = source;
        cargoLock.lockFile = ./Cargo.lock;
        cargoBuildFlags = ["-p" "bbbr-server" "--bin" "bbbr"];
        doCheck = false;
        postInstall = ''
          mkdir -p $out/share/bbbr
          cp -r ${data} $out/share/bbbr/data
          cp -r ${web} $out/share/bbbr/web
        '';
        meta.mainProgram = "bbbr";
      };
    in {
      inherit bbbr web dump;
      default = bbbr;
    });

    checks = forAll (pkgs: {
      bbbr-core = pkgs.rustPlatform.buildRustPackage {
        pname = "bbbr-core-tests";
        version = "0.1.0";
        src = source;
        cargoLock.lockFile = ./Cargo.lock;
        cargoBuildFlags = ["-p" "bbbr-core"];
        doCheck = true;
      };
      bbbr = self.packages.${pkgs.stdenv.hostPlatform.system}.bbbr;
    });

    nixosModules.default = {
      config,
      lib,
      pkgs,
      ...
    }: let
      cfg = config.services.bbbr;
      inherit (lib) mkIf mkEnableOption mkOption types;
    in {
      options.services.bbbr = {
        enable = mkEnableOption "the bbbr bus route site";

        package = mkOption {
          type = types.package;
          default = self.packages.${pkgs.stdenv.hostPlatform.system}.bbbr;
          defaultText = lib.literalExpression "bbbr.packages.\${system}.bbbr";
        };

        bind = mkOption {
          type = types.str;
          default = "127.0.0.1";
          description = "Address the server listens on.";
        };

        port = mkOption {
          type = types.port;
          default = 8787;
        };

        user = mkOption {
          type = types.str;
          default = "bbbr";
        };

        group = mkOption {
          type = types.str;
          default = "bbbr";
        };

        mapkit = {
          teamId = mkOption {type = types.str;};
          keyId = mkOption {type = types.str;};
          keyFile = mkOption {
            type = types.path;
            description = "Path to the Maps private key, usually a sops or agenix secret.";
          };
          origin = mkOption {
            type = types.nullOr types.str;
            default = null;
            description = "Origin claim for minted tokens. Defaults to the request origin.";
          };
        };

        caddy = {
          enable = mkEnableOption "a Caddy vhost in front of bbbr";
          host = mkOption {type = types.str;};
        };

        nginx = {
          enable = mkEnableOption "an nginx vhost in front of bbbr";
          host = mkOption {type = types.str;};
        };
      };

      config = mkIf cfg.enable {
        assertions = [
          {
            assertion = !(cfg.caddy.enable && cfg.nginx.enable);
            message = "services.bbbr: pick caddy or nginx, not both.";
          }
        ];

        users.groups = mkIf (cfg.group == "bbbr") {bbbr = {};};
        users.users = mkIf (cfg.user == "bbbr") {
          bbbr = {
            isSystemUser = true;
            group = cfg.group;
          };
        };

        systemd.services.bbbr = {
          description = "bbbr bus route site and journey API";
          wantedBy = ["multi-user.target"];
          after = ["network-online.target"];
          wants = ["network-online.target"];
          serviceConfig = {
            ExecStart = "${cfg.package}/bin/bbbr --bind ${cfg.bind}:${toString cfg.port} --data ${cfg.package}/share/bbbr/data --web ${cfg.package}/share/bbbr/web";
            User = cfg.user;
            Group = cfg.group;
            Restart = "always";
            RestartSec = "2s";
            LoadCredential = "mapkit:${cfg.mapkit.keyFile}";
            Environment = [
              "MAPKIT_TEAM_ID=${cfg.mapkit.teamId}"
              "MAPKIT_KEY_ID=${cfg.mapkit.keyId}"
              "MAPKIT_KEY=%d/mapkit"
              "RUST_LOG=info"
            ] ++ lib.optional (cfg.mapkit.origin != null) "MAPKIT_ORIGIN=${cfg.mapkit.origin}";
            NoNewPrivileges = true;
            ProtectSystem = "strict";
            ProtectHome = true;
            PrivateTmp = true;
            PrivateDevices = true;
            RestrictAddressFamilies = ["AF_INET" "AF_INET6" "AF_UNIX"];
          };
        };

        services.caddy.enable = mkIf cfg.caddy.enable true;

        services.caddy.virtualHosts = mkIf cfg.caddy.enable {
          "${cfg.caddy.host}" = {
            extraConfig = ''
              encode zstd gzip
              reverse_proxy ${cfg.bind}:${toString cfg.port}
            '';
          };
        };

        services.nginx = mkIf cfg.nginx.enable {
          enable = true;
          recommendedProxySettings = true;
          virtualHosts."${cfg.nginx.host}" = {
            locations."/" = {
              proxyPass = "http://${cfg.bind}:${toString cfg.port}";
            };
          };
        };
      };
    };
  };
}
