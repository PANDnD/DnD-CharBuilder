#!/bin/sh
# DnD-CharBuilder, macOS: двойной щелчок открывает Terminal и запускает соседний uninstall_Linux.sh.
exec sh "$(dirname "$0")/uninstall_Linux.sh" "$@"
