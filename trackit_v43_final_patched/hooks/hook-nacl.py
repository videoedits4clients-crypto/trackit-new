# PyInstaller hook for PyNaCl
# Forces collection of the entire nacl package including C extensions
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all('nacl')
