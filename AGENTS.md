# bb-bus-routes

README.md is the reference: the scrapers and data pipeline (Python, at the
root), the planner (`crates/`), and the site (`web/`), with each one's
commands.

- Check what you touched: `python3 -m unittest` for the pipeline,
  `cargo test -p bbbr-core` for the planner, and for the site the README's
  "Build and run" steps: `dump` writes the gitignored `web/src/lib/data.json`
  that `npm run build` in `web/` imports. `nix build .#bbbr` builds all
  three as deployed.
- The site is `bbbr.jeiang.dev`, on alda. cornn-flaek pins this repository
  as `bbbr` and sets the service up in `modules/edge/bbbr/default.nix`.
