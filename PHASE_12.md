# Phase 12 — Windows Distribution & OS Integration

Phase 12 converts Open Download Manager from a development project into a
Windows-distributable desktop application.

## New capabilities

- production application-data paths
- portable mode
- rotating application logs
- crash-report generation
- diagnostics CLI
- Start with Windows support
- minimized startup support
- PyInstaller standalone EXE build
- portable ZIP build
- Inno Setup installer project
- desktop/start-menu shortcut creation
- packaged browser-extension folder
- uninstall support
- versioned installer artifacts

## Runtime paths

Installed mode:

```text
%LOCALAPPDATA%\OpenDownloadManager\
├── odm.db
├── config\
├── logs\
│   └── odm.log
└── crash-reports\
```

Portable mode:

```text
OpenDownloadManager-Portable\
├── OpenDownloadManager.exe
├── portable.flag
├── downloads\
├── data\
│   ├── odm.db
│   ├── logs\
│   └── crash-reports\
└── browser-extension\
```

## Windows startup

The GUI can register ODM in the current user's Windows Run key.

No administrator privileges are required for that preference.

## Build targets

### Standalone EXE

```powershell
.\build\windows\build_exe.ps1
```

### Portable package

```powershell
.\build\windows\build_portable.ps1
```

### Installer

Install Inno Setup 6, then:

```powershell
.\build\windows\build_installer.ps1
```
