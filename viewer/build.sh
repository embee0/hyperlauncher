#!/bin/bash
# Baut das Übersichtsfenster. Nur Bordmittel (swiftc aus den Command Line Tools).
set -euo pipefail
cd "$(dirname "$0")"
swiftc -O -o hyper-uebersicht main.swift -framework Cocoa -framework WebKit
echo "gebaut: $(pwd)/hyper-uebersicht"
