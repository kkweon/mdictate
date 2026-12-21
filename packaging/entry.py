"""Entry point of the installed build (PyInstaller)."""

from gemini_dictation.updater import startup

startup()  # Velopack install/update/uninstall hooks; must run before anything else

from gemini_dictation.app import main  # noqa: E402

main()
