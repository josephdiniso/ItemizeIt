import sys
from pathlib import Path

root = Path(SPECPATH).parent
analysis = Analysis(
    [str(root / "packaging" / "launch.py")],
    pathex=[str(root)],
    datas=[(str(root / "itemizeit" / "static"), "itemizeit/static")],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="ItemizeIt",
    console=True,
    upx=False,
    target_arch="x86_64" if sys.platform == "darwin" else None,
)
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name="ItemizeIt", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(
        bundle,
        name="ItemizeIt.app",
        bundle_identifier="com.itemizeit.app",
        info_plist={"LSMinimumSystemVersion": "15.0", "NSHighResolutionCapable": True},
    )
