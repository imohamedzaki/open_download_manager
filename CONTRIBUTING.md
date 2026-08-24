# Contributing to Open Download Manager

## Development environment

- Python 3.12+
- Windows is the primary desktop target
- PySide6 for GUI
- SQLite for persistence

## Setup

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

## Before opening a pull request

Run:

```powershell
python -m compileall src tests
python -m pytest
odm-release-check
```

For engine changes, also run:

```powershell
python tools\stress_suite.py --size-mb 32 --connections 16
```

## Security

Never commit:

- passwords
- browser cookies
- Authorization headers
- proxy credentials
- private certificates
- production databases

Sensitive headers must be redacted in diagnostics and logs.
