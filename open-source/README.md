# Sources of the open-source parts of TuGame 0.25.0

- `cores/cores.tsv`: every libretro core in the APK, its licence, repository and the exact commit it was built from.
- `cores/patches/`: our changes. mGBA, FAKE-08, YabaSanshiro and MAME 2003-Plus are modified; the other cores are unmodified.
- `cores/cores.sh`, `cores/core_mgba.sh`: fetch those commits, apply the patches and build them (Android NDK r27c). `EMU_SRC` is where the sources go.
- `cores/emu.cpp`, `cores/build.sh`: the libretro frontend of the app (`libtgemu.so`).
- `ffmpeg/`: how the FFmpeg program was built.
- `port/`: how the Python, .NET, OpenSSL and Capstone parts were built.
- `licenses/`: the licence texts. `THIRD_PARTY.md`: the full list.

The complete sources, patches applied, are attached to the release as `TuGame-0.25.0-sources.tar.gz`, beside the APK.
Offer: for three years after a release, anyone who asks in an issue of this repository gets the complete corresponding source of its GPL and LGPL parts at no charge.
