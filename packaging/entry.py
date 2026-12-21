"""Entry point of the installed build (PyInstaller)."""

from mdictate.updater import startup

startup()  # Velopack install/update/uninstall hooks; must run before anything else

from mdictate.app import main  # noqa: E402

main()
