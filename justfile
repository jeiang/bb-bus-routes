default:
  @just --list

# Run the pipeline and planner tests
test:
  python3 -m unittest
  cargo test -p bbbr-core

# Write the gitignored data.json that the site imports
dump:
  cargo run -p bbbr-core --bin dump -- data web/src/lib/data.json

# Install the site dependencies and build the site
site:
  cd web && npm install && npm run build

# Build the deployed binary, data, and prerendered site
build:
  nix build .#bbbr

check: test
