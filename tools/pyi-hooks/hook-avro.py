# Our "avro" is avro.py (Avro Phonetic), not Apache Avro - PyInstaller's contrib hook for Apache Avro
# looks for avro/VERSION.txt and fails. This local hook replaces it.
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = collect_submodules("avro")
