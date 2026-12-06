"""PyInstaller entry point for the Windows .exe (see .github/workflows/release.yml)."""

from whosonmywifi.launcher import main

raise SystemExit(main())
