#!/usr/bin/env bash
set -eu
cp -R "$(dirname "$0")/files/." .
setup="$(mktemp)"
mv ./.setup.sh "$setup"
bash "$setup"
