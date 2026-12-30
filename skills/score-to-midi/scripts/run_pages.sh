#!/bin/bash
# run_pages.sh <score.yaml> <parallel> <page>...   run_page.sh for several pages. Run it again to resume after the usage limit.
Y=$(readlink -f "$1"); N=$2; shift 2; H=$(dirname "$(readlink -f "$0")"); rm -f "$(dirname "$Y")/workers/STOP"
printf '%s\n' "$@" | xargs -P "$N" -I{} "$H/run_page.sh" "$Y" {}
