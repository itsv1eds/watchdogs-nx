"""Shim exposing xxhash.xxh3_64_* via ctypes (system libxxhash or local out/deko3d_tools/libxxhash.dylib)."""
import ctypes
import ctypes.util
import os
import sys

_lib_name = ctypes.util.find_library('xxhash')
if not _lib_name and sys.platform == 'darwin':
    _local = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                          'out', 'deko3d_tools', 'libxxhash.dylib')
    if os.path.isfile(_local):
        _lib_name = _local
_lib = ctypes.CDLL(_lib_name or ('libxxhash.dylib' if sys.platform == 'darwin' else 'libxxhash.so.0'))
_lib.XXH3_64bits.restype = ctypes.c_uint64
_lib.XXH3_64bits.argtypes = [ctypes.c_char_p, ctypes.c_size_t]


def xxh3_64_intdigest(data):
    data = bytes(data)
    return _lib.XXH3_64bits(data, len(data))


def xxh3_64_hexdigest(data):
    return '%016x' % xxh3_64_intdigest(data)
