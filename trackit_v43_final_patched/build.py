"""
build.py -- TrackIt build system.

Generates a PyInstaller .spec and (optionally) calls PyInstaller to
produce a distributable .exe for the chosen build variant.
Also generates an Inno Setup .iss script for a proper Windows installer.

Usage:
    python build.py --build=free
    python build.py --build=pro --run           # build .exe
    python build.py --build=pro --run --installer  # build .exe then installer
    python build.py --build=pro --installer        # just write the .iss file

Inno Setup must be installed (https://jrsoftware.org/isinfo.php).
ISCC is auto-detected in the default install locations; pass
--iscc="C:\\path\\to\\ISCC.exe" to override.
"""
import sys
import json
import os
import subprocess
import uuid
from pathlib import Path

BUILDS_DIR = Path(__file__).parent / "builds"
ROOT_DIR   = Path(__file__).parent

# Default Inno Setup compiler locations
_ISCC_CANDIDATES = [
    r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    r"C:\Program Files\Inno Setup 6\ISCC.exe",
    r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe",
    r"C:\Program Files\Inno Setup 5\ISCC.exe",
]

# signtool.exe search — Windows 10/11 SDK (newest first via glob)
_SIGNTOOL_GLOB = r"C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe"
_SIGNTOOL_FALLBACKS = [
    r"C:\Program Files (x86)\Windows Kits\10\bin\x64\signtool.exe",
    r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Tools\MSVC\14.36.32532\bin\Hostx64\x64\signtool.exe",
]


def _find_signtool() -> str:
    """Locate signtool.exe from the Windows 10/11 SDK (newest version first)."""
    import glob as _glob
    hits = sorted(_glob.glob(_SIGNTOOL_GLOB), reverse=True)
    if hits:
        return hits[0]
    for fb in _SIGNTOOL_FALLBACKS:
        if Path(fb).exists():
            return fb
    return ""


def sign_file(file_path: Path, pub: dict) -> bool:
    """
    Sign *file_path* with the self-signed PFX from publisher.json.

    Returns True on success, False on skip/failure.

    PFX and password are resolved in this order:
      1. builds/publisher.json  →  cert_pfx / cert_password fields
      2. tools/keys/trackit_cert.pfx  +  tools/keys/cert_password.txt
    """
    # ── locate PFX ────────────────────────────────────────────────────────────
    cert_pfx = pub.get("cert_pfx", "")
    if not cert_pfx:
        default_pfx = ROOT_DIR / "tools" / "keys" / "trackit_cert.pfx"
        cert_pfx    = str(default_pfx) if default_pfx.exists() else ""
    if not cert_pfx or not Path(cert_pfx).exists():
        print(f"[sign] No PFX found — run tools/create_cert.ps1 to generate one")
        return False

    # ── locate password ────────────────────────────────────────────────────────
    cert_pass = pub.get("cert_password", "")
    if not cert_pass:
        pass_file = ROOT_DIR / "tools" / "keys" / "cert_password.txt"
        if pass_file.exists():
            cert_pass = pass_file.read_text(encoding="utf-8-sig").strip()
    if not cert_pass:
        print("[sign] No cert password found — skipping signing")
        return False

    # ── locate signtool ────────────────────────────────────────────────────────
    signtool = _find_signtool()
    if not signtool:
        print("[sign] signtool.exe not found — install Windows 10 SDK to enable signing")
        return False

    # ── sign ───────────────────────────────────────────────────────────────────
    print(f"[sign] Signing {file_path.name} ...")
    cmd = [
        signtool, "sign",
        "/fd", "SHA256",           # digest algorithm
        "/f",  cert_pfx,           # PFX file
        "/p",  cert_pass,          # PFX password
        "/d",  pub.get("company", "TrackIt"),
        "/du", pub.get("publisher_url", ""),
        str(file_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        print(f"[sign] ✓ Signed: {file_path.name}")
        return True
    else:
        print(f"[sign] ✗ Signing failed:\n{result.stderr.strip()}")
        return False


def load_publisher() -> dict:
    """Load builds/publisher.json — branding / publisher details."""
    path = BUILDS_DIR / "publisher.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "company":       "TrackIt",
        "publisher_url": "https://example.com",
        "support_url":   "https://example.com/support",
        "contact_email": "hello@example.com",
        "copyright":     "Copyright © 2026",
    }


def load_config(build_name: str) -> dict:
    path = BUILDS_DIR / f"{build_name}.json"
    if not path.exists():
        print(f"ERROR: builds/{build_name}.json not found.")
        print(f"Available: {[p.stem for p in BUILDS_DIR.glob('*.json')]}")
        sys.exit(1)
    return json.loads(path.read_text())


def write_version_file(config: dict, pub: dict) -> Path:
    """
    Generate a PyInstaller version-info file so the .exe shows correct
    metadata in Windows Explorer → Properties → Details tab.
    """
    label    = config["label"]
    exe_name = label.replace(" ", "")
    ver_str  = config.get("version", "1")
    # Build a 4-tuple from the version string (e.g. "38" → (38,0,0,0))
    parts = [int(x) for x in ver_str.split(".")]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts[:4])

    company   = pub["company"]
    copyright = pub["copyright"]

    ver_str   = ".".join(str(x) for x in ver_tuple)

    ver_path = ROOT_DIR / f"_version_{exe_name}.py"
    ver_path.write_text(
        f"# Auto-generated by build.py — do not edit\n"
        f"VSVersionInfo(\n"
        f"  ffi=FixedFileInfo(\n"
        f"    filevers={ver_tuple},\n"
        f"    prodvers={ver_tuple},\n"
        f"    mask=0x3f, flags=0x0,\n"
        f"    OS=0x40004, fileType=0x1,\n"
        f"    subtype=0x0, date=(0, 0)\n"
        f"  ),\n"
        f"  kids=[\n"
        f"    StringFileInfo([\n"
        f"      StringTable(u'040904B0', [\n"
        f"        StringStruct(u'CompanyName',      u'{company}'),\n"
        f"        StringStruct(u'FileDescription',  u'{label}'),\n"
        f"        StringStruct(u'FileVersion',      u'{ver_str}'),\n"
        f"        StringStruct(u'InternalName',     u'{exe_name}'),\n"
        f"        StringStruct(u'LegalCopyright',   u'{copyright}'),\n"
        f"        StringStruct(u'OriginalFilename', u'{exe_name}.exe'),\n"
        f"        StringStruct(u'ProductName',      u'{label}'),\n"
        f"        StringStruct(u'ProductVersion',   u'{ver_str}'),\n"
        f"      ])\n"
        f"    ]),\n"
        f"    VarFileInfo([VarStruct(u'Translation', [1033, 1200])])\n"
        f"  ]\n"
        f")\n",
        encoding="utf-8",
    )
    print(f"Wrote {ver_path.name}")
    return ver_path


def write_spec(config: dict, ver_path: Path = None) -> Path:
    build_name = config["name"]
    label      = config["label"]
    spec_path  = ROOT_DIR / f"{label}.spec"
    exe_name   = label.replace(" ", "")

    # ── runtime hook ───────────────────────────────────────────────────────
    # A runtime hook is a tiny script PyInstaller compiles INTO the exe and
    # runs first when the exe launches — before any app code.  This is the
    # only reliable way to set TRACKIT_BUILD at runtime; putting it in the
    # spec's top-level code only runs during the BUILD phase on the dev machine.
    hook_path = ROOT_DIR / f"_rthook_{build_name}.py"
    hook_path.write_text(
        f"# Runtime hook auto-generated by build.py -- do not edit\n"
        f"import os\n"
        f"os.environ['TRACKIT_BUILD'] = '{build_name}'\n",
        encoding="utf-8",
    )

    # ── datas ──────────────────────────────────────────────────────────────
    datas = [
        '("trackit_icon.ico", ".")',
        '("builds", "builds")',
        '("modules", "modules")',
    ]

    # ── hiddenimports ──────────────────────────────────────────────────────
    hidden = [
        '"pynput.keyboard._win32"',
        '"pynput.mouse._win32"',
        '"pystray._win32"',
        '"PIL._tkinter_finder"',
        '"nacl"',
        '"nacl.bindings"',
        '"nacl.signing"',
        '"nacl.exceptions"',
        '"nacl.encoding"',
        '"nacl.public"',
        '"nacl.secret"',
        '"nacl.hash"',
        '"nacl.utils"',
        '"cffi"',
        '"_cffi_backend"',
        '"comtypes"',
        '"comtypes.client"',
        '"comtypes.automation"',
        '"comtypes.typeinfo"',
        '"comtypes.persist"',
        # requests + its transitive dependencies -- the licensing client's
        # HTTP transport (core/license_client/activation_client.py).
        # Listed explicitly, matching this file's existing practice for
        # nacl/comtypes, since PyInstaller's static analysis has already
        # been shown (see the nacl comment below) to miss dynamically
        # resolved imports in libraries this project bundles.
        '"requests"',
        '"urllib3"',
        '"certifi"',
        '"charset_normalizer"',
        '"idna"',
    ]
    modules_dir = ROOT_DIR / "modules"
    if modules_dir.exists():
        for mod_dir in sorted(modules_dir.iterdir()):
            if not mod_dir.is_dir():
                continue
            for part in ("module", "ui", "services", "config"):
                if (mod_dir / f"{part}.py").exists():
                    hidden.append(f'"modules.{mod_dir.name}.{part}"')

    # ── Bundle PyNaCl via custom hook ──────────────────────────────────────
    # PyInstaller's static analysis misses nacl imports inside try/except blocks.
    # A dedicated hook file forces full collection of the nacl package + C extensions.
    hooks_dir = ROOT_DIR / "hooks"

    datas_str  = ",\n        ".join(datas)
    hidden_str = ",\n        ".join(hidden)

    ver_file_str = f'r"{ver_path}"' if ver_path else "None"

    spec = f'''# -*- mode: python ; coding: utf-8 -*-
# Auto-generated by build.py -- do not edit manually.
block_cipher = None

# PyNaCl depends on cffi; both need explicit collection.
from PyInstaller.utils.hooks import collect_all as _collect_all
_nacl_d, _nacl_b, _nacl_h = _collect_all("nacl")
_cffi_d, _cffi_b, _cffi_h = _collect_all("cffi")
_com_d,  _com_b,  _com_h  = _collect_all("comtypes")
_req_d,  _req_b,  _req_h  = _collect_all("requests")

a = Analysis(
    ["main.py"],
    pathex=[r"{ROOT_DIR}"],
    binaries=[] + _nacl_b + _cffi_b + _com_b + _req_b,
    datas=[
        {datas_str}
    ] + _nacl_d + _cffi_d + _com_d + _req_d,
    hiddenimports=[
        {hidden_str}
    ] + _nacl_h + _cffi_h + _com_h + _req_h,
    hookspath=[r"{hooks_dir}"],
    hooksconfig={{}},
    runtime_hooks=[r"{hook_path}"],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="{exe_name}",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="trackit_icon.ico",
    version_file={ver_file_str},
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=True, upx_exclude=[],
    name="{exe_name}",
)
'''
    spec_path.write_text(spec, encoding="utf-8")
    print(f"Wrote {spec_path.name}")
    return spec_path


def write_iss(config: dict, pub: dict) -> Path:
    """Generate a polished Inno Setup script (.iss) for the given build config."""
    build_name = config["name"]
    label      = config["label"]
    version    = config.get("version", "1")
    exe_name   = label.replace(" ", "")

    company       = pub["company"]
    publisher_url = pub["publisher_url"]
    support_url   = pub["support_url"]
    copyright_str = pub["copyright"]

    # Stable deterministic GUID per build variant
    app_id     = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"trackit.{build_name}.installer"))
    iss_app_id = "{{" + app_id + "}"

    dist_dir = ROOT_DIR / "dist" / exe_name
    iss_path = ROOT_DIR / f"{label}.iss"
    out_dir  = ROOT_DIR / "installer"

    iss = f'''; Inno Setup script for {label}
; Auto-generated by build.py -- do not edit manually.
; Compile with:  ISCC.exe "{label}.iss"
; Or:            python build.py --build={build_name} --run --installer

[Setup]
AppId={iss_app_id}
AppName={label}
AppVersion={version}
AppVerName={label} v{version}
AppPublisher={company}
AppPublisherURL={publisher_url}
AppSupportURL={support_url}
AppCopyright={copyright_str}
DefaultDirName={{autopf}}\\{label}
DefaultGroupName={label}
AllowNoIcons=yes
OutputDir={out_dir}
OutputBaseFilename={exe_name}Setup_v{version}
SetupIconFile={ROOT_DIR}\\trackit_icon.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; Require Windows 10 or later
MinVersion=10.0
; Install in 64-bit mode on 64-bit Windows
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={{app}}\\{exe_name}.exe
UninstallDisplayName={label} v{version}
; Version info shown in Add/Remove Programs
VersionInfoVersion={version}.0.0.0
VersionInfoProductName={label}
VersionInfoProductVersion={version}.0.0.0
VersionInfoCompany={company}
VersionInfoDescription={label} — Smart time tracking for creative professionals
VersionInfoCopyright={copyright_str}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"
Name: "startupicon"; Description: "Launch {label} at Windows &startup"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "{dist_dir}\\*"; DestDir: "{{app}}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{{group}}\\{label}";           Filename: "{{app}}\\{exe_name}.exe"
Name: "{{group}}\\Uninstall {label}"; Filename: "{{uninstallexe}}"
Name: "{{userdesktop}}\\{label}";   Filename: "{{app}}\\{exe_name}.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\\Microsoft\\Windows\\CurrentVersion\\Run"; \\
  ValueType: string; ValueName: "{label}"; \\
  ValueData: "{{app}}\\{exe_name}.exe"; \\
  Flags: uninsdeletevalue; Tasks: startupicon

[Run]
Filename: "{{app}}\\{exe_name}.exe"; \\
  Description: "Launch {label} now"; \\
  Flags: nowait postinstall skipifsilent

[Code]
// Kill any running instance BEFORE installing or uninstalling
// so PyInstaller files are not locked and the app does not reopen.
function InitializeSetup(): Boolean;
var
  ResultCode: Integer;
begin
  Exec('taskkill.exe', '/F /IM {exe_name}.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := True;
end;

function InitializeUninstall(): Boolean;
var
  ResultCode: Integer;
begin
  Exec('taskkill.exe', '/F /IM {exe_name}.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := True;
end;
'''
    out_dir.mkdir(exist_ok=True)
    iss_path.write_text(iss, encoding="utf-8")
    print(f"Wrote {iss_path.name}")
    return iss_path


def run_pyinstaller(spec_path: Path) -> None:
    cmd = [sys.executable, "-m", "PyInstaller", "--clean", str(spec_path)]
    print(f"Running: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def run_iscc(iss_path: Path, iscc_override: str = "") -> None:
    """Compile the .iss file with Inno Setup's ISCC compiler."""
    iscc = iscc_override
    if not iscc:
        for candidate in _ISCC_CANDIDATES:
            if Path(candidate).exists():
                iscc = candidate
                break
    if not iscc:
        print("\nInno Setup compiler (ISCC.exe) not found.")
        print("Install from: https://jrsoftware.org/isinfo.php")
        print(f"Then run:     ISCC.exe \"{iss_path}\"")
        return
    print(f"Running Inno Setup: {iscc}")
    subprocess.run([iscc, str(iss_path)], check=True)
    print(f"\nInstaller written to installer/")


def main():
    build_name    = "pro"
    run_build     = False
    run_installer = False
    iscc_path     = ""

    for arg in sys.argv[1:]:
        if arg.startswith("--build="):
            build_name = arg.split("=", 1)[1]
        elif arg == "--run":
            run_build = True
        elif arg == "--installer":
            run_installer = True
        elif arg.startswith("--iscc="):
            iscc_path = arg.split("=", 1)[1]

    config    = load_config(build_name)
    pub       = load_publisher()
    ver_path  = write_version_file(config, pub)
    spec_path = write_spec(config, ver_path)

    print(f"\nBuild config:  {build_name}")
    print(f"Label:         {config['label']}")
    print(f"Modules:       {', '.join(config['modules'])}")
    print(f"Spec file:     {spec_path.name}")

    if run_build:
        run_pyinstaller(spec_path)
        print("\nPyInstaller done. Output in dist/")
        # Sign the exe immediately after PyInstaller produces it
        exe_name  = config["label"].replace(" ", "")
        built_exe = ROOT_DIR / "dist" / exe_name / f"{exe_name}.exe"
        if built_exe.exists():
            sign_file(built_exe, pub)
        else:
            print(f"[sign] Exe not found at {built_exe} — skipping signing")

    if run_installer:
        iss_path = write_iss(config, pub)
        print(f"ISS file:      {iss_path.name}")
        if run_build:   # only compile if we also ran PyInstaller
            run_iscc(iss_path, iscc_path)
            # Sign the installer too
            exe_name      = config["label"].replace(" ", "")
            version       = config.get("version", "1")
            installer_exe = ROOT_DIR / "installer" / f"{exe_name}Setup_v{version}.exe"
            if installer_exe.exists():
                sign_file(installer_exe, pub)
            else:
                print(f"[sign] Installer not found at {installer_exe} — skipping signing")
        else:
            print(f"\nTo compile installer: ISCC.exe \"{iss_path}\"")
            print(f"Or:                   python build.py --build={build_name} --run --installer")

    if not run_build and not run_installer:
        print(f"\nTo build exe:       python build.py --build={build_name} --run")
        print(f"To build installer: python build.py --build={build_name} --run --installer")


if __name__ == "__main__":
    main()
