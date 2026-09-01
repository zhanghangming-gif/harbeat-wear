#!/usr/bin/env bash
set -euo pipefail

# LubanCat's ROS 2 installation registers global pytest plugins. Keep the
# gateway test environment isolated and load only its declared asyncio plugin.
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
exec "$(dirname "$0")/../.venv/bin/pytest" -p pytest_asyncio.plugin "$@"

