# ของที่ผู้อื่นทำซึ่งอยู่ในแอป / Third-party parts of TuGame

TuGame แจกฟรีเท่านั้น เพราะบางส่วนห้ามใช้เพื่อการค้า ห้ามขาย ห้ามใส่โฆษณา
TuGame is free of charge only: some parts below forbid commercial use.

In the app: Start > ตั้งค่า > สัญญาอนุญาตและที่มา. Full licence texts: `app/src/main/assets/licenses/` (`licenses/` in the public repository).
"?" means the version or licence could not be established from the files at hand.

## Emulator cores (`lib/arm64-v8a/libcore_*.so`)

Loaded by our own frontend `libtgemu.so` (`tools/emu/emu.cpp`, libretro API header MIT). Exact repositories and commits: `tools/emu/cores.tsv`. All 16 files matched a local build from those commits byte for byte before the cheat changes of 0.22.0; mGBA, YabaSanshiro and MAME 2003-Plus were then rebuilt with the patches named below.

| Core | Systems | Licence | Commit | Changed by us |
|---|---|---|---|---|
| mGBA | GBA | MPL-2.0 | 0756cfb | `mgba.patch` (cheats) |
| FCEUmm | NES | GPL-2.0-or-later | 61d40c7 | no |
| Gambatte | GB, GBC | **GPL-2.0-only** | 5ab5012 | no |
| Stella 2014 | Atari 2600 | GPL-2.0 | 7d1361e | no |
| Beetle PCE Fast | PC Engine | GPL-2.0-or-later | 2e08e70 | no |
| Beetle NeoPop | Neo Geo Pocket | GPL-2.0-or-later | a50d5ac | no |
| Beetle WonderSwan | WonderSwan | GPL-2.0-or-later | 77d2650 | no |
| Beetle VB | Virtual Boy | GPL-2.0-or-later | 3d8052c | no |
| YabaSanshiro | Saturn | GPL-2.0-or-later | 848ad36 | `yabasanshiro.patch` |
| Handy | Atari Lynx | zlib | bc55d46 | no |
| gw-libretro | Game & Watch | zlib | 864cffd | no |
| FAKE-08 | PICO-8 | MIT, with parts under zlib, ISC, WTFPL and CC BY-SA 3.0 | 814991a | `fake08.patch`, `fake08.z8lua.patch` |
| Snes9x 2010 | SNES | Snes9x licence, **non-commercial** | f373e23 | no |
| Genesis Plus GX | Mega Drive, Master System, Game Gear, Mega-CD | own licence, **non-commercial** | 5d0164b | no |
| PicoDrive | 32X | own licence, **non-commercial** | dbdec26 | no |
| MAME 2003-Plus | Arcade | MAME licence, **non-commercial**; changed versions must come with complete source | d8f78d7 | `mame2003_plus.patch` (thread storage, cheats from the app) |

## Programs and libraries of the porting tool

| Part | Where | Version | Licence | Source |
|---|---|---|---|---|
| nx2android, with nxnative | `assets/port/engine.zip`, `recipes/*/host`, `recipes/*/profile` | local tree, assets version `19448d046bbe` | MIT (seedds) | github.com/shirai91/nx2android, github.com/seedds/nxnative |
| Ryujinx shader library, Spv.Generator | `libdmshxlate.so` | 1.3.2, changed | MIT | in nxnative `dm/third_party/ryujinx` |
| LibHac | `libnxextract.so` | 0.19.0 | MIT | github.com/Thealexbarney/LibHac |
| .NET runtime (NativeAOT) | both | 10.0.16 | MIT | github.com/dotnet/runtime |
| Gommon, Humanizer.Core, RecyclableMemoryStream, MsgPack.Cli | referenced by the Ryujinx library; what trimming kept is unknown | 2.8.1.2, 3.0.10, 3.0.1, 1.0.1 | MIT, MIT, MIT, Apache-2.0 | nuget.org |
| OpenSSL | both, and `libcrypto_python.so` | 3.5.10; python.org's 3.5 build | Apache-2.0 | openssl.org |
| CPython for Android | `libpython3.14.so`, `assets/port/python.zip` | 3.14.11 | PSF; its modules hold libffi, Expat (MIT), mpdecimal (BSD), bzip2, liblzma (0BSD), Zstandard (BSD), HACL* (MIT) | python.org |
| Capstone | `libcapstone.so` | 5.0.9 | BSD-3-Clause | capstone-engine.org |
| lz4, PyYAML, fontTools, stb_image | `python.zip` | 4.4.5, 6.0.5, 4.69.1, 2.34 | BSD, MIT, MIT, MIT | pypi.org, github.com/nothings/stb |
| Turnip (Mesa) | `recipes/common.zip` | KIMCHI v26.0.0 R8, Mesa 26.0.0-devel git-5ac41be677 | MIT | mesa3d.org, builds by K11MCH1 |
| libadrenotools, liblinkernsbypass | `recipes/common.zip` | 8fae8ce, aa39758 | BSD-2-Clause | github.com/bylaws |
| libvpx, Opus, stb_vorbis, bcdec, Zstandard | `recipes/*/host/libdmhost.so` | 1.17.0, 1.5.2, 1.22, 0.985, 1.5.7 | BSD-3, BSD-3, MIT, MIT, BSD | in nxnative `dm/third_party` |
| Snapdragon Game Super Resolution 1 | same | 1.0, changed | BSD-3-Clause | github.com/SnapdragonGameStudios/snapdragon-gsr |
| deko3d layout algorithm, MacNativeGames parts | same | ? | zlib, MIT | credited in nxnative `dm/third_party/README.md` |
| Fusion Pixel font | `engine.zip`, `libdmhost.so` | 2026.10.25 | SIL OFL 1.1 | github.com/TakWolf/fusion-pixel-font |

## The app itself

| Part | Version | Licence |
|---|---|---|
| AndroidX: Compose (BOM 2025.10.00), Activity 1.11.0, Lifecycle 2.9.4, Core 1.15.0, Media3 1.8.0, Palette 1.0.0, WebKit 1.14.0 and what they pull in | see left | Apache-2.0 |
| Kotlin 2.2.20, kotlinx-coroutines 1.10.2, kotlinx-serialization 1.7.3, JetBrains Compose artifacts 1.8.2 | | Apache-2.0 |
| Coil 3.3.0, OkHttp 4.12.0, Okio 3.15.0, Accompanist 0.37.3, Guava 33.3.1 | | Apache-2.0 |
| Apache Commons Compress 1.27.1, Codec 1.17.1, IO 2.16.1, Lang 3.16.0 | | Apache-2.0 |
| XZ for Java 1.10 | | 0BSD |
| FFmpeg n7.1, separate program `libffmpeg.so`, no GPL parts (`build-ffmpeg.sh`) | Lavc 61.19.100 | LGPL-2.1-or-later |
| Fonts Kanit 2.000 and IBM Plex Sans Thai 1.1 | | SIL OFL 1.1 |

## Pictures and lists inside the app

| Part | Where | Terms |
|---|---|---|
| Console logos of the Carbon theme (Rookervik, Fabrice Caruso and contributors), changed | `assets/sys` | CC BY-NC-SA 2.0, **non-commercial**, same licence for the changed pictures. The marks belong to their owners |
| Models, textures and lights of Poly Haven, baked | `assets/boot` | CC0. TV: Benny Weimer, books: John Malcolm, wood: Jenelle van Heerden, walls: Rob Tuytel, light: Greg Zaal |
| Everything else in `assets/boot`, `assets/carts`, sounds | | made for TuGame |
| Cheat and disc-ID lists, from libretro-database | `cht.idx`, `psx_ids.idx` | CC BY-SA 4.0: the lists stay under that licence |
| File-name lists of libretro-thumbnails | `idx/`, `covers.idx`, `boxes.idx` | names only; the project states no licence |
| Name and logo-file lists from LaunchBox Games Database | `lb/`, `covers.idx`, `boxes.idx` | names and file ids only; no open licence is stated for the data |
| Video lists of Internet Archive and Arcade Database (motoschifo) | `ia.idx`, `tas.idx`, `console/`, `arcade.tsv` | names and ids only. The keeper of Arcade Database asks to be told before a published program uses it |
| Lists of free games: Homebrew Hub (gbdev, gbadev, nesdev), retrobrews, RetroArch buildbot, mamedev.org | `shop.idx` | titles, descriptions, addresses. Homebrew Hub's repository is GPL-3.0, each game has its own terms. No game file is inside |
| Lists of Thai translations | `thai.idx` | titles, teams, addresses, checksums. No patch is inside |
| Switch title names from titledb | `boxes.idx`, `shop.idx` | names and ids only; no licence is stated |

Fetched only when the player opens a game, never bundled: pictures (libretro-thumbnails, LaunchBox, SteamGridDB with the player's own key, Steam, Wikimedia Commons), videos (Arcade Database, Internet Archive, Steam, Xbox), PS2 cheats (pcsx2_cheats_collection by xs1l3n7x, no licence stated), arcade cheats (`cheat.dat` by Pugsy, from the MAME 2003-Plus repository), GameCube and Wii cheats (GameSettings files of Dolphin, GPL-2.0-or-later).

## What the port recipes contain

`assets/port/recipes/*.zip`: our `recipe.json`, tables of settings and addresses (`*.tsv`), `patches.py`, and a prebuilt host library compiled from nxnative. `engine.zip`: the Python tools, touch-button themes drawn for nxnative, and one made-up test shader.
No game file, picture, sound, text, shader or key is in them. Names of games, build IDs, shader hashes and addresses are. `patches.py` and `sdk_patches.py` also hold short pieces of original machine code to recognise the place to patch: 4 bytes each, and 76 bytes twice in the recipe of one game; 536 bytes in all.

## Source of the GPL, LGPL and MPL parts

`tools/release/collect_sources.sh` makes `open-source/` (patches, build scripts, pinned commits) and `TuGame-<version>-sources.tar.gz` (complete sources with the patches applied). The archive must be attached to the same release as the APK.
