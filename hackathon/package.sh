#!/usr/bin/env bash
set -euo pipefail

demo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
handler_dir="$demo_dir/../tool-lambdas/return-label-generator"
package_file="$demo_dir/.build/return-label.zip"

mkdir -p "$demo_dir/.build"
staging_dir="$(mktemp -d "$demo_dir/.build/package.XXXXXX")"
trap 'rm -rf -- "$staging_dir"' EXIT

python3 -m pip install --disable-pip-version-check --no-cache-dir --no-compile \
  --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 \
  --implementation cp --python-version 3.12 --abi cp312 \
  --only-binary=:all: --target "$staging_dir/code" -r "$handler_dir/requirements.txt"
cp "$handler_dir/lambda_function.py" "$staging_dir/code/"

(cd "$staging_dir/code" && zip -q -r ../return-label.zip .)
mv -f "$staging_dir/return-label.zip" "$package_file"
