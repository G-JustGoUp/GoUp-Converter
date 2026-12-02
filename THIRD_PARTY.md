# Third-party software in GoUp Converter

- **fitparse** (MIT licence), reading FIT files: https://github.com/dtcooper/python-fitparse
- **kalam**, from OpenMTP (MIT licence), the macOS USB (MTP) connection: https://github.com/ganeshrvel/openmtp
- **libusb** (GNU LGPL 2.1), used by kalam on macOS; source: https://github.com/libusb/libusb.
  It is included as a separate library (`libusb.dylib`), which you may replace with your own build.
- **pywin32** (PSF licence), the Windows connection: https://github.com/mhammond/pywin32
- **Python** (PSF licence) and **PyInstaller** (GPL with an exception for bundled apps), which package the app.
