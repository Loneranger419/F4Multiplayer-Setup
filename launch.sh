#!/bin/sh
# Starts the Fallout 4 co-op launcher on Linux (and Steam Deck). All it needs is Python 3.9 or newer.
#     ./launch.sh              the window
#     ./launch.sh --check      the same check as text; also --update, --play, --help

cd "$(dirname "$0")" || exit 1

# --- find a Python that is new enough ---
PY=
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        PY=$candidate
        break
    fi
done
if [ -z "$PY" ]; then
    echo "Python 3.9 or newer is needed, and it wasn't found. Install python3 with your package manager." >&2
    exit 1
fi

# --- packages listed in requirements.txt go into a private .venv, never into the system Python ---
#     (the launcher needs none today, so this part is skipped)
if grep -Eq '^[[:space:]]*[^#[:space:]]' requirements.txt 2>/dev/null; then
    venv_python() {
        if [ -x .venv/bin/python ]; then echo .venv/bin/python
        elif [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe
        fi
    }
    VENV_PY=$(venv_python)
    if [ -z "$VENV_PY" ] || ! cmp -s requirements.txt .venv/requirements.installed; then
        echo "Setting up the launcher's Python packages in .venv (first start, or requirements.txt changed)..."
        if [ -z "$VENV_PY" ]; then
            if ! "$PY" -m venv .venv; then
                echo "Couldn't create .venv. On Debian/Ubuntu, install python3-venv and start this again." >&2
                exit 1
            fi
            VENV_PY=$(venv_python)
        fi
        if ! "$VENV_PY" -m pip install --disable-pip-version-check -r requirements.txt; then
            echo "Couldn't install the Python packages. Check the internet connection and start this again." >&2
            exit 1
        fi
        cp requirements.txt .venv/requirements.installed
    fi
    PY=$VENV_PY
fi

# --- the window needs Tkinter, which many distributions package separately ---
if [ $# -eq 0 ] && ! "$PY" -c 'import tkinter' >/dev/null 2>&1; then
    echo "The window needs Tkinter: install python3-tk (Debian/Ubuntu) or python3-tkinter (Fedora)." >&2
    echo "The terminal mode works without it: ./launch.sh --check" >&2
    exit 1
fi

exec "$PY" f4m.py "$@"
