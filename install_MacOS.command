#!/bin/sh
# DnD-CharBuilder, macOS: двойной щелчок открывает Terminal и запускает соседний install_Linux.sh.
exec sh "$(dirname "$0")/install_Linux.sh" "$@"
