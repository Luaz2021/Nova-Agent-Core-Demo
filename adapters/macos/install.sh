#!/usr/bin/env sh
# macOS y Linux usan el mismo instalador (el mismo distingue el sistema)
exec sh "$(dirname "$0")/../linux/install.sh" "$@"
