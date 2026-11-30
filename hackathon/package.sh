#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  printf 'Usage: bash %s before BASELINE_ZIP | after [AGENT_SHIELD_CHECKOUT]\n' "$0" >&2
  exit 2
fi

demo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source_path="tool-lambdas/return-label-generator/lambda_function.py"
dependencies=(fpdf2)

case "$1" in
  before)
    baseline_source="${2:?Pass the archived before-fix Lambda ZIP.}"
    ;;
  after)
    source_repo="${2:-$demo_dir/..}"
    dependencies+=(boto3)
    ;;
  *)
    printf 'Select before or after.\n' >&2
    exit 2
    ;;
esac

read -r commit handler_blob < <(awk -v phase="$1" '$1 == phase {print $2, $3}' "$demo_dir/revisions.tsv")

build_dir="$demo_dir/.build"
mkdir -p "$build_dir"
staging_dir="$(mktemp -d "$build_dir/package.XXXXXX")"
trap 'rm -rf -- "$staging_dir"' EXIT

handler="$staging_dir/lambda_function.py"
if [[ "$1" == before ]]; then
  revision="$handler_blob"
  if [[ -d "$baseline_source" ]]; then
    git -C "$baseline_source" cat-file blob "$handler_blob" > "$handler"
  else
    unzip -p -- "$baseline_source" lambda_function.py > "$handler"
  fi
else
  revision="$commit"
  git -C "$source_repo" show "$commit:$source_path" > "$handler"
fi

if [[ "$(git hash-object --no-filters -- "$handler")" != "$handler_blob" ]]; then
  printf 'The %s handler does not match the recorded Git blob.\n' "$1" >&2
  exit 1
fi

python3 -m pip install --disable-pip-version-check --no-cache-dir --no-compile \
  --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 \
  --implementation cp --python-version 3.12 --abi cp312 \
  --only-binary=:all: --target "$staging_dir/code" \
  --constraint "$demo_dir/constraints.txt" "${dependencies[@]}"
mv -- "$handler" "$staging_dir/code/lambda_function.py"

(cd "$staging_dir/code" && zip -q -r ../return-label.zip .)
printf '%s\n' "$revision" > "$staging_dir/source-revision"
mv -f "$staging_dir/return-label.zip" "$build_dir/return-label.zip"
mv -f "$staging_dir/source-revision" "$build_dir/source-revision"
printf 'Built %s from %s\n' "$build_dir/return-label.zip" "$revision"
