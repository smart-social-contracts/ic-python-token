#!/usr/bin/env bash
# A frontend's candid declarations (<project>/src/declarations/<canister>/) from its backend's .did, with didc: a copy
# of the .did, its JavaScript IDL (.did.js) and its TypeScript types (.did.d.ts), whose type imports name the
# @dfinity/* packages the frontends use. index.js and index.d.ts are kept as they are. Run it after changing a .did,
# and commit what it writes; CI runs it with --check.
#
#   scripts/generate_declarations.sh token|nft           write the declarations
#   scripts/generate_declarations.sh token|nft --check   fail if the committed ones are not what didc makes
#
# didc is DFINITY's candid tool (https://github.com/dfinity/candid/releases, CI pins its version): DIDC names the
# binary, default `didc` on the PATH.
set -euo pipefail

cd "$(dirname "$0")/.."
DIDC="${DIDC:-didc}"

project="${1:-}"
case "$project" in
  token | nft) ;;
  *) echo "usage: $0 token|nft [--check]" >&2; exit 2 ;;
esac
canister="${project}_backend"
check=false
case "${2:-}" in
  --check) check=true ;;
  "") ;;
  *) echo "usage: $0 token|nft [--check]" >&2; exit 2 ;;
esac

did="$project/src/$canister/$canister.did"
committed="$project/src/declarations/$canister"
out="$committed"
if $check; then
  out=$(mktemp -d)
  trap 'rm -rf "$out"' EXIT
fi
mkdir -p "$out"

cp "$did" "$out/$canister.did"
"$DIDC" bind -t js "$did" > "$out/$canister.did.js"
"$DIDC" bind -t ts "$did" \
  | sed -e "s#'@icp-sdk/core/principal'#'@dfinity/principal'#" \
        -e "s#'@icp-sdk/core/agent'#'@dfinity/agent'#" \
        -e "s#'@icp-sdk/core/candid'#'@dfinity/candid'#" \
  > "$out/$canister.did.d.ts"

if $check; then
  stale=()
  for f in "$canister.did" "$canister.did.js" "$canister.did.d.ts"; do
    if ! diff -q "$out/$f" "$committed/$f" > /dev/null 2>&1; then
      stale+=("$committed/$f")
      diff -u "$committed/$f" "$out/$f" 2>&1 | head -40 || true
    fi
  done
  if [ "${#stale[@]}" -gt 0 ]; then
    echo "::error::The candid declarations are not what $did makes: ${stale[*]}." \
      "Run scripts/generate_declarations.sh $project and commit the result." >&2
    exit 1
  fi
  echo "The $project candid declarations match $did."
fi
