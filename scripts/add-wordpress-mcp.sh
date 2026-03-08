#!/usr/bin/env bash
set -euo pipefail
# Usage:
#   ./scripts/add-wordpress-mcp.sh <WP_API_URL> <WP_API_USERNAME> <WP_API_PASSWORD>
# Example:
#   ./scripts/add-wordpress-mcp.sh "https://example.com" "admin" "passw0rd"

WP_API_URL="${1:-server}"
WP_API_USERNAME="${2:-}"
WP_API_PASSWORD="${3:-}"

echo "Adding 'wordpress' MCP integration with the following env:"
echo "  WP_API_URL=${WP_API_URL}"
echo "  WP_API_USERNAME=${WP_API_USERNAME:+(provided)}"
echo "  WP_API_PASSWORD=${WP_API_PASSWORD:+(provided)}"

claude mcp add 'wordpress' \
  --env "WP_API_URL=${WP_API_URL}" \
  --env "OAUTH_ENABLED=false" \
  --env "WP_API_USERNAME=${WP_API_USERNAME}" \
  --env "WP_API_PASSWORD=${WP_API_PASSWORD}" \
  -- node scripts/wordpress-mcp-guard.js

echo "Done. If the command failed, check your credentials and network."
