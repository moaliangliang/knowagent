"""
KnowAgent Mac Desktop Agent - Build Script
用法:  python3 setup.py py2app
"""

import sys
import os
from setuptools import setup

APP_DIR = os.path.dirname(os.path.abspath(__file__))

APP = ["app_main.py"]
APP_NAME = "KnowAgent 知行"
DATA_FILES = []
OPTIONS = {
    "argv_emulation": False,
    "iconfile": os.path.join(APP_DIR, "KnowAgent.icns"),
    "plist": {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": "com.pisx.knowagent.agent",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleExecutable": APP_NAME,
        "CFBundlePackageType": "APPL",
        "LSUIElement": False,  # No dock icon (menu bar only)
        "NSHumanReadableCopyright": "© 2026 PISX",
        "NSHighResolutionCapable": True,
    },
    "packages": ["rumps", "websockets", "psutil"],
    "includes": ["agent_core", "json", "asyncio", "threading", "os", "platform", "subprocess", "time"],
    "excludes": ["PyQt5", "PyQt6", "PySide2", "PySide6", "tkinter", "matplotlib", "numpy", "scipy", "pandas"],
    "site_packages": True,
    "optimize": 2,
}

setup(
    name=APP_NAME,
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
